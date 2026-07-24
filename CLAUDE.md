# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

LedgerLens is an invoice data extraction tool: a folder (or upload) of invoice
images/PDFs in, structured validated data + an Excel workbook out, with
uncertain entries flagged for human review rather than silently guessed.
Full product spec, fixed extraction schema, and phase plan live in
`PROJECT_SPEC.md` — read it before making product-scope decisions (what's
in/out of Phase 1, the exact JSON schema, the Excel output structure).

Two independent apps in one repo:
- `backend/` — Python. The extraction/validation/file-management pipeline,
  plus a thin FastAPI layer over it.
- `frontend/` — Next.js 16 (App Router) + TypeScript + Tailwind + shadcn/ui.
  Calls the backend over HTTP; holds no business logic of its own.

They are developed and run independently (two dev servers, no shared build).

## Commands

### Backend (run from `backend/`)

```bash
python -m venv venv && ./venv/Scripts/python.exe -m pip install -r requirements.txt   # setup (Windows)
./venv/Scripts/python.exe -m uvicorn app.main:app --port 8000 --reload                 # run the API
./venv/Scripts/python.exe -m pytest tests/ -v                                          # all tests
./venv/Scripts/python.exe -m pytest tests/test_validate.py::test_math_mismatch_flagged # single test
```

Requires `backend/.env` with `GEMINI_API_KEY` (see `backend/.env.example`) — a
free Google AI Studio key, not Anthropic, despite `PROJECT_SPEC.md` naming
Claude as the preferred vision API (see Architecture notes below for why).

The pipeline scripts are also directly runnable CLI tools, independent of the
FastAPI app:

```bash
./venv/Scripts/python.exe pipeline/extract.py path/to/invoice.jpg           # one image -> JSON
./venv/Scripts/python.exe pipeline/batch.py --input-dir invoices_in         # batch-process a folder
./venv/Scripts/python.exe pipeline/excel_writer.py                         # build .xlsx from latest logs/run_*.jsonl
./venv/Scripts/python.exe pipeline/eval.py                                  # accuracy eval against eval/ ground truth
```

### Frontend (run from `frontend/`)

```bash
npm install
npm run dev      # dev server on :3000, expects backend on :8000 (NEXT_PUBLIC_API_BASE_URL in .env.local)
npm run build    # production build — also the fastest way to catch type errors across the app
npm run lint
npx tsc --noEmit # typecheck only
```

**Read `frontend/AGENTS.md` before writing frontend code.** This Next.js
version (16.2.11) has diverged from older/training-data conventions —
`middleware.ts` is renamed `proxy.ts`, `shadcn` CLI uses a different
`--base radix|base|aria` model than older docs describe, etc.

## Architecture

### Backend: pipeline vs. API layer

`backend/pipeline/*.py` are plain scripts with top-level imports (`from
extract import ...`), not a package — this is deliberate so each one stays
directly runnable (`python pipeline/batch.py`) for manual testing without
going through the API. `backend/app/main.py` imports them by inserting
`pipeline/` onto `sys.path` rather than using package-relative imports; keep
that pattern if you add new pipeline modules the API needs to call.

Data flows through the pipeline as a plain `dict` matching the fixed schema
in `PROJECT_SPEC.md` (`invoice_number`, `line_items`, `field_confidence`,
`needs_review`, `review_reasons`, ...). Each stage adds to the same dict
rather than transforming it into a new type:
1. `extract.py` — one Gemini vision call -> parsed JSON dict + `_meta` (token counts).
2. `validate.py` — pure deterministic checks (`validate_invoice`), no AI. Sets
   `needs_review`/`review_reasons`, overwriting whatever the model itself guessed.
3. `batch.py` — `process_file()` ties extract+validate together, handles
   PDF->image conversion, retries, and files the *original* document into
   `processed/YYYY-MM/` (renamed to invoice number) or `errors/` (with a
   reason logged to `errors/error_log.txt`). Nothing is ever silently
   dropped — every input file ends up in exactly one of those two places.
4. `excel_writer.py` — reads `logs/run_*.jsonl` (or records passed directly)
   and builds the two-sheet (`Approved` / `Needs Review`) workbook with
   document hyperlinks and severity-based yellow/red fill.
5. `eval.py` — reuses `extract` + `validate` against `eval/ground_truth/*.json`,
   comparing field-by-field (see `eval/README.md` for what's real vs. a
   placeholder benchmark set).

### FastAPI layer (`backend/app/main.py`)

Thin HTTP wrapper, not a rewrite — `/api/process` calls the exact same
`process_file()` used by the CLI batch script, so behavior stays identical
between `python pipeline/batch.py` and the web app. No database: duplicate
invoice detection persists across web requests via a flat file
(`backend/data/seen_keys.json`), loaded/saved per request. `/api/documents/{path}`
serves files from `processed/` with a path-containment check — don't remove
that check when touching this endpoint.

### Frontend

Everything under `app/` and `components/` is client-rendered (`'use client'`)
— there's no server-side data dependency to justify Server Components here;
the whole app is upload-triggered browser interactivity calling out to the
FastAPI backend via `lib/api.ts`. `lib/types.ts` mirrors the backend's record
shape by hand; if the backend response shape changes, update both sides.

Multi-file upload processes files **sequentially, one HTTP request per
file** (not one batched request) so the UI can show real per-file progress —
see `handleProcess` in `components/dashboard.tsx`.

### Known deviations from `PROJECT_SPEC.md`'s suggested tech stack

Each was a deliberate substitution for a practical blocker, not a
reinterpretation of product scope:
- **Gemini, not Claude/Anthropic**, for the vision API — no paid API access
  available; Google AI Studio's free tier was the viable option. Model is
  pinned to a specific version (`extract.py`'s `MODEL` constant) rather than
  a `-latest` alias, because free-tier rate limits vary sharply by model
  generation and an alias silently repointing to a stricter-quota model
  breaks batch processing.
- **PyMuPDF, not `pdf2image`**, for PDF->image conversion — `pdf2image`
  needs the Poppler system binary, which isn't installed and adds Windows
  setup friction; PyMuPDF is pure pip-install.
- **No OpenCV preprocessing yet** (deskew/contrast enhancement) — deferred
  because there are no skewed/photographed real invoices to tune it against
  yet; still an open Phase 1 gap, see `PROJECT_SPEC.md`.
- Excel output uses `openpyxl` directly rather than `pandas` + `openpyxl` —
  fine-grained per-cell hyperlinks and fill styling made `pandas` an
  unneeded extra dependency for this part.

### Test data provenance

`backend/samples/downloaded/` and `backend/eval/images/` are **not** real
Pakistani invoices (the actual target documents per spec) — they're a
publicly available synthetic OCR-training dataset (see
`samples/downloaded/README.md`), used to exercise the pipeline until real
samples are available. `eval/ground_truth/*.json` was hand-transcribed by
independently reading each image, not derived from model output — treat
that independence as load-bearing if you regenerate or extend the eval set.
