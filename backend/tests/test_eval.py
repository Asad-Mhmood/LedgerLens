import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))

from eval import compare_fields, line_items_match, normalize_str, numbers_match, summarize  # noqa: E402


def expected_invoice(**overrides):
    data = {
        "invoice_number": "INV-0034",
        "invoice_date": "2026-06-15",
        "vendor_name": "Al-Karam Traders",
        "line_items": [
            {"description": "Panadol", "quantity": 10, "unit_price": 120.0, "amount": 1200.0},
            {"description": "Disprin", "quantity": 20, "unit_price": 45.0, "amount": 900.0},
        ],
        "subtotal": 2100.0,
        "tax": 105.0,
        "total": 2205.0,
    }
    data.update(overrides)
    return data


def test_normalize_str_collapses_whitespace_and_case():
    assert normalize_str("  Al-Karam   Traders ") == normalize_str("al-karam traders")


def test_numbers_match_within_tolerance():
    assert numbers_match(100.0, 100.9, tolerance=1.0)
    assert not numbers_match(100.0, 101.1, tolerance=1.0)


def test_numbers_match_handles_non_numeric():
    assert not numbers_match(None, 100.0)
    assert not numbers_match("abc", 100.0)


def test_line_items_match_same_count_and_sum():
    predicted = [{"amount": 500.0}, {"amount": 700.0}]
    expected = [{"amount": 600.0}, {"amount": 600.0}]
    assert line_items_match(predicted, expected)  # sums both 1200


def test_line_items_mismatch_different_count():
    predicted = [{"amount": 1200.0}]
    expected = [{"amount": 600.0}, {"amount": 600.0}]
    assert not line_items_match(predicted, expected)


def test_line_items_mismatch_different_sum():
    predicted = [{"amount": 500.0}, {"amount": 600.0}]
    expected = [{"amount": 600.0}, {"amount": 600.0}]
    assert not line_items_match(predicted, expected)


def test_compare_fields_all_correct():
    expected = expected_invoice()
    predicted = expected_invoice()
    results = compare_fields(predicted, expected)
    assert all(results.values())


def test_compare_fields_catches_wrong_total():
    expected = expected_invoice()
    predicted = expected_invoice(total=9999.0)
    results = compare_fields(predicted, expected)
    assert results["total"] is False
    assert results["subtotal"] is True


def test_compare_fields_vendor_name_case_insensitive():
    expected = expected_invoice(vendor_name="Al-Karam Traders")
    predicted = expected_invoice(vendor_name="al-karam traders")
    results = compare_fields(predicted, expected)
    assert results["vendor_name"] is True


def test_summarize_computes_field_accuracy():
    results = [
        {
            "name": "a",
            "status": "approved",
            "all_correct": True,
            "field_results": {"invoice_number": True, "invoice_date": True, "vendor_name": True,
                               "subtotal": True, "tax": True, "total": True, "line_items": True},
        },
        {
            "name": "b",
            "status": "needs_review",
            "all_correct": False,
            "field_results": {"invoice_number": True, "invoice_date": True, "vendor_name": True,
                               "subtotal": False, "tax": True, "total": False, "line_items": True},
        },
    ]
    summary = summarize(results)
    assert summary["n_evaluated"] == 2
    assert summary["field_accuracy"]["total"] == 0.5
    assert summary["field_accuracy"]["invoice_number"] == 1.0
    assert summary["record_level_accuracy"] == 0.5


def test_summarize_review_flagging_recall_and_precision():
    # one wrong invoice that got flagged (good recall), one correct invoice
    # that also got flagged (hurts precision)
    results = [
        {
            "name": "wrong_and_flagged",
            "status": "needs_review",
            "all_correct": False,
            "field_results": {"invoice_number": False, "invoice_date": True, "vendor_name": True,
                               "subtotal": True, "tax": True, "total": True, "line_items": True},
        },
        {
            "name": "correct_but_flagged",
            "status": "needs_review",
            "all_correct": True,
            "field_results": {"invoice_number": True, "invoice_date": True, "vendor_name": True,
                               "subtotal": True, "tax": True, "total": True, "line_items": True},
        },
    ]
    summary = summarize(results)
    assert summary["review_flagging_recall"] == 1.0  # the 1 wrong invoice was flagged
    assert summary["review_flagging_precision"] == 0.5  # 1 of 2 flagged invoices was actually wrong
