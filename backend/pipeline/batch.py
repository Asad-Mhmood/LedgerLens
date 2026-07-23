"""
Step 3 of the build order: batch folder processing + file management.

Walks invoices_in/ for supported files (PDF, JPG, PNG, WEBP), runs each
through extract -> validate, then files the ORIGINAL document:
  - extraction succeeded (Approved or Needs Review) -> processed/YYYY-MM/,
    renamed to the invoice number
  - extraction failed outright (unreadable file, API error after retries,
    unparseable model output) -> errors/, with a reason appended to
    errors/error_log.txt

Nothing is ever silently dropped: every input file ends up in exactly one
of processed/ or errors/, and every file's full result is recorded as one
line in logs/run_<timestamp>.jsonl for the Excel writer (step 4) and the
evaluation harness (step 6) to consume.

Usage:
    python src/batch.py [--input-dir invoices_in] [--delay 4]
"""
import argparse
import json
import re
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

import fitz  # PyMuPDF
from dotenv import load_dotenv
from google import genai

from extract import extract_invoice_from_bytes
from validate import validate_invoice

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT_DIR = ROOT / "invoices_in"
PROCESSED_DIR = ROOT / "processed"
ERRORS_DIR = ROOT / "errors"
LOGS_DIR = ROOT / "logs"

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
PDF_EXTENSIONS = {".pdf"}
SUPPORTED_EXTENSIONS = IMAGE_EXTENSIONS | PDF_EXTENSIONS
EXT_TO_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}

MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = 2
DEFAULT_DELAY_SECONDS = 2.0  # stay under free-tier requests-per-minute quota


def sanitize_filename(name: str, fallback: str) -> str:
    name = (name or "").strip()
    if not name:
        name = fallback
    name = re.sub(r'[\\/:*?"<>|]', "_", name)
    name = re.sub(r"\s+", "_", name)
    return name[:80] or fallback


def pdf_first_page_to_png_bytes(pdf_path: Path) -> bytes:
    doc = fitz.open(pdf_path)
    try:
        if doc.page_count == 0:
            raise ValueError("PDF has no pages")
        pix = doc.load_page(0).get_pixmap(dpi=200)
        return pix.tobytes("png")
    finally:
        doc.close()


def load_as_image_bytes(file_path: Path) -> tuple[bytes, str]:
    ext = file_path.suffix.lower()
    if ext in PDF_EXTENSIONS:
        return pdf_first_page_to_png_bytes(file_path), "image/png"
    if ext in IMAGE_EXTENSIONS:
        return file_path.read_bytes(), EXT_TO_MIME[ext]
    raise ValueError(f"Unsupported file type: {ext}")


def extract_with_retry(client, image_bytes, mime_type):
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return extract_invoice_from_bytes(client, image_bytes, mime_type)
        except Exception as e:
            last_error = e
            print(f"  attempt {attempt}/{MAX_RETRIES} failed: {e}", file=sys.stderr)
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_BACKOFF_SECONDS * attempt)
    raise last_error


def unique_destination(dest_dir: Path, stem: str, suffix: str) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    candidate = dest_dir / f"{stem}{suffix}"
    n = 1
    while candidate.exists():
        candidate = dest_dir / f"{stem}_{n}{suffix}"
        n += 1
    return candidate


def file_to_errors(file_path: Path, reason: str):
    dest = unique_destination(ERRORS_DIR, file_path.stem, file_path.suffix)
    shutil.move(str(file_path), str(dest))
    with (ERRORS_DIR / "error_log.txt").open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')}\t{file_path.name}\t{reason}\n")


def process_file(client, file_path: Path, seen_keys: set, run_month: str) -> dict:
    """Returns a log record. Moves the original file to processed/ or errors/ as a side effect."""
    record = {"file": file_path.name, "timestamp": datetime.now().isoformat(timespec="seconds")}

    ext = file_path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        reason = f"unsupported file type '{ext}'"
        file_to_errors(file_path, reason)
        return {**record, "status": "error", "reason": reason}

    try:
        image_bytes, mime_type = load_as_image_bytes(file_path)
    except Exception as e:
        reason = f"could not read/convert file: {e}"
        file_to_errors(file_path, reason)
        return {**record, "status": "error", "reason": reason}

    try:
        data = extract_with_retry(client, image_bytes, mime_type)
    except Exception as e:
        reason = f"extraction failed after {MAX_RETRIES} attempts: {e}"
        file_to_errors(file_path, reason)
        return {**record, "status": "error", "reason": reason}

    data = validate_invoice(data, seen_keys)

    dest_stem = sanitize_filename(data.get("invoice_number"), fallback=file_path.stem)
    dest_path = unique_destination(PROCESSED_DIR / run_month, dest_stem, ext)
    shutil.move(str(file_path), str(dest_path))

    meta = data.get("_meta", {})
    return {
        **record,
        "status": "needs_review" if data["needs_review"] else "approved",
        "vendor_name": data.get("vendor_name"),
        "invoice_number": data.get("invoice_number"),
        "total": data.get("total"),
        "review_reasons": data.get("review_reasons", []),
        "processed_path": dest_path.relative_to(ROOT).as_posix(),
        "input_tokens": meta.get("input_tokens"),
        "output_tokens": meta.get("output_tokens"),
        "extracted_data": data,
    }


def main():
    parser = argparse.ArgumentParser(description="Batch-process every invoice in a folder.")
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--delay", type=float, default=DEFAULT_DELAY_SECONDS,
                         help="Seconds to wait between API calls (rate-limit safety)")
    args = parser.parse_args()

    if not args.input_dir.exists():
        print(f"Input dir not found: {args.input_dir}", file=sys.stderr)
        sys.exit(1)

    files = sorted(p for p in args.input_dir.iterdir() if p.is_file() and not p.name.startswith("."))
    if not files:
        print(f"No files found in {args.input_dir}")
        return

    load_dotenv()
    client = genai.Client()
    seen_keys: set = set()
    run_month = datetime.now().strftime("%Y-%m")

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOGS_DIR / f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl"

    approved = needs_review = errors = 0
    total_in_tokens = total_out_tokens = 0

    with log_path.open("w", encoding="utf-8") as log_file:
        for i, file_path in enumerate(files):
            print(f"Processing {file_path.name} ...")
            record = process_file(client, file_path, seen_keys, run_month)
            log_file.write(json.dumps(record, ensure_ascii=False) + "\n")
            log_file.flush()

            total_in_tokens += record.get("input_tokens") or 0
            total_out_tokens += record.get("output_tokens") or 0

            if record["status"] == "approved":
                approved += 1
                print("  -> APPROVED")
            elif record["status"] == "needs_review":
                needs_review += 1
                print(f"  -> NEEDS REVIEW: {'; '.join(record['review_reasons'])}")
            else:
                errors += 1
                print(f"  -> ERROR: {record['reason']}")

            if i < len(files) - 1:
                time.sleep(args.delay)

    print(f"\n--- Run complete: {approved} approved, {needs_review} needs review, {errors} errors ---")
    print(f"Log: {log_path.relative_to(ROOT)}")
    print(f"Token usage this run: {total_in_tokens} input / {total_out_tokens} output (free tier -> $0 cost)")


if __name__ == "__main__":
    main()
