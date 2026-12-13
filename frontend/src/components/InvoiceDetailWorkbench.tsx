import { useEffect, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  Check,
  History,
  Info,
  Plus,
  RefreshCw,
  Save,
  Trash2,
  X,
} from "lucide-react";
import { api } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";
import { interpolate, validationCodeLabels } from "../i18n/translations";
import type { InvoiceDetail, LineItem } from "../types/invoice";
import { StatusBadge } from "./StatusBadge";

interface InvoiceDetailWorkbenchProps {
  invoiceId: string;
  onBack: () => void;
  onUpdated: () => void;
}

export function InvoiceDetailWorkbench({
  invoiceId,
  onBack,
  onUpdated,
}: InvoiceDetailWorkbenchProps) {
  const { t, lang } = useLanguage();
  const locale = lang === "fa" ? "fa-IR" : "en-US";
  const [invoice, setInvoice] = useState<InvoiceDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<"fields" | "validation" | "audit" | "raw">("fields");
  const [previewPage, setPreviewPage] = useState(1);

  // Editable form state
  const [invoiceNumber, setInvoiceNumber] = useState("");
  const [invoiceDate, setInvoiceDate] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [vendorName, setVendorName] = useState("");
  const [vendorTaxId, setVendorTaxId] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [currency, setCurrency] = useState("USD");
  const [subtotal, setSubtotal] = useState("");
  const [tax, setTax] = useState("");
  const [discount, setDiscount] = useState("");
  const [totalAmount, setTotalAmount] = useState("");
  const [lineItems, setLineItems] = useState<LineItem[]>([]);
  const [editReason, setEditReason] = useState("");
  const [actor, setActor] = useState("finance_reviewer");

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getInvoice(invoiceId);
      setInvoice(data);
      setPreviewPage(1);
      setInvoiceNumber(data.invoice_number ?? "");
      setInvoiceDate(data.invoice_date ?? "");
      setDueDate(data.due_date ?? "");
      setVendorName(data.vendor_name ?? "");
      setVendorTaxId(data.vendor_tax_id ?? "");
      setCustomerName(data.customer_name ?? "");
      setCurrency(data.currency ?? "USD");
      setSubtotal(data.subtotal !== null ? String(Number(data.subtotal)) : "");
      setTax(data.tax !== null ? String(Number(data.tax)) : "");
      setDiscount(data.discount !== null ? String(Number(data.discount)) : "");
      setTotalAmount(data.total_amount !== null ? String(Number(data.total_amount)) : "");
      setLineItems(
        data.line_items.map((li) => ({
          line_number: li.line_number,
          description: li.description,
          quantity: Number(li.quantity),
          unit_price: Number(li.unit_price),
          tax_amount: Number(li.tax_amount),
          discount_amount: Number(li.discount_amount),
          line_total: Number(li.line_total),
        }))
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load invoice");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [invoiceId]);

  const isLocked = invoice?.status === "approved" || invoice?.status === "rejected";

  const handleSave = async () => {
    if (!invoice) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await api.updateInvoice(invoice.id, {
        actor: actor || "reviewer",
        reason: editReason || t.defaultReasonSave,
        invoice_number: invoiceNumber || null,
        invoice_date: invoiceDate || null,
        due_date: dueDate || null,
        vendor_name: vendorName || null,
        vendor_tax_id: vendorTaxId || null,
        customer_name: customerName || null,
        currency: currency || "USD",
        subtotal: subtotal !== "" ? subtotal : null,
        tax: tax !== "" ? tax : null,
        discount: discount !== "" ? discount : null,
        total_amount: totalAmount !== "" ? totalAmount : null,
        line_items: lineItems.map((li, idx) => ({
          ...li,
          line_number: idx + 1,
        })),
      });
      setInvoice(updated);
      setMessage(t.saveSuccessMsg);
      setEditReason("");
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update invoice");
    } finally {
      setSaving(false);
    }
  };

  const handleApprove = async () => {
    if (!invoice) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await api.approveInvoice(invoice.id, actor || "reviewer", editReason || undefined);
      setInvoice(updated);
      setMessage(t.approveSuccessMsg);
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval failed");
    } finally {
      setSaving(false);
    }
  };

  const handleReject = async () => {
    if (!invoice) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await api.rejectInvoice(
        invoice.id,
        actor || "reviewer",
        editReason || t.defaultReasonReject
      );
      setInvoice(updated);
      setMessage(t.rejectSuccessMsg);
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rejection failed");
    } finally {
      setSaving(false);
    }
  };

  const handleReprocess = async () => {
    if (!invoice) return;
    setSaving(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await api.reprocessInvoice(invoice.id);
      setInvoice(updated);
      await load();
      setMessage(t.reprocessSuccessMsg);
      onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reprocessing failed");
    } finally {
      setSaving(false);
    }
  };

  const renderConfidence = (field: string) => {
    const score = invoice?.field_confidences?.[field];
    if (score === undefined) return null;
    const pct = Math.round(score * 100);
    const color =
      pct >= 80
        ? "text-emerald-600 dark:text-emerald-400"
        : pct >= 60
          ? "text-amber-600 dark:text-amber-400"
          : "text-rose-600 dark:text-rose-400";
    return <span className={`text-[10px] font-medium tabular-nums ${color}`}>{pct}%</span>;
  };

  if (loading) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-12 text-center text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-900">
        {t.loadingWorkbench}
      </div>
    );
  }

  if (!invoice) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-700">
        {error || t.invoiceNotFound}
      </div>
    );
  }

  const unresolvedErrors = invoice.validation_issues.filter(
    (i) => !i.resolved && i.severity === "error"
  );

  return (
    <div className="space-y-4">
      {/* Top Action Header */}
      <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 sm:flex-row sm:items-center sm:justify-between dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center gap-3">
          <button
            onClick={onBack}
            className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <ArrowLeft className="h-4 w-4 rtl:rotate-180" />
          </button>
          <div>
            <div className="flex items-center gap-2.5">
              <h2 className="text-base font-semibold text-slate-900 dark:text-white">
                {invoice.invoice_number || invoice.filename}
              </h2>
              <StatusBadge status={invoice.status} />
            </div>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              {invoice.filename} · {interpolate(t.pagesCount, { count: invoice.page_count })} ·{" "}
              {invoice.extraction_method || "pending"} ·{" "}
              {interpolate(t.confidenceLabel, { pct: Math.round(invoice.overall_confidence * 100) })}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            disabled={saving || isLocked}
            onClick={handleReprocess}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            {t.rerunOcr}
          </button>
          <button
            disabled={saving || isLocked}
            onClick={handleSave}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50 dark:bg-slate-700 dark:hover:bg-slate-600"
          >
            <Save className="h-3.5 w-3.5" />
            {t.saveAndValidate}
          </button>
          <button
            disabled={saving || isLocked}
            onClick={handleReject}
            className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-100 disabled:opacity-50 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300"
          >
            <X className="h-3.5 w-3.5" />
            {t.reject}
          </button>
          <button
            disabled={saving || isLocked || unresolvedErrors.length > 0}
            onClick={handleApprove}
            title={unresolvedErrors.length > 0 ? t.approveBlockedTip : t.approve}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Check className="h-3.5 w-3.5" />
            {t.approve}
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300">
          {error}
        </div>
      )}
      {message && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-700 dark:border-emerald-900/60 dark:bg-emerald-950/40 dark:text-emerald-300">
          {message}
        </div>
      )}

      {/* Split Pane Workbench */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Original Document Viewer */}
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white lg:col-span-5 dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-2.5 text-xs font-medium text-slate-700 dark:border-slate-800 dark:text-slate-300">
            <span>{t.sourcePreview}</span>
            <div className="flex items-center gap-2">
              {invoice.page_count > 1 && (
                <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
                  <button
                    onClick={() => setPreviewPage((p) => Math.max(1, p - 1))}
                    disabled={previewPage <= 1}
                    className="rounded border border-slate-200 px-1.5 py-0.5 disabled:opacity-40 dark:border-slate-700"
                  >
                    {t.prevPage}
                  </button>
                  <span className="tabular-nums">
                    {previewPage}/{invoice.page_count}
                  </span>
                  <button
                    onClick={() => setPreviewPage((p) => Math.min(invoice.page_count, p + 1))}
                    disabled={previewPage >= invoice.page_count}
                    className="rounded border border-slate-200 px-1.5 py-0.5 disabled:opacity-40 dark:border-slate-700"
                  >
                    {t.nextPage}
                  </button>
                </div>
              )}
              <a
                href={api.getDocumentUrl(invoice.id)}
                target="_blank"
                rel="noreferrer"
                className="text-[11px] font-medium text-indigo-600 hover:underline dark:text-indigo-400"
              >
                {t.openRaw}
              </a>
            </div>
          </div>
          <div className="flex h-[680px] items-start justify-center overflow-auto bg-slate-100 p-3 dark:bg-slate-950">
            <img
              src={api.getPreviewUrl(invoice.id, previewPage)}
              alt={`${invoice.filename} page ${previewPage}`}
              className="max-w-full rounded border border-slate-200 bg-white shadow-xs dark:border-slate-800"
            />
          </div>
        </div>

        {/* Structured Data, Validation & Audit */}
        <div className="rounded-xl border border-slate-200 bg-white lg:col-span-7 dark:border-slate-800 dark:bg-slate-900">
          <div className="flex border-b border-slate-200 px-4 dark:border-slate-800">
            {[
              { id: "fields", label: t.tabExtractedData },
              {
                id: "validation",
                label: interpolate(t.tabValidation, { count: invoice.validation_issues.length }),
              },
              {
                id: "audit",
                label: interpolate(t.tabAudit, { count: invoice.audit_logs.length }),
              },
              { id: "raw", label: t.tabOcrText },
            ].map((tab) => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id as typeof activeTab)}
                className={`border-b-2 px-3 py-3 text-xs font-medium transition ${
                  activeTab === tab.id
                    ? "border-indigo-600 text-indigo-600 dark:text-indigo-400"
                    : "border-transparent text-slate-500 hover:text-slate-800 dark:text-slate-400"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="p-4">
            {activeTab === "fields" && (
              <div className="space-y-5">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-[11px] font-medium text-slate-500">
                        {t.invoiceNumber}
                      </label>
                      {renderConfidence("invoice_number")}
                    </div>
                    <input
                      disabled={isLocked}
                      value={invoiceNumber}
                      onChange={(e) => setInvoiceNumber(e.target.value)}
                      className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-[11px] font-medium text-slate-500">
                        {t.issueDate}
                      </label>
                      {renderConfidence("invoice_date")}
                    </div>
                    <input
                      type="date"
                      disabled={isLocked}
                      value={invoiceDate}
                      onChange={(e) => setInvoiceDate(e.target.value)}
                      className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-[11px] font-medium text-slate-500">
                        {t.dueDate}
                      </label>
                      {renderConfidence("due_date")}
                    </div>
                    <input
                      type="date"
                      disabled={isLocked}
                      value={dueDate}
                      onChange={(e) => setDueDate(e.target.value)}
                      className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-[11px] font-medium text-slate-500">
                        {t.vendorName}
                      </label>
                      {renderConfidence("vendor_name")}
                    </div>
                    <input
                      disabled={isLocked}
                      value={vendorName}
                      onChange={(e) => setVendorName(e.target.value)}
                      className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-slate-500">
                      {t.vendorTaxId}
                    </label>
                    <input
                      disabled={isLocked}
                      value={vendorTaxId}
                      onChange={(e) => setVendorTaxId(e.target.value)}
                      className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-[11px] font-medium text-slate-500">
                        {t.customerName}
                      </label>
                      {renderConfidence("customer_name")}
                    </div>
                    <input
                      disabled={isLocked}
                      value={customerName}
                      onChange={(e) => setCustomerName(e.target.value)}
                      className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                  <div>
                    <label className="mb-1 block text-[11px] font-medium text-slate-500">
                      {t.currency}
                    </label>
                    <input
                      disabled={isLocked}
                      value={currency}
                      onChange={(e) => setCurrency(e.target.value.toUpperCase())}
                      className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-[11px] font-medium text-slate-500">
                        {t.subtotal}
                      </label>
                      {renderConfidence("subtotal")}
                    </div>
                    <input
                      type="number"
                      step="0.01"
                      disabled={isLocked}
                      value={subtotal}
                      onChange={(e) => setSubtotal(e.target.value)}
                      className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs tabular-nums dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-[11px] font-medium text-slate-500">{t.tax}</label>
                      {renderConfidence("tax")}
                    </div>
                    <input
                      type="number"
                      step="0.01"
                      disabled={isLocked}
                      value={tax}
                      onChange={(e) => setTax(e.target.value)}
                      className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs tabular-nums dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-[11px] font-medium text-slate-500">
                        {t.discount}
                      </label>
                      {renderConfidence("discount")}
                    </div>
                    <input
                      type="number"
                      step="0.01"
                      disabled={isLocked}
                      value={discount}
                      onChange={(e) => setDiscount(e.target.value)}
                      className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs tabular-nums dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                  <div>
                    <div className="mb-1 flex items-center justify-between">
                      <label className="text-[11px] font-medium text-slate-500">
                        {t.totalAmount}
                      </label>
                      {renderConfidence("total_amount")}
                    </div>
                    <input
                      type="number"
                      step="0.01"
                      disabled={isLocked}
                      value={totalAmount}
                      onChange={(e) => setTotalAmount(e.target.value)}
                      className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold tabular-nums dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                </div>

                {/* Line Items */}
                <div>
                  <div className="mb-2 flex items-center justify-between">
                    <span className="text-xs font-medium text-slate-700 dark:text-slate-300">
                      {interpolate(t.lineItemsTitle, { count: lineItems.length })}
                    </span>
                    {!isLocked && (
                      <button
                        onClick={() =>
                          setLineItems((prev) => [
                            ...prev,
                            {
                              line_number: prev.length + 1,
                              description: "",
                              quantity: 1,
                              unit_price: 0,
                              tax_amount: 0,
                              discount_amount: 0,
                              line_total: 0,
                            },
                          ])
                        }
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2 py-1 text-[11px] font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                      >
                        <Plus className="h-3 w-3" /> {t.addLine}
                      </button>
                    )}
                  </div>
                  <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800">
                    <table className="w-full text-xs">
                      <thead className="bg-slate-50 text-[11px] text-slate-500 dark:bg-slate-950">
                        <tr>
                          <th className="px-2.5 py-2 text-start">{t.colDescription}</th>
                          <th className="w-20 px-2.5 py-2 text-end">{t.colQty}</th>
                          <th className="w-24 px-2.5 py-2 text-end">{t.colUnitPrice}</th>
                          <th className="w-24 px-2.5 py-2 text-end">{t.colLineTotal}</th>
                          {!isLocked && <th className="w-8 px-2" />}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                        {lineItems.length === 0 ? (
                          <tr>
                            <td colSpan={5} className="px-3 py-4 text-center text-slate-400">
                              {t.noLineItems}
                            </td>
                          </tr>
                        ) : (
                          lineItems.map((item, idx) => (
                            <tr key={idx}>
                              <td className="px-2 py-1.5">
                                <input
                                  disabled={isLocked}
                                  value={item.description}
                                  onChange={(e) => {
                                    const copy = [...lineItems];
                                    copy[idx] = { ...copy[idx], description: e.target.value };
                                    setLineItems(copy);
                                  }}
                                  className="w-full rounded border border-transparent bg-transparent px-1.5 py-1 focus:border-indigo-400 focus:outline-none"
                                />
                              </td>
                              <td className="px-2 py-1.5">
                                <input
                                  type="number"
                                  step="0.01"
                                  disabled={isLocked}
                                  value={item.quantity}
                                  onChange={(e) => {
                                    const copy = [...lineItems];
                                    copy[idx] = { ...copy[idx], quantity: e.target.value };
                                    setLineItems(copy);
                                  }}
                                  className="w-full rounded border border-transparent bg-transparent px-1.5 py-1 text-end tabular-nums focus:border-indigo-400 focus:outline-none"
                                />
                              </td>
                              <td className="px-2 py-1.5">
                                <input
                                  type="number"
                                  step="0.01"
                                  disabled={isLocked}
                                  value={item.unit_price}
                                  onChange={(e) => {
                                    const copy = [...lineItems];
                                    copy[idx] = { ...copy[idx], unit_price: e.target.value };
                                    setLineItems(copy);
                                  }}
                                  className="w-full rounded border border-transparent bg-transparent px-1.5 py-1 text-end tabular-nums focus:border-indigo-400 focus:outline-none"
                                />
                              </td>
                              <td className="px-2 py-1.5">
                                <input
                                  type="number"
                                  step="0.01"
                                  disabled={isLocked}
                                  value={item.line_total}
                                  onChange={(e) => {
                                    const copy = [...lineItems];
                                    copy[idx] = { ...copy[idx], line_total: e.target.value };
                                    setLineItems(copy);
                                  }}
                                  className="w-full rounded border border-transparent bg-transparent px-1.5 py-1 text-end font-medium tabular-nums focus:border-indigo-400 focus:outline-none"
                                />
                              </td>
                              {!isLocked && (
                                <td className="px-2 py-1.5 text-end">
                                  <button
                                    onClick={() =>
                                      setLineItems((prev) => prev.filter((_, i) => i !== idx))
                                    }
                                    className="text-slate-400 hover:text-rose-500"
                                  >
                                    <Trash2 className="h-3.5 w-3.5" />
                                  </button>
                                </td>
                              )}
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>

                {!isLocked && (
                  <div className="grid grid-cols-1 gap-3 border-t border-slate-100 pt-3 sm:grid-cols-2 dark:border-slate-800">
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-slate-500">
                        {t.reviewerIdentity}
                      </label>
                      <input
                        value={actor}
                        onChange={(e) => setActor(e.target.value)}
                        className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-slate-500">
                        {t.editDecisionNote}
                      </label>
                      <input
                        value={editReason}
                        onChange={(e) => setEditReason(e.target.value)}
                        placeholder={t.editNotePlaceholder}
                        className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                      />
                    </div>
                  </div>
                )}
              </div>
            )}

            {activeTab === "validation" && (
              <div className="space-y-2.5">
                {invoice.validation_issues.length === 0 ? (
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-700 dark:border-emerald-900/50 dark:bg-emerald-950/30 dark:text-emerald-300">
                    {t.allChecksPassed}
                  </div>
                ) : (
                  invoice.validation_issues.map((issue) => {
                    const localizedMessage =
                      validationCodeLabels[lang]?.[issue.code] ?? issue.message;
                    return (
                      <div
                        key={issue.id}
                        className={`rounded-lg border p-3 text-xs ${
                          issue.severity === "error"
                            ? "border-rose-200 bg-rose-50/70 dark:border-rose-900/50 dark:bg-rose-950/30"
                            : issue.severity === "warning"
                              ? "border-amber-200 bg-amber-50/70 dark:border-amber-900/50 dark:bg-amber-950/30"
                              : "border-slate-200 bg-slate-50 dark:border-slate-800 dark:bg-slate-950"
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-2 font-semibold">
                            {issue.severity === "error" ? (
                              <AlertCircle className="h-4 w-4 text-rose-600" />
                            ) : issue.severity === "warning" ? (
                              <AlertTriangle className="h-4 w-4 text-amber-600" />
                            ) : (
                              <Info className="h-4 w-4 text-slate-500" />
                            )}
                            <span>{issue.code}</span>
                            {issue.field && (
                              <span className="rounded bg-white/70 px-1.5 py-0.5 text-[10px] font-normal text-slate-600 dark:bg-slate-900 dark:text-slate-300">
                                {issue.field}
                              </span>
                            )}
                          </div>
                          {issue.resolved && (
                            <span className="text-[10px] font-medium text-emerald-600">
                              {t.resolved}
                            </span>
                          )}
                        </div>
                        <p className="mt-1 text-slate-700 dark:text-slate-300">
                          {localizedMessage}
                        </p>
                        {(issue.expected_value || issue.actual_value) && (
                          <div className="mt-1.5 flex gap-4 text-[11px] tabular-nums text-slate-500">
                            {issue.expected_value && (
                              <span>
                                {t.expected}: {issue.expected_value}
                              </span>
                            )}
                            {issue.actual_value && (
                              <span>
                                {t.actual}: {issue.actual_value}
                              </span>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            )}

            {activeTab === "audit" && (
              <div className="space-y-2.5">
                {invoice.audit_logs.map((entry) => (
                  <div
                    key={entry.id}
                    className="flex items-start gap-3 rounded-lg border border-slate-100 p-3 text-xs dark:border-slate-800"
                  >
                    <History className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-slate-800 dark:text-slate-200">
                          {entry.action}
                          {entry.field_name ? ` (${entry.field_name})` : ""}
                        </span>
                        <span className="text-[11px] text-slate-400">
                          {new Date(entry.created_at).toLocaleString(locale)}
                        </span>
                      </div>
                      <div className="mt-0.5 text-[11px] text-slate-500">
                        {t.byActor} <span className="font-medium">{entry.actor}</span>
                        {entry.old_value !== null && ` · ${t.fromValue} "${entry.old_value}"`}
                        {entry.new_value !== null && ` · ${t.toValue} "${entry.new_value}"`}
                      </div>
                      {entry.reason && (
                        <p className="mt-1 text-[11px] text-slate-600 dark:text-slate-400">
                          {entry.reason}
                        </p>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {activeTab === "raw" && (
              <pre
                dir="auto"
                className="max-h-[580px] overflow-auto rounded-lg bg-slate-950 p-4 text-[11px] leading-relaxed text-slate-200"
              >
                {invoice.raw_text || t.noOcrText}
              </pre>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
