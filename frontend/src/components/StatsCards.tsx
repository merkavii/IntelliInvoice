import { AlertTriangle, CheckCircle2, DollarSign, FileSpreadsheet } from "lucide-react";
import type { DashboardStats } from "../types/invoice";

interface StatsCardsProps {
  stats: DashboardStats | null;
}

export function StatsCards({ stats }: StatsCardsProps) {
  const total = stats?.total_invoices ?? 0;
  const needsReview = stats?.needs_review_count ?? 0;
  const approvedCount = stats?.approved_count ?? 0;
  const approvedTotal = Number(stats?.total_approved_amount ?? 0).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const avgConfidence = Math.round((stats?.average_confidence ?? 0) * 100);

  const cards = [
    {
      title: "Total Invoices",
      value: String(total),
      sub: `${stats?.processing_count ?? 0} active in pipeline`,
      icon: FileSpreadsheet,
      accent: "text-slate-700 dark:text-slate-200",
    },
    {
      title: "Needs Human Review",
      value: String(needsReview),
      sub: `${stats?.failed_count ?? 0} failed / ${stats?.validated_count ?? 0} ready`,
      icon: AlertTriangle,
      accent: needsReview > 0 ? "text-amber-600 dark:text-amber-400" : "text-slate-700 dark:text-slate-200",
    },
    {
      title: "Approved Volume",
      value: `$${approvedTotal}`,
      sub: `${approvedCount} approved invoices`,
      icon: DollarSign,
      accent: "text-emerald-600 dark:text-emerald-400",
    },
    {
      title: "Mean OCR Confidence",
      value: `${avgConfidence}%`,
      sub: "Weighted across extracted fields",
      icon: CheckCircle2,
      accent: "text-indigo-600 dark:text-indigo-400",
    },
  ];

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {cards.map((card) => {
        const Icon = card.icon;
        return (
          <div
            key={card.title}
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium tracking-wide text-slate-500 uppercase dark:text-slate-400">
                {card.title}
              </span>
              <Icon className={`h-4 w-4 ${card.accent}`} />
            </div>
            <div className="mt-2 text-2xl font-semibold tracking-tight tabular-nums text-slate-900 dark:text-white">
              {card.value}
            </div>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{card.sub}</p>
          </div>
        );
      })}
    </div>
  );
}
