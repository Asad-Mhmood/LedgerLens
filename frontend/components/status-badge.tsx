import { AlertTriangle, CheckCircle2, XCircle } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { ProcessStatus } from "@/lib/types";

export function StatusBadge({ status }: { status: ProcessStatus }) {
  if (status === "approved") {
    return (
      <Badge className="border-transparent bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-400">
        <CheckCircle2 />
        Approved
      </Badge>
    );
  }

  if (status === "needs_review") {
    return (
      <Badge className="border-transparent bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-400">
        <AlertTriangle />
        Needs Review
      </Badge>
    );
  }

  return (
    <Badge variant="destructive">
      <XCircle />
      Error
    </Badge>
  );
}
