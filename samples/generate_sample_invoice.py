"""
Generates a synthetic printed-invoice image for pipeline smoke-testing.
Not a substitute for real samples -- swap in real photographed/scanned
invoices under invoices_in/ as soon as they're available.
"""
from PIL import Image, ImageDraw, ImageFont
import os

OUT_PATH = os.path.join(os.path.dirname(__file__), "sample_invoice_01.png")

W, H = 1000, 1300
img = Image.new("RGB", (W, H), "white")
draw = ImageDraw.Draw(img)

def font(size, bold=False):
    name = "arialbd.ttf" if bold else "arial.ttf"
    try:
        return ImageFont.truetype(name, size)
    except OSError:
        return ImageFont.load_default()

f_title = font(34, bold=True)
f_h = font(20, bold=True)
f_b = font(18)

y = 40
draw.text((40, y), "Al-Karam Traders", font=f_title, fill="black"); y += 45
draw.text((40, y), "123 Shahrah-e-Faisal, Karachi, Pakistan", font=f_b, fill="black"); y += 26
draw.text((40, y), "Phone: 021-1234567 | NTN: 1234567-8", font=f_b, fill="black"); y += 50

draw.line((40, y, 960, y), fill="black", width=2); y += 20

draw.text((40, y), "INVOICE", font=f_h, fill="black")
draw.text((700, y), "Invoice #: INV-0034", font=f_b, fill="black"); y += 28
draw.text((700, y), "Date: 2026-06-15", font=f_b, fill="black"); y += 40

draw.text((40, y), "Bill To: Sherazi Pharmacy, Gulshan-e-Iqbal, Karachi", font=f_b, fill="black"); y += 50

# table header
cols = [40, 400, 550, 700, 850]
headers = ["Description", "Qty", "Unit Price", "Amount", ""]
for x, h in zip(cols, headers):
    draw.text((x, y), h, font=f_h, fill="black")
y += 26
draw.line((40, y, 960, y), fill="black", width=1); y += 14

rows = [
    ("Panadol Extra 20s (Box)", "10", "120.00", "1,200.00"),
    ("Disprin 10s (Box)", "20", "45.00", "900.00"),
    ("Surgical Mask (Box of 50)", "5", "350.00", "1,750.00"),
    ("Hand Sanitizer 500ml", "15", "280.00", "4,200.00"),
]
for desc, qty, price, amt in rows:
    draw.text((cols[0], y), desc, font=f_b, fill="black")
    draw.text((cols[1], y), qty, font=f_b, fill="black")
    draw.text((cols[2], y), price, font=f_b, fill="black")
    draw.text((cols[3], y), amt, font=f_b, fill="black")
    y += 30

y += 20
draw.line((550, y, 960, y), fill="black", width=1); y += 14
draw.text((700, y), "Subtotal:", font=f_b, fill="black")
draw.text((850, y), "PKR 8,050.00", font=f_b, fill="black"); y += 28
draw.text((700, y), "Tax (5%):", font=f_b, fill="black")
draw.text((850, y), "PKR 402.50", font=f_b, fill="black"); y += 28
draw.text((700, y), "Total:", font=f_h, fill="black")
draw.text((850, y), "PKR 8,452.50", font=f_h, fill="black"); y += 50

draw.text((40, y), "Thank you for your business.", font=f_b, fill="black")

img.save(OUT_PATH)
print(f"Saved synthetic sample invoice to {OUT_PATH}")
