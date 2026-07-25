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

`backend/samples/generate_stress_test_invoices.py` and
`generate_handwritten_test_invoice.py` generate additional synthetic images
that probe specific gaps: mixed Urdu/English RTL text, lakh-style PKR digit
grouping, 17% GST/NTN fields, simulated phone-photo degradation (skew/blur/
noise), and font-rendered "handwriting". Their outputs land in
`eval/images/` with matching hand-authored ground truth in
`eval/ground_truth/` (`stress_urdu_mixed*`, `stress_handwritten`). Two
implementation notes if you touch these generators:
- The installed Nastaliq font (`Jameel Noori Nastaleeq.ttf`) renders as
  blank glyphs through PIL/FreeType — it needs OpenType ligature shaping
  PIL doesn't do. Use Arial for Urdu text instead (verified working).
- Urdu/mixed-script strings must go through `arabic_reshaper.reshape()` then
  `bidi.algorithm.get_display()` before `ImageDraw.text()` — PIL does not
  shape or reorder RTL text itself.

## Deployment

**Live**: frontend on Vercel (`https://frontend-omega-pied-13.vercel.app`),
backend on PythonAnywhere (`https://asad11k.pythonanywhere.com`). Both free
tiers, no card on either account.

### Platforms ruled out — don't re-attempt without new information

- **Render** — rejected. Both the Blueprint flow (`render.yaml` at repo
  root is a record of this attempt, **not used** in the live deployment)
  and the manual "New Web Service" flow demanded a credit card despite
  Render's advertised card-free free tier. Confirmed via Render's own
  community forum as a known issue with Blueprint deploys specifically,
  not something specific to this account — but it blocked the plain
  "New Web Service" path too when actually tried.
- **Hugging Face Spaces** — rejected. Docker SDK (required to run FastAPI)
  now requires a paid PRO plan to create, even on a free personal account —
  a recent HF policy change ("Spaces changed to paid" is an active
  complaint thread on their own forum).

### Backend: PythonAnywhere

Free "Beginner" account, using their **ASGI hosting** (still a beta
feature as of this writing) via the `pa` CLI tool, not their older
WSGI-only web app config.

**Critical gotcha, already fixed but worth understanding**: PythonAnywhere
free accounts route all outbound internet through a whitelist proxy
(`http://proxy.server:3128`), auto-injected as `http_proxy`/`https_proxy`
env vars in interactive Bash consoles — but **not** automatically present
in the ASGI-hosted website's process environment. Without it, every Gemini
API call failed with `[Errno 101] Network is unreachable` (a raw OS routing
failure, not an HTTP 403 — that's the tell that it's a missing-proxy issue,
not a whitelist-content issue). Fixed by adding `HTTP_PROXY`, `HTTPS_PROXY`,
`http_proxy`, `https_proxy` (all four, case variants) to `backend/.env` on
the server. `httpx` (used internally by `google-genai`) respects these via
`trust_env=True`, its default.

**Initial setup** (already done; documented in case the account needs
recreating):
```bash
# In a PythonAnywhere Bash console:
git clone https://github.com/Asad-Mhmood/LedgerLens.git
mkvirtualenv ledgerlens --python=python3.11
pip install -r ~/LedgerLens/backend/requirements.txt
pip install --upgrade pythonanywhere   # the `pa` CLI

# Create an API token first: Account page -> API Token tab -> Create a new
# API token, THEN start a *new* console (tokens aren't visible in consoles
# opened before the token existed) before running `pa website create`.

cat > ~/LedgerLens/backend/.env << 'EOF'
GEMINI_API_KEY=<your key>
ALLOWED_ORIGINS=https://frontend-omega-pied-13.vercel.app,http://localhost:3000
PUBLIC_BASE_URL=https://asad11k.pythonanywhere.com
HTTP_PROXY=http://proxy.server:3128
HTTPS_PROXY=http://proxy.server:3128
http_proxy=http://proxy.server:3128
https_proxy=http://proxy.server:3128
EOF

pa website create --domain asad11k.pythonanywhere.com --command \
  '/home/asad11k/.virtualenvs/ledgerlens/bin/uvicorn --app-dir /home/asad11k/LedgerLens/backend/app --uds ${DOMAIN_SOCKET} main:app'
```

**Redeploying backend changes**:
```bash
# In a PythonAnywhere Bash console:
cd ~/LedgerLens && git pull
workon ledgerlens && pip install -r backend/requirements.txt  # if deps changed
pa website reload --domain asad11k.pythonanywhere.com
```

**Storage note**: unlike Render's free tier (ephemeral disk, wiped on every
restart), PythonAnywhere gives a real persistent home directory — this is
why we ended up here partly by necessity, but it's also a genuine win:
`processed/`, `errors/`, and `data/seen_keys.json` (duplicate detection)
survive restarts, not just live sessions.

### Frontend: Vercel

Deployed via the Vercel CLI (already authenticated in this environment as
of this writing — check with `vercel whoami`).

```bash
cd frontend
vercel link --yes                                    # one-time, creates .vercel/project.json
echo "https://asad11k.pythonanywhere.com" | vercel env add NEXT_PUBLIC_API_BASE_URL production
vercel --prod                                         # deploy
```

`NEXT_PUBLIC_API_BASE_URL` is inlined at **build time** (Next.js
convention for `NEXT_PUBLIC_*` vars) — it must be set in the Vercel
project before running `vercel --prod`, not just in a local `.env` file,
since Vercel builds remotely from uploaded source.

**Redeploying frontend changes**: `cd frontend && vercel --prod`. No other
steps needed unless env vars changed.

### Environment variables reference

| Variable | Set where | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | `backend/.env` (local + PythonAnywhere) | Gemini API auth, never commit |
| `ALLOWED_ORIGINS` | `backend/.env` | Comma-separated CORS allowlist; must include the live Vercel URL |
| `PUBLIC_BASE_URL` | `backend/.env` (PythonAnywhere only) | Backend's own public URL — makes Excel document hyperlinks resolve correctly when the exported file is opened on someone else's machine (see `excel_writer.py`'s `PUBLIC_BASE_URL`) |
| `HTTP_PROXY` / `HTTPS_PROXY` / `http_proxy` / `https_proxy` | `backend/.env` (PythonAnywhere only) | Routes outbound API calls through PythonAnywhere's free-tier whitelist proxy — omit for local dev, required in production |
| `NEXT_PUBLIC_API_BASE_URL` | Vercel project env vars (production) + `frontend/.env.local` (dev) | Frontend's backend base URL, inlined at build time |

### If deployment breaks

- **Frontend can't reach backend / CORS errors**: check `ALLOWED_ORIGINS`
  on PythonAnywhere includes the exact current Vercel URL (Vercel can
  assign a new URL on some redeploys — check `vercel ls` or the dashboard),
  then `pa website reload`.
- **"Network is unreachable" from the backend**: the proxy env vars are
  missing or the ASGI process wasn't reloaded after adding them — see the
  gotcha above.
- **Document links in Excel/UI 404**: `PUBLIC_BASE_URL` unset/wrong, or the
  referenced file was in `processed/` on a since-recreated PythonAnywhere
  account (storage is persistent but tied to that one account/filesystem).
