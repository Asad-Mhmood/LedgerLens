"""
Generates harder synthetic invoices that probe the specific gaps identified
between our test set and real Pakistani printed invoices:
  - mixed Urdu/English text (right-to-left script, shaped via
    arabic_reshaper + python-bidi -- PIL does not do this itself)
  - South Asian lakh/crore number grouping (1,50,000 instead of 150,000)
  - 17% GST + NTN/STRN fields instead of the 10% VAT used in our other samples
  - a degraded "phone photo" variant (skew, blur, noise, uneven lighting)

IMPORTANT CAVEAT: the Urdu text here is my best-effort generation, not
verified by a native speaker or against a real invoice. Treat any accuracy
numbers from this set as a rough signal about *capability* (can the model
handle RTL mixed-script layout and lakh-formatted numbers at all), not a
substitute for real Pakistani samples with real Urdu.

Usage:
    python samples/generate_stress_test_invoices.py
"""
import random
from pathlib import Path

import arabic_reshaper
import numpy as np
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT_DIR = Path(__file__).resolve().parent.parent / "eval" / "images"
URDU_FONT_PATH = "C:/Windows/Fonts/Jameel Noori Nastaleeq.ttf"
LATIN_FONT_REGULAR = "arial.ttf"
LATIN_FONT_BOLD = "arialbd.ttf"


def shaped(text: str) -> str:
    """Reshape Arabic/Urdu letterforms and resolve bidi visual order.
    Safe to call on mixed Urdu/English strings -- Latin runs pass through
    unshaped and bidi.get_display keeps them in correct LTR order within
    the overall RTL/LTR layout."""
    return get_display(arabic_reshaper.reshape(text))


def lakh_format(n: float) -> str:
    """South Asian digit grouping: last 3 digits, then groups of 2.
    150000 -> '1,50,000'. Keeps 2 decimal places like the rest of the app."""
    sign = "-" if n < 0 else ""
    n = abs(n)
    whole = int(n)
    frac = round((n - whole) * 100)
    s = str(whole)
    if len(s) <= 3:
        grouped = s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        parts = []
        while len(rest) > 2:
            parts.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.insert(0, rest)
        grouped = ",".join(parts) + "," + last3
    return f"{sign}{grouped}.{frac:02d}"


def font(path, size):
    return ImageFont.truetype(path, size)


def build_invoice() -> Image.Image:
    W, H = 1100, 1500
    img = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(img)

    # Jameel Noori Nastaleeq (proper calligraphic Nastaliq) renders as blank
    # glyphs through PIL/FreeType's simple text drawing -- Nastaliq needs
    # complex OpenType ligature substitution (HarfBuzz-style shaping) that
    # PIL doesn't perform, so most reshaped presentation-form characters have
    # no matching glyph in that font's cmap. Arial's Arabic coverage uses
    # simpler presentation forms that do resolve correctly. Using Arial for
    # all Urdu text as a result -- verified by visual inspection below.
    f_urdu_title = font(LATIN_FONT_BOLD, 40)
    f_urdu = font(LATIN_FONT_REGULAR, 24)
    f_en_bold = font(LATIN_FONT_BOLD, 26)
    f_en = font(LATIN_FONT_REGULAR, 22)
    f_en_small = font(LATIN_FONT_REGULAR, 18)

    y = 30
    # Vendor name in Urdu (right-aligned, as Urdu letterhead would be) + English below
    vendor_urdu = shaped("الکرم ٹریڈرز")
    bbox = draw.textbbox((0, 0), vendor_urdu, font=f_urdu_title)
    draw.text((W - 40 - (bbox[2] - bbox[0]), y), vendor_urdu, font=f_urdu_title, fill="black")
    y += 60
    draw.text((40, y), "Al-Karam Traders", font=f_en_bold, fill="black")
    y += 32
    draw.text((40, y), "Shahrah-e-Faisal, Karachi, Pakistan", font=f_en_small, fill="black")
    y += 26
    draw.text((40, y), "NTN: 3827491-6   |   STRN: 03-27-4829174-002", font=f_en_small, fill="black")
    y += 45

    draw.line((40, y, W - 40, y), fill="black", width=2)
    y += 25

    # Invoice number / date -- Urdu label + Latin value (numerals stay LTR)
    label = shaped("انوائس نمبر:")
    draw.text((40, y), label, font=f_urdu, fill="black")
    draw.text((260, y + 5), "INV-2026-0091", font=f_en, fill="black")
    date_label = shaped("تاریخ:")
    draw.text((600, y), date_label, font=f_urdu, fill="black")
    draw.text((720, y + 5), "2026-07-15", font=f_en, fill="black")
    y += 60

    to_label = shaped("بنام:")
    draw.text((40, y), to_label, font=f_urdu, fill="black")
    draw.text((160, y + 5), "Sherazi Pharmacy, Gulshan-e-Iqbal, Karachi", font=f_en, fill="black")
    y += 70

    # Table header (mixed: Urdu column labels)
    headers = [shaped("تفصیل") + " / Description", shaped("مقدار") + " Qty",
               shaped("قیمت") + " Rate", shaped("رقم") + " Amount"]
    cols = [40, 560, 730, 880]
    for x, h in zip(cols, headers):
        draw.text((x, y), h, font=f_en, fill="black")
    y += 32
    draw.line((40, y, W - 40, y), fill="black", width=1)
    y += 14

    items = [
        ("Panadol Extra 20s " + shaped("(ڈبہ)"), 12, 145.00),
        ("Disprin 10s " + shaped("(ڈبہ)"), 25, 52.00),
        ("Surgical Mask Box of 50 " + shaped("(ڈبہ)"), 8, 410.00),
        ("Hand Sanitizer 500ml " + shaped("(بوتل)"), 20, 295.00),
        ("Digital Thermometer " + shaped("(عدد)"), 6, 850.00),
    ]
    line_items = []
    for desc, qty, price in items:
        amount = qty * price
        line_items.append({"description": desc, "quantity": qty, "unit_price": price, "amount": amount})
        draw.text((cols[0], y), desc, font=f_en_small, fill="black")
        draw.text((cols[1], y), str(qty), font=f_en_small, fill="black")
        draw.text((cols[2], y), lakh_format(price), font=f_en_small, fill="black")
        draw.text((cols[3], y), lakh_format(amount), font=f_en_small, fill="black")
        y += 34

    y += 20
    draw.line((650, y, W - 40, y), fill="black", width=1)
    y += 16

    subtotal = sum(li["amount"] for li in line_items)
    gst = round(subtotal * 0.17, 2)
    total = round(subtotal + gst, 2)

    subtotal_label = shaped("ذیلی رقم") + " Subtotal:"
    draw.text((650, y), subtotal_label, font=f_en, fill="black")
    draw.text((900, y), lakh_format(subtotal), font=f_en, fill="black")
    y += 32
    gst_label = shaped("ٹیکس") + " GST (17%):"
    draw.text((650, y), gst_label, font=f_en, fill="black")
    draw.text((900, y), lakh_format(gst), font=f_en, fill="black")
    y += 32
    total_label = shaped("کل رقم") + " Total:"
    draw.text((650, y), total_label, font=f_en_bold, fill="black")
    draw.text((900, y), "Rs. " + lakh_format(total), font=f_en_bold, fill="black")
    y += 60

    thanks = shaped("شکریہ")
    draw.text((40, y), thanks + " - Thank you for your business", font=f_en_small, fill="black")

    return img, {
        "invoice_number": "INV-2026-0091",
        "invoice_date": "2026-07-15",
        "vendor_name": "Al-Karam Traders",
        "line_items": [
            {"description": "Panadol Extra 20s", "quantity": 12, "unit_price": 145.00, "amount": 1740.00},
            {"description": "Disprin 10s", "quantity": 25, "unit_price": 52.00, "amount": 1300.00},
            {"description": "Surgical Mask Box of 50", "quantity": 8, "unit_price": 410.00, "amount": 3280.00},
            {"description": "Hand Sanitizer 500ml", "quantity": 20, "unit_price": 295.00, "amount": 5900.00},
            {"description": "Digital Thermometer", "quantity": 6, "unit_price": 850.00, "amount": 5100.00},
        ],
        "subtotal": subtotal,
        "tax": gst,
        "total": total,
    }


def degrade(img: Image.Image, seed: int = 42) -> Image.Image:
    """Simulate a hand-held phone photo: slight rotation, blur, noise, and
    uneven lighting -- none of which our clean synthetic renders have."""
    rng = random.Random(seed)

    # 1. Slight rotation (skew), expand canvas and fill with white
    angle = rng.uniform(-4.5, 4.5)
    rotated = img.rotate(angle, expand=True, fillcolor="white", resample=Image.BICUBIC)

    # 2. Mild perspective-ish crop jitter (simulate imprecise framing) via resize
    w, h = rotated.size
    crop_margin = int(min(w, h) * 0.03)
    rotated = rotated.crop((crop_margin, crop_margin, w - crop_margin, h - crop_margin))

    # 3. Gaussian blur (out-of-focus phone camera)
    blurred = rotated.filter(ImageFilter.GaussianBlur(radius=1.4))

    # 4. Uneven lighting / glare: multiply a soft radial gradient
    arr = np.asarray(blurred).astype(np.float32)
    yy, xx = np.mgrid[0:arr.shape[0], 0:arr.shape[1]]
    cx, cy = rng.uniform(0.2, 0.8) * arr.shape[1], rng.uniform(0.0, 0.4) * arr.shape[0]
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    dist_norm = dist / dist.max()
    glare = 1.15 - 0.35 * dist_norm  # brighter near cx,cy fading outward
    arr *= glare[..., None]

    # 5. Sensor noise
    noise = rng.gauss  # not vectorized; use numpy instead
    noise_arr = np.random.default_rng(seed).normal(0, 5.0, arr.shape)
    arr += noise_arr

    arr = np.clip(arr, 0, 255).astype(np.uint8)
    return Image.fromarray(arr)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    img, ground_truth = build_invoice()

    clean_path = OUT_DIR / "stress_urdu_mixed.png"
    img.save(clean_path)
    print(f"Saved {clean_path}")

    degraded_path = OUT_DIR / "stress_urdu_mixed_photo.png"
    degrade(img).save(degraded_path)
    print(f"Saved {degraded_path}")

    return ground_truth


if __name__ == "__main__":
    gt = main()
    import json
    print(json.dumps(gt, indent=2, ensure_ascii=False))
