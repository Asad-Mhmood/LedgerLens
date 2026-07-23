Source: Voxel51/high-quality-invoice-images-for-ocr on Hugging Face
(https://huggingface.co/datasets/Voxel51/high-quality-invoice-images-for-ocr)

Synthetic invoices (fake company/customer data) built specifically for OCR
testing/training, not real Pakistani printed invoices, no Urdu text, no PKR
formatting. Useful for stress-testing extraction/validation logic against
varied real-world invoice layouts (multi-line items, VAT %, IBAN, different
date formats, decimal-comma numbers) until real Pakistani samples are
available.

Swap in real photographed/scanned invoices under invoices_in/ when you have
them -- that's the only way to validate OCR robustness against skew, glare,
and phone-camera artifacts, and to get an honest accuracy number per the
spec's quality bar.
