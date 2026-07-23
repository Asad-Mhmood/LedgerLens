"""
Step 2 of the build order: validation rules + confidence routing.

Deterministic Python checks only -- no AI. Takes one parsed extraction
result (matching the fixed schema from PROJECT_SPEC.md) and decides
Approved vs Needs Review, with specific human-readable reasons.
"""
from datetime import datetime

MATH_TOLERANCE_PKR = 1.0


def check_missing_fields(data: dict) -> list[str]:
    reasons = []
    if data.get("total") is None:
        reasons.append("missing total")
    if not data.get("invoice_date"):
        reasons.append("missing invoice date")
    if not data.get("vendor_name"):
        reasons.append("missing vendor name")
    return reasons


def check_format(data: dict) -> list[str]:
    reasons = []

    date_str = data.get("invoice_date")
    if date_str:
        try:
            datetime.strptime(date_str, "%Y-%m-%d")
        except ValueError:
            reasons.append(f"invoice_date '{date_str}' is not a valid YYYY-MM-DD date")

    total = data.get("total")
    if total is not None:
        try:
            if float(total) <= 0:
                reasons.append(f"total is non-positive ({total})")
        except (TypeError, ValueError):
            reasons.append(f"total '{total}' is not a valid number")

    for i, li in enumerate(data.get("line_items") or [], start=1):
        for label in ("quantity", "unit_price", "amount"):
            val = li.get(label)
            if val is None:
                continue
            try:
                if float(val) < 0:
                    reasons.append(f"line item {i} has negative {label} ({val})")
            except (TypeError, ValueError):
                reasons.append(f"line item {i} has invalid {label} ({val!r})")

    return reasons


def check_math(data: dict) -> list[str]:
    reasons = []
    line_items = data.get("line_items") or []

    try:
        items_sum = sum(float(li.get("amount") or 0) for li in line_items)
    except (TypeError, ValueError):
        return ["one or more line item amounts are not valid numbers"]

    subtotal = data.get("subtotal")
    tax = data.get("tax")
    total = data.get("total")

    if subtotal is not None:
        try:
            subtotal_f = float(subtotal)
            if abs(items_sum - subtotal_f) > MATH_TOLERANCE_PKR:
                reasons.append(
                    f"line items sum to {items_sum:,.2f} but subtotal says {subtotal_f:,.2f}"
                )
        except (TypeError, ValueError):
            reasons.append(f"subtotal '{subtotal}' is not a valid number")

    if total is not None:
        try:
            total_f = float(total)
            base = float(subtotal) if subtotal is not None else items_sum
            tax_f = float(tax) if tax is not None else 0.0
            expected_total = base + tax_f
            if abs(expected_total - total_f) > MATH_TOLERANCE_PKR:
                reasons.append(
                    f"subtotal + tax = {expected_total:,.2f} but total says {total_f:,.2f}"
                )
        except (TypeError, ValueError):
            reasons.append("subtotal, tax, or total is not a valid number")

    return reasons


def check_confidence(data: dict) -> list[str]:
    reasons = []
    confidence = data.get("field_confidence") or {}
    for field, level in confidence.items():
        if str(level).strip().lower() == "low":
            reasons.append(f"model marked '{field}' as low confidence")
    return reasons


def dedupe_key(data: dict) -> tuple:
    vendor = (data.get("vendor_name") or "").strip().lower()
    invoice_number = (data.get("invoice_number") or "").strip().lower()
    total = data.get("total")
    try:
        total_key = round(float(total), 2) if total is not None else None
    except (TypeError, ValueError):
        total_key = total
    return (vendor, invoice_number, total_key)


def check_duplicate(data: dict, seen_keys: set) -> list[str]:
    if dedupe_key(data) in seen_keys:
        return [
            f"duplicate of an already-processed invoice "
            f"(vendor={data.get('vendor_name')!r}, invoice_number={data.get('invoice_number')!r}, "
            f"total={data.get('total')})"
        ]
    return []


def validate_invoice(data: dict, seen_keys: set) -> dict:
    """
    Runs all deterministic checks and overwrites needs_review/review_reasons
    with the authoritative deterministic outcome -- the model's own guess is
    advisory input (via field_confidence) but not the final word.

    Mutates seen_keys by recording this invoice's dedupe key, so a later
    duplicate is still caught even if this one was itself flagged.
    """
    reasons: list[str] = []
    reasons += check_missing_fields(data)
    reasons += check_format(data)
    reasons += check_math(data)
    reasons += check_confidence(data)
    reasons += check_duplicate(data, seen_keys)

    seen_keys.add(dedupe_key(data))

    data["needs_review"] = bool(reasons)
    data["review_reasons"] = reasons
    return data
