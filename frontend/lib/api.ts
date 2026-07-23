import type { ProcessRecord } from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

async function readErrorMessage(res: Response): Promise<string> {
  try {
    const body = await res.json();
    return body.detail ?? JSON.stringify(body);
  } catch {
    return res.statusText;
  }
}

/** Processes a single file through the extraction + validation pipeline. */
export async function processFile(file: File): Promise<ProcessRecord> {
  const formData = new FormData();
  formData.append("files", file);

  const res = await fetch(`${API_BASE}/api/process`, {
    method: "POST",
    body: formData,
  });

  if (!res.ok) {
    throw new Error(await readErrorMessage(res));
  }

  const data: { results: ProcessRecord[] } = await res.json();
  return data.results[0];
}

/** Builds the Excel workbook from the given results and triggers a browser download. */
export async function exportExcel(results: ProcessRecord[]): Promise<void> {
  const res = await fetch(`${API_BASE}/api/export`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ results }),
  });

  if (!res.ok) {
    throw new Error(await readErrorMessage(res));
  }

  const blob = await res.blob();
  const disposition = res.headers.get("Content-Disposition") ?? "";
  const match = disposition.match(/filename="?([^"]+)"?/);
  const filename = match?.[1] ?? "invoices.xlsx";

  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function documentUrl(processedPath: string): string {
  return `${API_BASE}/api/documents/${processedPath}`;
}
