import { AlertCircle, AlertTriangle, ChevronRight, Search } from "lucide-react";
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

const FILTERS: { value: InvoiceStatus | ""; label: string }[] = [
  { value: "", label: "All" },
  { value: "needs_review", label: "Needs Review" },
  { value: "validated", label: "Validated" },
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" },
  { value: "failed", label: "Failed" },
];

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
  return (
    <div className="rounded-xl border border-slate-200 bg-white shadow-xs dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-col gap-3 border-b border-slate-200 p-4 sm:flex-row sm:items-center sm:justify-between dark:border-slate-800">
        <div className="flex flex-wrap items-center gap-1.5">
          {FILTERS.map((f) => {
            const active = statusFilter === f.value;
            return (
              <button
                key={f.label}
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
          <Search className="pointer-events-none absolute top-2.5 left-3 h-3.5 w-3.5 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Search vendor, invoice #, file..."
            className="w-full rounded-lg border border-slate-200 bg-slate-50 py-1.5 pr-3 pl-8 text-xs text-slate-800 placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
          />
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-100 text-[11px] font-medium tracking-wider text-slate-500 uppercase dark:border-slate-800 dark:text-slate-400">
              <th className="px-4 py-3">Invoice</th>
              <th className="px-4 py-3">Vendor</th>
              <th className="px-4 py-3">Issue Date</th>
              <th className="px-4 py-3 text-right">Total</th>
              <th className="px-4 py-3">Confidence</th>
              <th className="px-4 py-3">Validation</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {invoices.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-slate-500 dark:text-slate-400">
                  No invoices match the current filter. Upload a PDF, PNG, or JPG invoice to begin.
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
                        {inv.invoice_number || "Unparsed #"}
                      </div>
                      <div className="max-w-44 truncate text-[11px] text-slate-500">
                        {inv.filename}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-slate-700 dark:text-slate-300">
                      {inv.vendor_name || "—"}
                    </td>
                    <td className="px-4 py-3 tabular-nums text-slate-600 dark:text-slate-400">
                      {inv.invoice_date || "—"}
                    </td>
                    <td className="px-4 py-3 text-right font-medium tabular-nums text-slate-900 dark:text-white">
                      {inv.total_amount !== null
                        ? `${inv.currency} ${Number(inv.total_amount).toLocaleString("en-US", {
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
                          {confPct}%
                        </span>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        {inv.validation_error_count > 0 && (
                          <span className="inline-flex items-center gap-1 text-rose-600 dark:text-rose-400">
                            <AlertCircle className="h-3.5 w-3.5" />
                            {inv.validation_error_count}
                          </span>
                        )}
                        {inv.validation_warning_count > 0 && (
                          <span className="inline-flex items-center gap-1 text-amber-600 dark:text-amber-400">
                            <AlertTriangle className="h-3.5 w-3.5" />
                            {inv.validation_warning_count}
                          </span>
                        )}
                        {inv.validation_error_count === 0 && inv.validation_warning_count === 0 && (
                          <span className="text-slate-400">Clean</span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={inv.status} />
                    </td>
                    <td className="px-4 py-3 text-right text-slate-400">
                      <ChevronRight className="inline h-4 w-4" />
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      <div className="border-t border-slate-100 px-4 py-2.5 text-[11px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
        Showing {invoices.length} of {total} invoices
      </div>
    </div>
  );
}
