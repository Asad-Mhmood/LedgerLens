"""
Test harness bridging step 1 (extraction) and step 2 (validation routing).

Not the full batch pipeline yet (that's step 3 -- folder walking, moving
files into processed/errors/). This just runs extract + validate across a
list of images in one process, sharing a duplicate-detection set, so we can
see real routing decisions end to end.

Usage:
    python src/pipeline.py samples/sample_invoice_01.png samples/downloaded/*.jpg
"""
import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv
from google import genai

from extract import extract_invoice
from validate import validate_invoice


def main():
    parser = argparse.ArgumentParser(description="Run extraction + validation routing over one or more images.")
    parser.add_argument("images", type=Path, nargs="+", help="Image paths")
    parser.add_argument("-o", "--output-dir", type=Path, help="Optional dir to save per-invoice JSON results")
    args = parser.parse_args()

    load_dotenv()
    client = genai.Client()
    seen_keys: set = set()

    if args.output_dir:
        args.output_dir.mkdir(parents=True, exist_ok=True)

    approved, needs_review, failed = 0, 0, 0

    for image_path in args.images:
        if not image_path.exists():
            print(f"[SKIP] {image_path.name}: file not found", file=sys.stderr)
            failed += 1
            continue

        try:
            data = extract_invoice(client, image_path)
            data = validate_invoice(data, seen_keys)
        except Exception as e:
            print(f"[ERROR] {image_path.name}: {e}", file=sys.stderr)
            failed += 1
            continue

        status = "NEEDS REVIEW" if data["needs_review"] else "APPROVED"
        print(f"\n[{status}] {image_path.name}")
        print(f"  vendor={data.get('vendor_name')!r} invoice_number={data.get('invoice_number')!r} "
              f"total={data.get('total')}")
        if data["needs_review"]:
            for reason in data["review_reasons"]:
                print(f"  - {reason}")
            needs_review += 1
        else:
            approved += 1

        if args.output_dir:
            out_path = args.output_dir / f"{image_path.stem}.json"
            out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\n--- Summary: {approved} approved, {needs_review} needs review, {failed} failed ---")


if __name__ == "__main__":
    main()
