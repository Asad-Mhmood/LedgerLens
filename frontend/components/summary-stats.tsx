import { Card, CardContent } from "@/components/ui/card";
import type { ProcessRecord } from "@/lib/types";

export function SummaryStats({ results }: { results: ProcessRecord[] }) {
  const approved = results.filter((r) => r.status === "approved").length;
  const needsReview = results.filter((r) => r.status === "needs_review").length;
  const errors = results.filter((r) => r.status === "error").length;
  const totalTokens = results.reduce(
    (sum, r) => sum + (r.input_tokens ?? 0) + (r.output_tokens ?? 0),
    0
  );

  const stats = [
    { label: "Approved", value: approved, className: "text-emerald-600 dark:text-emerald-400" },
    { label: "Needs Review", value: needsReview, className: "text-amber-600 dark:text-amber-400" },
    { label: "Errors", value: errors, className: "text-red-600 dark:text-red-400" },
    { label: "Tokens Used", value: totalTokens.toLocaleString(), className: "text-foreground" },
  ];

  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {stats.map((s) => (
        <Card key={s.label}>
          <CardContent className="px-4 py-3">
            <p className="text-xs font-medium text-muted-foreground">{s.label}</p>
            <p className={`text-2xl font-semibold ${s.className}`}>{s.value}</p>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
