"""
Step 1 of the build order: one image in -> validated JSON out.

Sends a single invoice image to Gemini (free-tier vision model) and returns
JSON matching the fixed extraction schema from PROJECT_SPEC.md, including
per-field confidence. No validation-layer routing yet (that's step 2) --
this script only proves the extraction call itself works and produces
well-formed output.

Usage:
    python src/extract.py path/to/invoice.jpg
"""
import argparse
import json
import mimetypes
import sys
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

MODEL = "gemini-3.5-flash-lite"

SCHEMA_INSTRUCTIONS = """You are an invoice data extraction system for Pakistani small business \
invoices. These may contain mixed Urdu/English text and PKR currency formatting.

Extract data from the invoice image and return STRICT JSON matching exactly this schema:

{
  "invoice_number": "string",
  "invoice_date": "YYYY-MM-DD",
  "vendor_name": "string",
  "line_items": [
    {"description": "string", "quantity": 0, "unit_price": 0.0, "amount": 0.0}
  ],
  "subtotal": 0.0,
  "tax": 0.0,
  "total": 0.0,
  "field_confidence": {
    "invoice_number": "high|medium|low",
    "invoice_date": "high|medium|low",
    "vendor_name": "high|medium|low",
    "line_items": "high|medium|low",
    "subtotal": "high|medium|low",
    "tax": "high|medium|low",
    "total": "high|medium|low"
  },
  "needs_review": false,
  "review_reasons": []
}

Rules:
- If a field is illegible, missing, or you are guessing, mark its confidence "low" and add \
a short reason to review_reasons.
- Numbers must be plain numbers (no currency symbols, no thousands separators).
- invoice_date must be normalized to YYYY-MM-DD. If the year is ambiguous, use your best \
judgment and mark confidence "low".
- Do not invent data that is not visibly present on the document."""


SUPPORTED_IMAGE_MIME_TYPES = ("image/png", "image/jpeg", "image/webp")


def load_image(path: Path) -> tuple[str, bytes]:
    mime_type, _ = mimetypes.guess_type(path)
    if mime_type not in SUPPORTED_IMAGE_MIME_TYPES:
        raise ValueError(
            f"Unsupported image type for {path.name}: {mime_type}. "
            "Use PNG, JPG, or WEBP, or a PDF (converted automatically by the batch pipeline)."
        )
    return mime_type, path.read_bytes()


def extract_invoice(client: genai.Client, image_path: Path) -> dict:
    mime_type, image_bytes = load_image(image_path)
    return extract_invoice_from_bytes(client, image_bytes, mime_type)


def extract_invoice_from_bytes(client: genai.Client, image_bytes: bytes, mime_type: str) -> dict:
    response = client.models.generate_content(
        model=MODEL,
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            SCHEMA_INSTRUCTIONS,
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )

    raw_text = (response.text or "").strip()

    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as e:
        raise ValueError(
            f"Model did not return valid JSON: {e}\n--- raw output ---\n{raw_text}"
        ) from e

    usage = response.usage_metadata
    parsed["_meta"] = {
        "model": MODEL,
        "input_tokens": usage.prompt_token_count if usage else None,
        "output_tokens": usage.candidates_token_count if usage else None,
    }
    return parsed


def main():
    parser = argparse.ArgumentParser(description="Extract structured data from one invoice image.")
    parser.add_argument("image", type=Path, help="Path to a PNG/JPG/WEBP invoice image")
    parser.add_argument("-o", "--output", type=Path, help="Optional path to save JSON output")
    args = parser.parse_args()

    if not args.image.exists():
        print(f"Error: file not found: {args.image}", file=sys.stderr)
        sys.exit(1)

    load_dotenv()
    client = genai.Client()  # reads GEMINI_API_KEY from env

    try:
        result = extract_invoice(client, args.image)
    except Exception as e:
        print(f"Extraction failed: {e}", file=sys.stderr)
        sys.exit(1)

    output_json = json.dumps(result, indent=2, ensure_ascii=False)
    print(output_json)

    if args.output:
        args.output.write_text(output_json, encoding="utf-8")
        print(f"\nSaved to {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()
