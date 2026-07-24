"""
FastAPI backend for the LedgerLens web app.

Thin HTTP layer over the pipeline package (extract/validate/batch/excel_writer)
built in steps 1-4 -- all extraction, validation, file-management, and Excel
logic is unchanged and lives in ../pipeline. This just exposes it over HTTP
for the Next.js frontend:

  POST /api/process              upload files -> extract, validate, file them
                                  into processed/ or errors/, return results
  POST /api/export                results JSON -> a downloadable .xlsx
  GET  /api/documents/{rel_path}  serve an archived document for viewing

No accounts, no database (per spec's Phase 1 scope) -- duplicate detection
persists across requests via a small JSON file (data/seen_keys.json) instead.
"""
import io
import json
import os
import shutil
import sys
import time
from datetime import date, datetime
from pathlib import Path
from typing import List

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from google import genai

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT / "pipeline"))

from batch import DEFAULT_DELAY_SECONDS, PROCESSED_DIR, process_file, unique_destination  # noqa: E402
from excel_writer import build_workbook  # noqa: E402

load_dotenv(BACKEND_ROOT / ".env")

UPLOAD_STAGING_DIR = BACKEND_ROOT / "invoices_in"
UPLOAD_STAGING_DIR.mkdir(exist_ok=True)

DATA_DIR = BACKEND_ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)
SEEN_KEYS_PATH = DATA_DIR / "seen_keys.json"

app = FastAPI(title="LedgerLens API")

# Comma-separated list, e.g. "https://ledgerlens.vercel.app,http://localhost:3000".
# Falls back to localhost so local dev keeps working with no env var set.
_allowed_origins = os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000")
ALLOWED_ORIGINS = [origin.strip() for origin in _allowed_origins.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

_client = None


def get_client() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client()  # reads GEMINI_API_KEY from env
    return _client


def load_seen_keys() -> set:
    if SEEN_KEYS_PATH.exists():
        return {tuple(k) for k in json.loads(SEEN_KEYS_PATH.read_text(encoding="utf-8"))}
    return set()


def save_seen_keys(seen: set):
    SEEN_KEYS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SEEN_KEYS_PATH.write_text(json.dumps([list(k) for k in seen]), encoding="utf-8")


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/process")
async def process(files: List[UploadFile] = File(...)):
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded")

    client = get_client()
    seen_keys = load_seen_keys()
    run_month = datetime.now().strftime("%Y-%m")

    results = []
    for i, upload in enumerate(files):
        stem = Path(upload.filename or "upload").stem
        suffix = Path(upload.filename or "").suffix or ".bin"
        dest = unique_destination(UPLOAD_STAGING_DIR, stem, suffix)
        with dest.open("wb") as f:
            shutil.copyfileobj(upload.file, f)

        record = process_file(client, dest, seen_keys, run_month)
        results.append(record)

        if i < len(files) - 1:
            time.sleep(DEFAULT_DELAY_SECONDS)

    save_seen_keys(seen_keys)
    return {"results": results}


@app.post("/api/export")
async def export(payload: dict):
    records = payload.get("results", [])
    if not records:
        raise HTTPException(status_code=400, detail="No results to export")

    wb = build_workbook(records)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    filename = f"invoices_{date.today().isoformat()}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/documents/{rel_path:path}")
def get_document(rel_path: str):
    path = (BACKEND_ROOT / rel_path).resolve()
    if not str(path).startswith(str(PROCESSED_DIR.resolve())) or not path.is_file():
        raise HTTPException(status_code=404, detail="Document not found")
    return FileResponse(path)
