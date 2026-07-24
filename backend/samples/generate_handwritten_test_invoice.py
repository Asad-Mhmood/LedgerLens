"""
Tests whether the pipeline can handle handwritten invoices, per the direct
question asked: does clear, legible English handwriting with clean numbers
work, even though the spec excludes messy/informal handwritten receipts?

CAVEAT: no real handwriting sample was available, so this uses a
handwriting-style font (Segoe Print) rendering clean, consistent
letterforms -- a best-case simulation, not real human handwriting (no
natural stroke variation, pen pressure, ink bleed, or inconsistency real
handwriting has). If extraction fails even here, real handwriting will
almost certainly fail too. If it succeeds here, that only proves the
best-case works -- real messy handwriting is still an open question.

Usage:
    python samples/generate_handwritten_test_invoice.py
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path(__file__).resolve().parent.parent / "eval" / "images"
HAND_FONT = "segoepr.ttf"
HAND_FONT_BOLD = "segoeprb.ttf"


def font(path, size):
    return ImageFont.truetype(path, size)


def build_invoice():
    W, H = 1000, 1300
    img = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(img)

    f_title = font(HAND_FONT_BOLD, 44)
    f_h = font(HAND_FONT_BOLD, 26)
    f_b = font(HAND_FONT, 26)

    y = 40
    draw.text((40, y), "Zubair Hardware Store", font=f_title, fill="black")
    y += 55
    draw.text((40, y), "Main Bazaar, Faisalabad", font=f_b, fill="black")
    y += 40
    draw.text((40, y), "Phone: 0300-1234567", font=f_b, fill="black")
    y += 60

    draw.text((40, y), "Invoice #: HW-2091", font=f_b, fill="black")
    y += 38
    draw.text((40, y), "Date: 2026-07-20", font=f_b, fill="black")
    y += 38
    draw.text((40, y), "Bill To: Rashid Traders", font=f_b, fill="black")
    y += 60

    cols = [40, 420, 570, 730]
    headers = ["Item", "Qty", "Price", "Amount"]
    for x, h in zip(cols, headers):
        draw.text((x, y), h, font=f_h, fill="black")
    y += 40
    draw.line((40, y, 940, y), fill="black", width=2)
    y += 20

    items = [
        ("Steel Hinges 4 inch", 24, 45.00),
        ("Paint Brush Set", 10, 120.00),
        ("PVC Pipe 1 inch (10ft)", 15, 210.00),
        ("Door Lock Heavy Duty", 8, 650.00),
    ]
    line_items = []
    for desc, qty, price in items:
        amount = qty * price
        line_items.append({"description": desc, "quantity": qty, "unit_price": price, "amount": amount})
        draw.text((cols[0], y), desc, font=f_b, fill="black")
        draw.text((cols[1], y), str(qty), font=f_b, fill="black")
        draw.text((cols[2], y), f"{price:.2f}", font=f_b, fill="black")
        draw.text((cols[3], y), f"{amount:.2f}", font=f_b, fill="black")
        y += 44

    y += 20
    draw.line((570, y, 940, y), fill="black", width=1)
    y += 20

    subtotal = sum(li["amount"] for li in line_items)
    tax = round(subtotal * 0.05, 2)
    total = round(subtotal + tax, 2)

    draw.text((570, y), f"Subtotal: {subtotal:.2f}", font=f_b, fill="black")
    y += 38
    draw.text((570, y), f"Tax (5%): {tax:.2f}", font=f_b, fill="black")
    y += 38
    draw.text((570, y), f"Total: Rs. {total:.2f}", font=f_h, fill="black")
    y += 70

    draw.text((40, y), "Thank you!", font=f_b, fill="black")

    ground_truth = {
        "invoice_number": "HW-2091",
        "invoice_date": "2026-07-20",
        "vendor_name": "Zubair Hardware Store",
        "line_items": line_items,
        "subtotal": subtotal,
        "tax": tax,
        "total": total,
    }
    return img, ground_truth


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    img, ground_truth = build_invoice()
    path = OUT_DIR / "stress_handwritten.png"
    img.save(path)
    print(f"Saved {path}")
    return ground_truth


if __name__ == "__main__":
    gt = main()
    import json
    print(json.dumps(gt, indent=2))
