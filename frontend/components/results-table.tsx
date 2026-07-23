"use client";

import { ExternalLink } from "lucide-react";

import { StatusBadge } from "@/components/status-badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { documentUrl } from "@/lib/api";
import type { ProcessRecord } from "@/lib/types";

function formatMoney(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return value.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

const ROW_TINT: Partial<Record<ProcessRecord["status"], string>> = {
  needs_review: "bg-amber-50 dark:bg-amber-500/5",
  error: "bg-red-50 dark:bg-red-500/5",
};

export function ResultsTable({ results }: { results: ProcessRecord[] }) {
  if (results.length === 0) return null;

  return (
    <div className="overflow-x-auto rounded-lg border">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Status</TableHead>
            <TableHead>File</TableHead>
            <TableHead>Invoice #</TableHead>
            <TableHead>Vendor</TableHead>
            <TableHead>Date</TableHead>
            <TableHead className="text-right">Total</TableHead>
            <TableHead>Reason</TableHead>
            <TableHead className="text-right">Document</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {results.map((r, i) => (
            <TableRow key={`${r.file}-${i}`} className={ROW_TINT[r.status]}>
              <TableCell>
                <StatusBadge status={r.status} />
              </TableCell>
              <TableCell className="max-w-[160px] truncate" title={r.file}>
                {r.file}
              </TableCell>
              <TableCell>{r.invoice_number ?? "—"}</TableCell>
              <TableCell className="max-w-[200px] truncate" title={r.vendor_name ?? undefined}>
                {r.vendor_name ?? "—"}
              </TableCell>
              <TableCell>{r.extracted_data?.invoice_date ?? "—"}</TableCell>
              <TableCell className="text-right tabular-nums">{formatMoney(r.total)}</TableCell>
              <TableCell className="max-w-[280px] text-sm text-muted-foreground">
                {r.status === "error"
                  ? r.reason
                  : r.review_reasons && r.review_reasons.length > 0
                    ? r.review_reasons.join("; ")
                    : "—"}
              </TableCell>
              <TableCell className="text-right">
                {r.processed_path ? (
                  <a
                    href={documentUrl(r.processed_path)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 text-primary hover:underline"
                  >
                    View
                    <ExternalLink className="size-3.5" />
                  </a>
                ) : (
                  <span className="text-muted-foreground">—</span>
                )}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
