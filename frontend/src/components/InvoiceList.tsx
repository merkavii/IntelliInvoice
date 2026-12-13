import { AlertCircle, AlertTriangle, ChevronRight, Search } from "lucide-react";
import { useLanguage } from "../i18n/LanguageContext";
import { interpolate } from "../i18n/translations";
import type { InvoiceStatus, InvoiceSummary } from "../types/invoice";
import { StatusBadge } from "./StatusBadge";

interface InvoiceListProps {
  invoices: InvoiceSummary[];
  total: number;
  selectedId: string | null;
  statusFilter: InvoiceStatus | "";
  search: string;
  onStatusFilterChange: (val: InvoiceStatus | "") => void;
  onSearchChange: (val: string) => void;
  onSelect: (id: string) => void;
}

export function InvoiceList({
  invoices,
  total,
  selectedId,
  statusFilter,
  search,
  onStatusFilterChange,
  onSearchChange,
  onSelect,
}: InvoiceListProps) {
  const { t, lang } = useLanguage();
  const locale = lang === "fa" ? "fa-IR" : "en-US";

  const filters: { value: InvoiceStatus | ""; label: string }[] = [
    { value: "", label: t.filterAll },
    { value: "needs_review", label: t.filterNeedsReview },
    { value: "validated", label: t.filterValidated },
    { value: "approved", label: t.filterApproved },
    { value: "rejected", label: t.filterRejected },
    { value: "failed", label: t.filterFailed },
  ];

  const formatDateCell = (isoDate: string | null) => {
    if (!isoDate) return "—";
    if (lang === "fa") {
      try {
        return new Date(`${isoDate}T00:00:00`).toLocaleDateString("fa-IR");
      } catch {
        return isoDate;
      }
    }
    return isoDate;
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-white shadow-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-col gap-3 border-b border-slate-200 p-4 sm:flex-row sm:items-center sm:justify-between dark:border-slate-800">
        <div className="flex flex-wrap items-center gap-1.5">
          {filters.map((f) => {
            const active = statusFilter === f.value;
            return (
              <button
                key={f.value || "all"}
                onClick={() => onStatusFilterChange(f.value)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  active
                    ? "bg-slate-900 text-white dark:bg-indigo-600"
                    : "text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
                }`}
              >
                {f.label}
              </button>
            );
          })}
        </div>

        <div className="relative w-full sm:w-64">
          <Search className="pointer-events-none absolute top-2.5 start-3 h-3.5 w-3.5 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder={t.searchPlaceholder}
            className="w-full rounded-lg border border-slate-200 bg-slate-50 py-1.5 ps-8 pe-3 text-xs text-slate-800 placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
          />
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-start text-xs">
          <thead>
            <tr className="border-b border-slate-100 text-[11px] font-medium tracking-wider text-slate-500 uppercase dark:border-slate-800 dark:text-slate-400">
              <th className="px-4 py-3 text-start">{t.colInvoice}</th>
              <th className="px-4 py-3 text-start">{t.colVendor}</th>
              <th className="px-4 py-3 text-start">{t.colIssueDate}</th>
              <th className="px-4 py-3 text-end">{t.colTotal}</th>
              <th className="px-4 py-3 text-start">{t.colConfidence}</th>
              <th className="px-4 py-3 text-start">{t.colValidation}</th>
              <th className="px-4 py-3 text-start">{t.colStatus}</th>
              <th className="px-4 py-3" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {invoices.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-slate-500 dark:text-slate-400">
                  {t.emptyList}
                </td>
              </tr>
            ) : (
              invoices.map((inv) => {
                const confPct = Math.round(inv.overall_confidence * 100);
                const isSelected = inv.id === selectedId;
                return (
                  <tr
                    key={inv.id}
                    onClick={() => onSelect(inv.id)}
                    className={`cursor-pointer transition hover:bg-slate-50 dark:hover:bg-slate-800/50 ${
                      isSelected ? "bg-indigo-50/50 dark:bg-indigo-950/20" : ""
                    }`}
                  >
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900 dark:text-white">
                        {inv.invoice_number || t.unparsedNumber}
                      </div>
                      <div className="max-w-44 truncate text-[11px] text-slate-500">
                        {inv.filename}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                      {inv.vendor_name || "—"}
                    </td>
                    <td className="px-4 py-3 tabular-nums text-slate-600 dark:text-slate-400">
                      {formatDateCell(inv.invoice_date)}
                    </td>
                    <td className="px-4 py-3 text-end font-medium tabular-nums text-slate-900 dark:text-white">
                      {inv.total_amount !== null
                        ? `${inv.currency} ${Number(inv.total_amount).toLocaleString(locale, {
                            minimumFractionDigits: 2,
                            maximumFractionDigits: 2,
                          })}`
                        : "—"}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                          <div
                            className={`h-full rounded-full ${
                              confPct >= 80
                                ? "bg-emerald-500"
                                : confPct >= 60
                                  ? "bg-amber-500"
                                  : "bg-rose-500"
                            }`}
                            style={{ width: `${confPct}%` }}
                          />
                        </div>
                        <span className="tabular-nums text-slate-600 dark:text-slate-400">
                          {confPct.toLocaleString(locale)}%
                        </span>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        {inv.validation_error_count > 0 && (
                          <span className="inline-flex items-center gap-1 text-rose-600 dark:text-rose-400">
                            <AlertCircle className="h-3.5 w-3.5" />
                            {inv.validation_error_count.toLocaleString(locale)}
                          </span>
                        )}
                        {inv.validation_warning_count > 0 && (
                          <span className="inline-flex items-center gap-1 text-amber-600 dark:text-amber-400">
                            <AlertTriangle className="h-3.5 w-3.5" />
                            {inv.validation_warning_count.toLocaleString(locale)}
                          </span>
                        )}
                        {inv.validation_error_count === 0 && inv.validation_warning_count === 0 && (
                          <span className="text-slate-400">{t.validationClean}</span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={inv.status} />
                    </td>
                    <td className="px-4 py-3 text-end text-slate-400">
                      <ChevronRight className="inline h-4 w-4 rtl:rotate-180" />
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      <div className="border-t border-slate-100 px-4 py-2.5 text-[11px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
        {interpolate(t.showingCount, {
          shown: invoices.length.toLocaleString(locale),
          total: total.toLocaleString(locale),
        })}
      </div>
    </div>
  );
}
