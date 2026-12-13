import type {
  BatchUploadResponse,
  DashboardStats,
  InvoiceDetail,
  InvoiceListResponse,
  InvoiceStatus,
  LineItem,
} from "../types/invoice";

const API_BASE = "/api/v1";

class ApiError extends Error {
  status: number;
  details?: Record<string, unknown>;

  constructor(message: string, status: number, details?: Record<string, unknown>) {
    super(message);
    this.status = status;
    this.details = details;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, init);
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    let details: Record<string, unknown> | undefined;
    try {
      const body = await res.json();
      msg = body.message || body.detail || msg;
      details = body.details;
    } catch {
      // ignore non-json error response
    }
    throw new ApiError(msg, res.status, details);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getStats(): Promise<DashboardStats> {
    return request<DashboardStats>("/stats");
  },

  listInvoices(params: {
    status?: InvoiceStatus | "";
    search?: string;
    limit?: number;
    offset?: number;
  }): Promise<InvoiceListResponse> {
    const qs = new URLSearchParams();
    if (params.status) qs.set("status", params.status);
    if (params.search?.trim()) qs.set("search", params.search.trim());
    qs.set("limit", String(params.limit ?? 25));
    qs.set("offset", String(params.offset ?? 0));
    return request<InvoiceListResponse>(`/invoices?${qs.toString()}`);
  },

  getInvoice(id: string): Promise<InvoiceDetail> {
    return request<InvoiceDetail>(`/invoices/${id}`);
  },

  getDocumentUrl(id: string): string {
    return `${API_BASE}/invoices/${id}/document`;
  },

  getPreviewUrl(id: string, page = 1): string {
    return `${API_BASE}/invoices/${id}/preview?page=${page}`;
  },

  uploadSingle(file: File, sync = true): Promise<InvoiceDetail> {
    const form = new FormData();
    form.append("file", file);
    return request<InvoiceDetail>(`/invoices/upload?sync=${sync}`, {
      method: "POST",
      body: form,
    });
  },

  uploadBatch(files: File[], sync = false): Promise<BatchUploadResponse> {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    return request<BatchUploadResponse>(`/invoices/batch?sync=${sync}`, {
      method: "POST",
      body: form,
    });
  },

  updateInvoice(
    id: string,
    payload: {
      actor: string;
      reason?: string;
      invoice_number?: string | null;
      invoice_date?: string | null;
      due_date?: string | null;
      vendor_name?: string | null;
      vendor_tax_id?: string | null;
      customer_name?: string | null;
      currency?: string;
      subtotal?: string | null;
      tax?: string | null;
      discount?: string | null;
      total_amount?: string | null;
      line_items?: LineItem[];
    }
  ): Promise<InvoiceDetail> {
    return request<InvoiceDetail>(`/invoices/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  approveInvoice(id: string, actor: string, notes?: string): Promise<InvoiceDetail> {
    return request<InvoiceDetail>(`/invoices/${id}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ actor, notes }),
    });
  },

  rejectInvoice(id: string, actor: string, notes?: string): Promise<InvoiceDetail> {
    return request<InvoiceDetail>(`/invoices/${id}/reject`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ actor, notes }),
    });
  },

  reprocessInvoice(id: string): Promise<InvoiceDetail> {
    return request<InvoiceDetail>(`/invoices/${id}/reprocess`, {
      method: "POST",
    });
  },
};
