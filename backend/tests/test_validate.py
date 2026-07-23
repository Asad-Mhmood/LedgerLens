import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))

from validate import validate_invoice  # noqa: E402


def clean_invoice(**overrides) -> dict:
    data = {
        "invoice_number": "INV-0034",
        "invoice_date": "2026-06-15",
        "vendor_name": "Al-Karam Traders",
        "line_items": [
            {"description": "Panadol Extra 20s", "quantity": 10, "unit_price": 120.0, "amount": 1200.0},
        ],
        "subtotal": 1200.0,
        "tax": 60.0,
        "total": 1260.0,
        "field_confidence": {
            "invoice_number": "high",
            "invoice_date": "high",
            "vendor_name": "high",
            "line_items": "high",
            "subtotal": "high",
            "tax": "high",
            "total": "high",
        },
    }
    data.update(overrides)
    return data


def test_clean_invoice_is_approved():
    result = validate_invoice(clean_invoice(), set())
    assert result["needs_review"] is False
    assert result["review_reasons"] == []


def test_math_mismatch_flagged():
    data = clean_invoice(total=1500.0)
    result = validate_invoice(data, set())
    assert result["needs_review"] is True
    assert any("total says 1,500.00" in r for r in result["review_reasons"])


def test_missing_vendor_flagged():
    data = clean_invoice(vendor_name="")
    result = validate_invoice(data, set())
    assert result["needs_review"] is True
    assert "missing vendor name" in result["review_reasons"]


def test_missing_total_flagged():
    data = clean_invoice(total=None)
    result = validate_invoice(data, set())
    assert result["needs_review"] is True
    assert "missing total" in result["review_reasons"]


def test_invalid_date_format_flagged():
    data = clean_invoice(invoice_date="15/06/2026")
    result = validate_invoice(data, set())
    assert result["needs_review"] is True
    assert any("not a valid YYYY-MM-DD date" in r for r in result["review_reasons"])


def test_negative_amount_flagged():
    data = clean_invoice()
    data["line_items"][0]["amount"] = -50.0
    result = validate_invoice(data, set())
    assert result["needs_review"] is True
    assert any("negative amount" in r for r in result["review_reasons"])


def test_zero_total_flagged():
    data = clean_invoice(total=0.0)
    result = validate_invoice(data, set())
    assert result["needs_review"] is True
    assert any("non-positive" in r for r in result["review_reasons"])


def test_low_confidence_field_flagged():
    data = clean_invoice()
    data["field_confidence"]["invoice_number"] = "low"
    result = validate_invoice(data, set())
    assert result["needs_review"] is True
    assert any("invoice_number' as low confidence" in r for r in result["review_reasons"])


def test_rounding_tolerance_within_1_pkr_passes():
    data = clean_invoice(total=1260.7)  # 0.7 PKR off, within tolerance
    result = validate_invoice(data, set())
    assert result["needs_review"] is False


def test_duplicate_invoice_flagged_on_second_pass():
    seen: set = set()
    first = validate_invoice(clean_invoice(), seen)
    assert first["needs_review"] is False

    second = validate_invoice(clean_invoice(), seen)
    assert second["needs_review"] is True
    assert any("duplicate" in r for r in second["review_reasons"])


def test_duplicate_check_is_case_and_whitespace_insensitive():
    seen: set = set()
    validate_invoice(clean_invoice(), seen)

    dupe = validate_invoice(clean_invoice(vendor_name="  al-karam traders  "), seen)
    assert dupe["needs_review"] is True
    assert any("duplicate" in r for r in dupe["review_reasons"])


def test_multiple_failures_all_reported():
    data = clean_invoice(vendor_name="", invoice_date="bad-date", total=99999.0)
    result = validate_invoice(data, set())
    assert result["needs_review"] is True
    assert len(result["review_reasons"]) >= 3
