import { AlertTriangle, CheckCircle2, DollarSign, FileSpreadsheet } from "lucide-react";
import { useLanguage } from "../i18n/LanguageContext";
import { interpolate } from "../i18n/translations";
import type { DashboardStats } from "../types/invoice";

interface StatsCardsProps {
  stats: DashboardStats | null;
}

export function StatsCards({ stats }: StatsCardsProps) {
  const { t, lang } = useLanguage();
  const locale = lang === "fa" ? "fa-IR" : "en-US";
  const total = stats?.total_invoices ?? 0;
  const needsReview = stats?.needs_review_count ?? 0;
  const approvedCount = stats?.approved_count ?? 0;
  const approvedTotal = Number(stats?.total_approved_amount ?? 0).toLocaleString(locale, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const avgConfidence = Math.round((stats?.average_confidence ?? 0) * 100);

  const cards = [
    {
      title: t.totalInvoices,
      value: total.toLocaleString(locale),
      sub: interpolate(t.activeInPipeline, {
        count: (stats?.processing_count ?? 0).toLocaleString(locale),
      }),
      icon: FileSpreadsheet,
      accent: "text-slate-700 dark:text-slate-200",
    },
    {
      title: t.needsHumanReview,
      value: needsReview.toLocaleString(locale),
      sub: interpolate(t.failedAndReady, {
        failed: (stats?.failed_count ?? 0).toLocaleString(locale),
        ready: (stats?.validated_count ?? 0).toLocaleString(locale),
      }),
      icon: AlertTriangle,
      accent: needsReview > 0 ? "text-amber-600 dark:text-amber-400" : "text-slate-700 dark:text-slate-200",
    },
    {
      title: t.approvedVolume,
      value: `$${approvedTotal}`,
      sub: interpolate(t.approvedInvoicesCount, {
        count: approvedCount.toLocaleString(locale),
      }),
      icon: DollarSign,
      accent: "text-emerald-600 dark:text-emerald-400",
    },
    {
      title: t.meanOcrConfidence,
      value: `${avgConfidence.toLocaleString(locale)}%`,
      sub: t.weightedConfidenceSub,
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
