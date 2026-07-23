import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))

from excel_writer import RED_FILL, YELLOW_FILL, build_workbook  # noqa: E402


def make_record(status, invoice_number, reasons=None):
    return {
        "status": status,
        "processed_path": f"processed/2026-07/{invoice_number}.jpg",
        "review_reasons": reasons or [],
        "extracted_data": {
            "invoice_number": invoice_number,
            "invoice_date": "2026-07-01",
            "vendor_name": "Test Vendor",
            "subtotal": 100.0,
            "tax": 10.0,
            "total": 110.0,
        },
    }


def test_approved_records_go_to_approved_sheet_only():
    records = [make_record("approved", "INV-1")]
    wb = build_workbook(records)
    assert wb["Approved"].max_row == 2
    assert wb["Needs Review"].max_row == 1  # header only


def test_error_records_excluded_from_workbook():
    records = [{"status": "error", "reason": "bad file"}]
    wb = build_workbook(records)
    assert wb["Approved"].max_row == 1
    assert wb["Needs Review"].max_row == 1


def test_minor_reason_gets_yellow_fill():
    records = [make_record("needs_review", "INV-2", ["model marked 'tax' as low confidence"])]
    wb = build_workbook(records)
    ws = wb["Needs Review"]
    cell = ws.cell(row=2, column=1)
    assert cell.fill.start_color.rgb == YELLOW_FILL.start_color.rgb


def test_critical_reason_gets_red_fill():
    records = [make_record("needs_review", "INV-3", ["missing vendor name"])]
    wb = build_workbook(records)
    ws = wb["Needs Review"]
    cell = ws.cell(row=2, column=1)
    assert cell.fill.start_color.rgb == RED_FILL.start_color.rgb


def test_document_hyperlink_set_on_approved_row():
    records = [make_record("approved", "INV-4")]
    wb = build_workbook(records)
    ws = wb["Approved"]
    doc_cell = ws.cell(row=2, column=7)
    assert doc_cell.value == "View Document"
    assert doc_cell.hyperlink is not None
    assert "INV-4.jpg" in doc_cell.hyperlink.target
