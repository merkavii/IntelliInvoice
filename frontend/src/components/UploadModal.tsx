import { useState, type ChangeEvent, type DragEvent } from "react";
import { CheckCircle2, FileUp, Loader2, X, XCircle } from "lucide-react";
import { api } from "../api/client";
import { useLanguage } from "../i18n/LanguageContext";
import { interpolate } from "../i18n/translations";
import type { BatchUploadResponse } from "../types/invoice";

interface UploadModalProps {
  open: boolean;
  onClose: () => void;
  onUploaded: (singleInvoiceId?: string) => void;
}

export function UploadModal({ open, onClose, onUploaded }: UploadModalProps) {
  const { t } = useLanguage();
  const [files, setFiles] = useState<File[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [batchResult, setBatchResult] = useState<BatchUploadResponse | null>(null);
  const [dragOver, setDragOver] = useState(false);

  if (!open) return null;

  const addFiles = (incoming: FileList | null) => {
    if (!incoming) return;
    setError(null);
    setBatchResult(null);
    setFiles((prev) => [...prev, ...Array.from(incoming)]);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragOver(false);
    addFiles(e.dataTransfer.files);
  };

  const handleUpload = async () => {
    if (files.length === 0) return;
    setUploading(true);
    setError(null);
    try {
      if (files.length === 1) {
        const created = await api.uploadSingle(files[0], true);
        setFiles([]);
        onUploaded(created.id);
        onClose();
      } else {
        const res = await api.uploadBatch(files, true);
        setBatchResult(res);
        setFiles([]);
        onUploaded();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-xs">
      <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between border-b border-slate-100 pb-4 dark:border-slate-800">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-white">
              {t.uploadTitle}
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {t.uploadSubtitle}
            </p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={handleDrop}
          className={`mt-4 flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-8 text-center transition ${
            dragOver
              ? "border-indigo-500 bg-indigo-50/50 dark:bg-indigo-950/20"
              : "border-slate-300 bg-slate-50/50 dark:border-slate-700 dark:bg-slate-950/40"
          }`}
        >
          <FileUp className="h-8 w-8 text-slate-400" />
          <p className="mt-2 text-sm font-medium text-slate-700 dark:text-slate-200">
            {t.dropzoneTitle}
          </p>
          <p className="mt-1 text-xs text-slate-500">{t.dropzoneHint}</p>
          <label className="mt-4 cursor-pointer rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800 dark:bg-indigo-600 dark:hover:bg-indigo-500">
            {t.browseFiles}
            <input
              type="file"
              multiple
              accept=".pdf,.png,.jpg,.jpeg"
              className="hidden"
              onChange={(e: ChangeEvent<HTMLInputElement>) => addFiles(e.target.files)}
            />
          </label>
        </div>

        {files.length > 0 && (
          <div className="mt-4 max-h-40 space-y-2 overflow-y-auto">
            {files.map((f, idx) => (
              <div
                key={`${f.name}-${idx}`}
                className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-xs dark:border-slate-800"
              >
                <span className="truncate font-medium text-slate-700 dark:text-slate-200">
                  {f.name}
                </span>
                <div className="flex items-center gap-3">
                  <span className="tabular-nums text-slate-400">
                    {(f.size / 1024).toFixed(1)} KB
                  </span>
                  <button
                    onClick={() => setFiles((prev) => prev.filter((_, i) => i !== idx))}
                    className="text-slate-400 hover:text-rose-600"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {error && (
          <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300">
            {error}
          </div>
        )}

        {batchResult && (
          <div className="mt-4 space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-800 dark:bg-slate-950">
            <div className="font-medium text-slate-800 dark:text-slate-200">
              {interpolate(t.batchSummary, {
                accepted: batchResult.accepted_count,
                rejected: batchResult.rejected_count,
              })}
            </div>
            <div className="max-h-32 space-y-1 overflow-y-auto">
              {batchResult.results.map((r, i) => (
                <div key={i} className="flex items-center gap-2">
                  {r.accepted ? (
                    <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-500" />
                  ) : (
                    <XCircle className="h-3.5 w-3.5 shrink-0 text-rose-500" />
                  )}
                  <span className="truncate">{r.filename}</span>
                  {r.error && <span className="truncate text-rose-500">— {r.error}</span>}
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="mt-6 flex justify-end gap-2">
          <button
            onClick={onClose}
            className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            {t.close}
          </button>
          <button
            disabled={files.length === 0 || uploading}
            onClick={handleUpload}
            className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {uploading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            {files.length > 1
              ? interpolate(t.processBatch, { count: files.length })
              : t.processInvoice}
          </button>
        </div>
      </div>
    </div>
  );
}
