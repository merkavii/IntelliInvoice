import type { InvoiceStatus } from "../types/invoice";

const STATUS_STYLES: Record<
  InvoiceStatus,
  { label: string; classes: string; dot: string }
> = {
  pending: {
    label: "Queued",
    classes: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
    dot: "bg-slate-400",
  },
  processing: {
    label: "Processing",
    classes: "bg-sky-50 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300",
    dot: "bg-sky-500 animate-pulse",
  },
  needs_review: {
    label: "Needs Review",
    classes: "bg-amber-50 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300",
    dot: "bg-amber-500",
  },
  validated: {
    label: "Validated",
    classes: "bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300",
    dot: "bg-indigo-500",
  },
  approved: {
    label: "Approved",
    classes: "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300",
    dot: "bg-emerald-500",
  },
  rejected: {
    label: "Rejected",
    classes: "bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300",
    dot: "bg-rose-500",
  },
  failed: {
    label: "Failed",
    classes: "bg-red-50 text-red-700 dark:bg-red-950/60 dark:text-red-300",
    dot: "bg-red-600",
  },
};

export function StatusBadge({ status }: { status: InvoiceStatus }) {
  const cfg = STATUS_STYLES[status] ?? STATUS_STYLES.pending;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ${cfg.classes}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${cfg.dot}`} />
      {cfg.label}
    </span>
  );
}
