# LedgerLens

Invoice data extraction tool: drop in invoice images/PDFs, get structured
validated data + an Excel workbook out, with anything the system is
uncertain about flagged for human review instead of silently guessed.

Built as a portfolio project targeting Pakistani small/mid-size businesses
(distributors, pharmacies, importers, accounting firms) who currently
retype printed invoices into Excel by hand. Full product spec, the fixed
extraction schema, and the phase plan live in [`PROJECT_SPEC.md`](./PROJECT_SPEC.md).

**Live app**: https://frontend-omega-pied-13.vercel.app
(backend API: https://asad11k.pythonanywhere.com)

## What it does

1. Upload a photo, scan, or PDF of a printed invoice.
2. A vision LLM (Gemini) extracts structured fields — invoice number, date,
   vendor, line items, subtotal, tax, total — with a per-field confidence
   rating.
3. Deterministic Python validation (no AI) double-checks the math, required
   fields, formats, and duplicates. Anything that fails is routed to
   **Needs Review** with a specific human-readable reason — never silently
   dropped or silently guessed.
4. Results show live in the web UI, and export to a two-sheet Excel
   workbook (Approved / Needs Review) with clickable links back to the
   original document and color-coded flagged rows.

## Architecture

Two independent apps in one repo, developed and deployed separately:

```
backend/            Python — extraction/validation/file-management pipeline
  pipeline/          extract.py, validate.py, batch.py, excel_writer.py, eval.py
                      (plain runnable scripts, not a package — see CLAUDE.md)
  app/main.py        Thin FastAPI layer over the pipeline (used by the web app)
  eval/               Accuracy evaluation harness + hand-verified ground truth
  samples/            Test invoice images (synthetic; see samples/downloaded/README.md)
  tests/              pytest unit tests

frontend/            Next.js 16 (App Router) + TypeScript + Tailwind + shadcn/ui
                      Calls the backend over HTTP; no business logic of its own
```

```
                    ┌─────────────┐        ┌──────────────┐        ┌────────────┐
  invoice image →   │  Next.js UI │  HTTP  │  FastAPI     │  API   │  Gemini    │
  or folder         │  (Vercel)   │ ─────► │  (PythonAny- │ call   │  (Google   │
                    │             │ ◄───── │  where)      │ ─────► │  AI Studio)│
                    └─────────────┘  JSON  └──────┬───────┘        └────────────┘
                                                    │
                                          deterministic validation
                                          (math check, required
                                           fields, format, dupes)
                                                    │
                                                    ▼
                                     processed/ or errors/ + Excel export
```

See [`CLAUDE.md`](./CLAUDE.md) for the full architectural writeup (data
flow through the pipeline, why each stage is structured the way it is,
and every deliberate deviation from the spec's suggested tech stack).

## Tech stack

- **Backend**: Python 3.11+, FastAPI, Gemini API (`google-genai`), PyMuPDF
  (PDF→image), openpyxl (Excel), pytest
- **Frontend**: Next.js 16, TypeScript, Tailwind CSS, shadcn/ui
- **Hosting**: Vercel (frontend), PythonAnywhere (backend) — both free
  tiers, no credit card on either (see [Deployment](#deployment) for why
  these specific platforms and what else was tried)

## Getting started (local development)

### Prerequisites

- Python 3.10+ (some code uses `X | None` type-hint syntax)
- Node.js 20+
- A free Gemini API key from [aistudio.google.com](https://aistudio.google.com)
  (no card required)

### Backend

```bash
cd backend
python -m venv venv
./venv/Scripts/python.exe -m pip install -r requirements.txt   # Windows
# source venv/bin/activate && pip install -r requirements.txt  # macOS/Linux

cp .env.example .env
# edit .env, set GEMINI_API_KEY=<your key>

./venv/Scripts/python.exe -m uvicorn app.main:app --port 8000 --reload
```

API now running at `http://localhost:8000` — check `http://localhost:8000/api/health`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

App now running at `http://localhost:3000`, expecting the backend at
`http://localhost:8000` (configured via `frontend/.env.local`,
`NEXT_PUBLIC_API_BASE_URL`).

### Using the pipeline without the web app

Every pipeline stage is also a standalone CLI script — useful for testing
without spinning up either server:

```bash
cd backend
./venv/Scripts/python.exe pipeline/extract.py path/to/invoice.jpg     # one image -> JSON
./venv/Scripts/python.exe pipeline/batch.py --input-dir invoices_in   # batch-process a folder
./venv/Scripts/python.exe pipeline/excel_writer.py                    # build .xlsx from latest run log
```

## Testing

```bash
cd backend
./venv/Scripts/python.exe -m pytest tests/ -v
```

31 unit tests covering validation logic, Excel generation, and the eval
harness's comparison functions — all deterministic, no API calls.

### Accuracy evaluation

```bash
./venv/Scripts/python.exe pipeline/eval.py
```

Runs the real extraction + validation pipeline against a hand-verified
ground-truth set (`backend/eval/`) and reports honest field-level accuracy,
record-level accuracy, and whether the review-flagging system actually
catches the invoices it should. See `backend/eval/README.md` for exactly
what's in the current benchmark set and its limitations (small, mostly
non-Pakistani sample images — real Pakistani invoices are the main
remaining gap toward a production-ready accuracy number).

## Deployment

The live app runs on two free-tier platforms with no credit card on
either. Getting there took three attempts — documented here in full since
the first two failures aren't obvious until you hit them:

### Platforms that didn't work out

| Platform | Result | Why |
|---|---|---|
| **Render** | ❌ Rejected | Both the Blueprint deploy flow and the plain "New Web Service" flow demanded a credit card, despite Render's advertised free tier not requiring one. A `render.yaml` remains in the repo root as a record of this attempt — it is **not** used by the live deployment. |
| **Hugging Face Spaces** | ❌ Rejected | Docker SDK (required to host FastAPI) now requires a paid PRO plan to create at all — a recent policy change on HF's end. |
| **PythonAnywhere** | ✅ What's live | Free "Beginner" tier, no card, genuine persistent storage. Required one non-obvious fix (below). |

### The PythonAnywhere backend

Deployed using PythonAnywhere's **ASGI hosting** (a beta feature) via
their `pa` CLI tool, running the same `uvicorn app.main:app` used locally.

**The one real gotcha**: PythonAnywhere free accounts route all outbound
internet access through a whitelist proxy. That proxy is auto-configured
in interactive Bash consoles (as `http_proxy`/`https_proxy` env vars) but
was **not** automatically present in the ASGI-hosted website's own process
environment — every Gemini API call failed with `[Errno 101] Network is
unreachable`. Fixed by explicitly setting `HTTP_PROXY`/`HTTPS_PROXY` (and
lowercase variants) in the backend's `.env` file on the server; `httpx`
(used internally by the Gemini SDK) picks these up automatically.

Full step-by-step setup and redeploy commands are in
[`CLAUDE.md`](./CLAUDE.md#deployment) — that version is kept precise and
copy-pasteable since it's what an agent (or future you) would actually run.

### The Vercel frontend

Standard Vercel deployment via CLI (`vercel link`, set
`NEXT_PUBLIC_API_BASE_URL` as a production env var, `vercel --prod`). The
only non-default step: `NEXT_PUBLIC_*` variables are inlined at **build
time**, so the backend URL has to be set in Vercel's project settings
before deploying, not just in a local `.env` file.

### Environment variables

| Variable | Where | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | Backend `.env` | Gemini API authentication |
| `ALLOWED_ORIGINS` | Backend `.env` | CORS allowlist, comma-separated |
| `PUBLIC_BASE_URL` | Backend `.env` (production only) | Makes Excel document hyperlinks resolve on someone else's machine |
| `HTTP_PROXY` / `HTTPS_PROXY` | Backend `.env` (PythonAnywhere only) | Routes API calls through the free-tier whitelist proxy |
| `NEXT_PUBLIC_API_BASE_URL` | Vercel project env vars / `frontend/.env.local` | Backend base URL, inlined at build time |

## Known limitations / honest gaps

Stated plainly, matching the spec's own "report accuracy honestly" bar:

- **No real Pakistani invoices tested yet.** All test/eval images are
  either synthetic or a public non-Pakistani OCR-training dataset. Measured
  accuracy (see `backend/eval/`) is a real number, but on the wrong
  documents — real Pakistani printed invoices (mixed Urdu/English, PKR
  formatting, real print/photo quality) are the single highest-value next
  step.
- **No OpenCV preprocessing** (deskew/contrast enhancement) — deferred
  because there were no skewed/photographed real invoices to tune it
  against. Synthetic "phone photo" stress tests (skew/blur/noise) passed
  without it, but that's a weaker signal than real photos would give.
- **Handwriting is explicitly out of scope** per the spec (informal Urdu
  "kachi parchi" receipts are "unreadable even to most humans"). A
  best-effort synthetic test with clean, legible font-rendered handwriting
  extracted correctly, but real handwriting is meaningfully messier than
  any font simulation and remains untested.
- **PythonAnywhere's free tier** has real constraints worth knowing about
  if traffic grows: shared CPU-second quota, and the ASGI hosting feature
  is explicitly beta on PythonAnywhere's own docs.

## Project structure reference

See [`CLAUDE.md`](./CLAUDE.md) for the complete architectural writeup,
including why the pipeline is structured as plain scripts rather than a
package, the full deployment runbook, and every deliberate deviation from
`PROJECT_SPEC.md`'s suggested tech stack (Gemini instead of Claude,
PyMuPDF instead of pdf2image, and others) with the reasoning behind each.
