import { useCallback, useEffect, useState } from "react";
import { FileCheck2, Languages, Moon, RefreshCw, Sun, Upload } from "lucide-react";
import { api } from "./api/client";
import { InvoiceDetailWorkbench } from "./components/InvoiceDetailWorkbench";
import { InvoiceList } from "./components/InvoiceList";
import { StatsCards } from "./components/StatsCards";
import { UploadModal } from "./components/UploadModal";
import { useLanguage } from "./i18n/LanguageContext";
import type { DashboardStats, InvoiceStatus, InvoiceSummary } from "./types/invoice";

export function App() {
  const { t, toggleLang } = useLanguage();
  const [darkMode, setDarkMode] = useState(() => {
    return localStorage.getItem("intelliinvoice_theme") === "dark";
  });
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [invoices, setInvoices] = useState<InvoiceSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [statusFilter, setStatusFilter] = useState<InvoiceStatus | "">("");
  const [search, setSearch] = useState("");
  const [selectedInvoiceId, setSelectedInvoiceId] = useState<string | null>(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    const root = document.documentElement;
    if (darkMode) {
      root.classList.add("dark");
      localStorage.setItem("intelliinvoice_theme", "dark");
    } else {
      root.classList.remove("dark");
      localStorage.setItem("intelliinvoice_theme", "light");
    }
  }, [darkMode]);

  const fetchData = useCallback(async () => {
    setRefreshing(true);
    try {
      const [statsData, listData] = await Promise.all([
        api.getStats(),
        api.listInvoices({ status: statusFilter, search, limit: 50 }),
      ]);
      setStats(statsData);
      setInvoices(listData.items);
      setTotal(listData.total);
    } catch {
      // keep UI responsive even if backend is temporarily unreachable
    } finally {
      setRefreshing(false);
    }
  }, [statusFilter, search]);

  useEffect(() => {
    void fetchData();
  }, [fetchData]);

  // Auto-refresh while any invoice is pending/processing
  useEffect(() => {
    const hasActive = invoices.some(
      (inv) => inv.status === "pending" || inv.status === "processing"
    );
    if (!hasActive) return;
    const timer = window.setInterval(() => {
      void fetchData();
    }, 2500);
    return () => window.clearInterval(timer);
  }, [invoices, fetchData]);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      {/* Top Navigation */}
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/90 backdrop-blur-sm dark:border-slate-800 dark:bg-slate-900/90">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white dark:bg-indigo-600">
              <FileCheck2 className="h-4 w-4" />
            </div>
            <div>
              <h1 className="text-sm font-semibold tracking-tight text-slate-900 dark:text-white">
                {t.appName}
              </h1>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                {t.appSubtitle}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={toggleLang}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              <Languages className="h-3.5 w-3.5" />
              {t.switchLanguageLabel}
            </button>
            <button
              onClick={() => void fetchData()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
              {t.refresh}
            </button>
            <button
              onClick={() => setDarkMode((d) => !d)}
              aria-label={t.toggleDarkMode}
              className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <button
              onClick={() => setUploadOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
            >
              <Upload className="h-3.5 w-3.5" />
              {t.uploadInvoice}
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6">
        {selectedInvoiceId ? (
          <InvoiceDetailWorkbench
            invoiceId={selectedInvoiceId}
            onBack={() => setSelectedInvoiceId(null)}
            onUpdated={() => void fetchData()}
          />
        ) : (
          <>
            <StatsCards stats={stats} />
            <InvoiceList
              invoices={invoices}
              total={total}
              selectedId={selectedInvoiceId}
              statusFilter={statusFilter}
              search={search}
              onStatusFilterChange={setStatusFilter}
              onSearchChange={setSearch}
              onSelect={(id) => setSelectedInvoiceId(id)}
            />
          </>
        )}
      </main>

      <UploadModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        onUploaded={(singleId) => {
          void fetchData();
          if (singleId) {
            setSelectedInvoiceId(singleId);
          }
        }}
      />
    </div>
  );
}

export default App;
