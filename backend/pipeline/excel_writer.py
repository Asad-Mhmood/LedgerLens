"""
Step 4 of the build order: Excel writer.

Reads run log(s) produced by batch.py (logs/run_*.jsonl) and writes a single
workbook with two sheets, per PROJECT_SPEC.md:
  - "Approved": invoice_number, invoice_date, vendor_name, subtotal, tax,
    total, and a clickable "View Document" hyperlink to the archived file
    in processed/.
  - "Needs Review": same columns + a reason column, rows highlighted
    yellow (minor: e.g. low-confidence field) or red (critical: missing
    field, bad math, duplicate, invalid format).

Only "approved" and "needs_review" records go into the workbook -- files
that errored out entirely stay tracked in errors/error_log.txt instead.

Usage:
    python src/excel_writer.py                          # latest log in logs/
    python src/excel_writer.py logs/run_20260723.jsonl
    python src/excel_writer.py logs/run_a.jsonl logs/run_b.jsonl -o output/custom.xlsx
"""
import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
LOGS_DIR = ROOT / "logs"
OUTPUT_DIR = ROOT / "output"

# When set (e.g. to the deployed Render backend's URL), document hyperlinks
# point at /api/documents/<path> on that host instead of a file:// URI to
# local disk. A file:// link only works if the person opening the workbook
# is on the same machine that ran the pipeline -- true for local CLI use,
# never true once this runs as a deployed web service, since the exported
# .xlsx is downloaded onto a different (the user's) machine.
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")

YELLOW_FILL = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
RED_FILL = PatternFill(start_color="F4CCCC", end_color="F4CCCC", fill_type="solid")
HEADER_FONT = Font(bold=True)
LINK_FONT = Font(color="0563C1", underline="single")

# Reasons containing these are treated as critical (red); anything else
# (e.g. a lone "low confidence" flag) is minor (yellow).
CRITICAL_KEYWORDS = ("missing", "not a valid", "non-positive", "negative", "duplicate", "sum")

APPROVED_HEADERS = ["Invoice Number", "Invoice Date", "Vendor Name", "Subtotal", "Tax", "Total", "Document"]
REVIEW_HEADERS = APPROVED_HEADERS + ["Reason"]


def load_records(log_paths: list[Path]) -> list[dict]:
    records = []
    for path in log_paths:
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
    return records


def is_critical(reasons: list[str]) -> bool:
    text = " ".join(reasons).lower()
    return any(keyword in text for keyword in CRITICAL_KEYWORDS)


def write_headers(ws, headers: list[str]):
    for col, header in enumerate(headers, start=1):
        ws.cell(row=1, column=col, value=header).font = HEADER_FONT
    ws.freeze_panes = "A2"


def autosize_columns(ws, headers: list[str]):
    for col, header in enumerate(headers, start=1):
        ws.column_dimensions[get_column_letter(col)].width = max(14, len(header) + 4)


def document_url(processed_path: str) -> str:
    if PUBLIC_BASE_URL:
        return f"{PUBLIC_BASE_URL}/api/documents/{processed_path}"
    return (ROOT / processed_path).resolve().as_uri()


def add_document_hyperlink(ws, row: int, col: int, processed_path: str | None):
    cell = ws.cell(row=row, column=col, value="View Document" if processed_path else "")
    if processed_path:
        cell.hyperlink = document_url(processed_path)
        cell.font = LINK_FONT


def build_workbook(records: list[dict]) -> Workbook:
    wb = Workbook()
    ws_approved = wb.active
    ws_approved.title = "Approved"
    ws_review = wb.create_sheet("Needs Review")

    write_headers(ws_approved, APPROVED_HEADERS)
    write_headers(ws_review, REVIEW_HEADERS)

    approved_row = 2
    review_row = 2

    for rec in records:
        status = rec.get("status")
        if status not in ("approved", "needs_review"):
            continue  # errors/ files are not part of the Excel output

        data = rec.get("extracted_data", {})
        row_values = [
            data.get("invoice_number"),
            data.get("invoice_date"),
            data.get("vendor_name"),
            data.get("subtotal"),
            data.get("tax"),
            data.get("total"),
        ]
        doc_col = len(row_values) + 1

        if status == "approved":
            for col, val in enumerate(row_values, start=1):
                ws_approved.cell(row=approved_row, column=col, value=val)
            add_document_hyperlink(ws_approved, approved_row, doc_col, rec.get("processed_path"))
            approved_row += 1
        else:
            for col, val in enumerate(row_values, start=1):
                ws_review.cell(row=review_row, column=col, value=val)
            add_document_hyperlink(ws_review, review_row, doc_col, rec.get("processed_path"))

            reasons = rec.get("review_reasons", [])
            ws_review.cell(row=review_row, column=doc_col + 1, value="; ".join(reasons))

            fill = RED_FILL if is_critical(reasons) else YELLOW_FILL
            for col in range(1, doc_col + 2):
                ws_review.cell(row=review_row, column=col).fill = fill
            review_row += 1

    autosize_columns(ws_approved, APPROVED_HEADERS)
    autosize_columns(ws_review, REVIEW_HEADERS)
    ws_review.column_dimensions[get_column_letter(len(REVIEW_HEADERS))].width = 60

    return wb


def latest_log_path() -> Path:
    logs = sorted(LOGS_DIR.glob("run_*.jsonl"))
    if not logs:
        raise FileNotFoundError(f"No run logs found in {LOGS_DIR}. Run src/batch.py first.")
    return logs[-1]


def main():
    parser = argparse.ArgumentParser(description="Build the Excel output from batch run log(s).")
    parser.add_argument("logs", nargs="*", type=Path, help="Log file(s) (default: latest in logs/)")
    parser.add_argument("-o", "--output", type=Path,
                         help="Output .xlsx path (default: output/invoices_YYYY-MM-DD.xlsx)")
    args = parser.parse_args()

    try:
        log_paths = args.logs or [latest_log_path()]
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        sys.exit(1)

    for p in log_paths:
        if not p.exists():
            print(f"Log file not found: {p}", file=sys.stderr)
            sys.exit(1)

    records = load_records(log_paths)
    if not records:
        print("No records found in log file(s).", file=sys.stderr)
        sys.exit(1)

    wb = build_workbook(records)

    output_path = args.output or (OUTPUT_DIR / f"invoices_{date.today().isoformat()}.xlsx")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)

    approved_count = sum(1 for r in records if r.get("status") == "approved")
    review_count = sum(1 for r in records if r.get("status") == "needs_review")
    skipped = len(records) - approved_count - review_count
    print(f"Wrote {output_path.relative_to(ROOT)}: {approved_count} approved, {review_count} needs review"
          + (f" ({skipped} error records skipped)" if skipped else ""))


if __name__ == "__main__":
    main()
