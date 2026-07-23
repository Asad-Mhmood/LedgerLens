"use client";

import { useState } from "react";
import { Download, Loader2, RotateCcw } from "lucide-react";
import { toast } from "sonner";

import { ResultsTable } from "@/components/results-table";
import { SummaryStats } from "@/components/summary-stats";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { UploadDropzone } from "@/components/upload-dropzone";
import { exportExcel, processFile } from "@/lib/api";
import type { ProcessRecord } from "@/lib/types";

export function Dashboard() {
  const [files, setFiles] = useState<File[]>([]);
  const [results, setResults] = useState<ProcessRecord[]>([]);
  const [processing, setProcessing] = useState(false);
  const [progress, setProgress] = useState({ done: 0, total: 0 });
  const [exporting, setExporting] = useState(false);

  const handleProcess = async () => {
    if (files.length === 0) return;
    setProcessing(true);
    setResults([]);
    setProgress({ done: 0, total: files.length });

    const collected: ProcessRecord[] = [];
    for (const file of files) {
      try {
        const record = await processFile(file);
        collected.push(record);
      } catch (err) {
        toast.error(`Failed to process ${file.name}: ${(err as Error).message}`);
        collected.push({
          file: file.name,
          timestamp: new Date().toISOString(),
          status: "error",
          reason: (err as Error).message,
        });
      }
      setResults([...collected]);
      setProgress((p) => ({ ...p, done: p.done + 1 }));
    }

    setProcessing(false);
    setFiles([]);
    toast.success("Batch complete");
  };

  const handleExport = async () => {
    setExporting(true);
    try {
      await exportExcel(results);
    } catch (err) {
      toast.error(`Export failed: ${(err as Error).message}`);
    } finally {
      setExporting(false);
    }
  };

  const handleReset = () => {
    setFiles([]);
    setResults([]);
    setProgress({ done: 0, total: 0 });
  };

  const exportable = results.some((r) => r.status !== "error");

  const processLabel = processing
    ? `Processing ${progress.done}/${progress.total}`
    : files.length > 0
      ? `Process ${files.length} Invoice${files.length === 1 ? "" : "s"}`
      : "Process Invoices";

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 py-8 sm:px-6 lg:px-8">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">LedgerLens</h1>
        <p className="text-muted-foreground">
          Drop in invoice photos, scans, or PDFs — get structured data out, with anything
          uncertain flagged for review.
        </p>
      </header>

      <UploadDropzone files={files} onFilesChange={setFiles} disabled={processing} />

      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={handleProcess} disabled={files.length === 0 || processing}>
          {processing && <Loader2 className="animate-spin" />}
          {processLabel}
        </Button>
        {results.length > 0 && (
          <>
            <Button variant="outline" onClick={handleExport} disabled={!exportable || exporting}>
              {exporting ? <Loader2 className="animate-spin" /> : <Download />}
              Download Excel
            </Button>
            <Button variant="ghost" onClick={handleReset} disabled={processing}>
              <RotateCcw />
              Clear
            </Button>
          </>
        )}
      </div>

      {processing && <Progress value={(progress.done / Math.max(progress.total, 1)) * 100} />}

      {results.length > 0 && (
        <div className="flex flex-col gap-4">
          <SummaryStats results={results} />
          <ResultsTable results={results} />
        </div>
      )}
    </div>
  );
}
