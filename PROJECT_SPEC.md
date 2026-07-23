# Invoice Data Extraction Pipeline — Project Specification

## Context
This spec was developed through a planning conversation. It defines an MVP for an
Intelligent Document Processing (IDP) tool targeting Pakistani small/mid-size
businesses (distributors, pharmacies, importers, accounting firms) and
international freelance clients (bookkeeping firms, property managers,
e-commerce sellers). The builder is a developer creating this as a genuine
portfolio project to demonstrate real-world AI engineering skills to clients.

## Problem
Small businesses receive many printed invoices (PDFs, scans, phone photos) and
manually type the data into Excel/accounting software. This is slow and
error-prone. This tool automates extraction while honestly flagging entries it
is not confident about.

**Explicitly out of scope: handwritten Urdu "kachi parchi" receipts.** These are
unreadable even to most humans and are not extractable. Target documents are
computer-printed invoices (may contain mixed Urdu/English text, PKR formatting).

## MVP Scope (Phase 1) — one sentence
Folder of invoice images/PDFs in → one Excel file out, with extracted fields,
a clickable link to the original document per row, and flagged suspicious
entries with reasons.

## Pipeline
1. **Input handling** — accept PDF, JPG, PNG from an `invoices_in/` folder.
   Convert PDFs to images (pdf2image). Basic preprocessing with OpenCV
   (deskew, contrast enhancement).
2. **Extraction** — send each image to a vision-capable LLM API with a prompt
   demanding strict JSON matching the fixed schema below. Ask the model to
   include a per-field confidence rating in the same JSON.
3. **Validation layer** — deterministic Python checks (no AI):
   - Math check: sum(line_item amounts) + tax ≈ total (±1 PKR rounding tolerance)
   - Missing critical field: no total, no date, or no vendor
   - Format check: invalid date, negative or zero amounts, malformed JSON
   - Model uncertainty: any field the LLM marked low-confidence
   - Duplicate check: same vendor + invoice_number + total already seen
4. **Routing** — pass all checks → "Approved". Any failure → "Needs Review"
   with a specific human-readable reason (e.g. "line items sum to 14,660 but
   total says 15,000").
5. **Output** — single Excel workbook (openpyxl/pandas).

## Fixed extraction schema (JSON)
```json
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
  "field_confidence": {"invoice_number": "high|medium|low", "...": "..."},
  "needs_review": false,
  "review_reasons": []
}
```
Fixed schema only for Phase 1. User-defined/custom output formats are Phase 3 —
do not build configuration UI now.

## Excel output structure
One workbook, two sheets:
- **Sheet "Approved"**: invoice_number, invoice_date, vendor_name, subtotal,
  tax, total, document link (hyperlink).
- **Sheet "Needs Review"**: same columns + `reason` column. Rows highlighted
  (yellow/red fill).

**Document attachment decision (already made): hyperlink, NOT embedded images.**
The script copies every processed document into `processed/YYYY-MM/` renamed by
invoice number (e.g. `INV-0034.jpg`) and the Excel row contains a clickable
"View Document" hyperlink to it. Do not embed full images in cells (file-size
explosion). Optional later upgrade: small thumbnails for flagged rows only.

## Folder flow
```
invoices_in/   → [script runs] → processed/YYYY-MM/  (renamed originals)
                               → output/invoices_YYYY-MM-DD.xlsx
                               → errors/              (unreadable files + log)
```
Files that fail entirely must go to `errors/` with a log entry — never silently
dropped. Silent data loss is unacceptable for accounting use.

## Tech stack
- Python 3.11+
- Vision LLM API (Anthropic Claude API preferred; model must support image input)
- pdf2image + Pillow for PDF→image
- OpenCV for preprocessing
- pandas + openpyxl for Excel output
- Streamlit for a simple demo UI (Phase 1.5): drag-drop upload, results table,
  flagged rows in red
- Retry logic on API errors; log every document processed
- Track token usage per document → report "cost per invoice"

## Phases
- **Phase 1 (2–4 weeks)**: the pipeline above, CLI script first, then Streamlit wrapper.
- **Phase 2**: side-by-side review UI (image left, fields right, human edits +
  approves); evaluation harness (50+ real invoices with hand-made ground truth,
  script measuring field-level accuracy); cost tracking; robust failure handling.
- **Phase 3 (only after 1–2 work)**: user-defined output — field selection,
  column renaming, export targets (CSV, Excel, QuickBooks format, webhook).

## Explicitly out of scope for MVP
No user accounts/login, no multi-company support, no payments, no mobile app,
no handwritten-Urdu extraction, no database (filesystem + Excel is enough).

## Quality bar / what "done" means
- Runs end-to-end on 15–20 real photographed Pakistani printed invoices.
- Every input file ends up in exactly one of: Approved sheet, Needs Review
  sheet, or errors/ folder. Nothing disappears.
- Every flag has a specific reason string.
- Measured field-level accuracy reported honestly (target: state the real
  number, e.g. "94% on 50 invoices, 8% routed to review").

## Suggested build order for Claude Code
1. Single script: one image in → validated JSON out (prompt + schema + one
   API call). Test on real samples first.
2. Add validation rules + confidence routing.
3. Add batch folder processing + file management (processed/, errors/).
4. Add Excel writer with two sheets + hyperlinks + row highlighting.
5. Wrap in Streamlit demo UI.
6. Build evaluation harness.
