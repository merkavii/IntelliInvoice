export type InvoiceStatus =
  | "pending"
  | "processing"
  | "needs_review"
  | "validated"
  | "approved"
  | "rejected"
  | "failed";

export type ValidationSeverity = "error" | "warning" | "info";

export interface LineItem {
  id?: string;
  line_number: number;
  description: string;
  quantity: string | number;
  unit_price: string | number;
  tax_amount: string | number;
  discount_amount: string | number;
  line_total: string | number;
  confidence?: number;
}

export interface ValidationIssue {
  id: string;
  code: string;
  severity: ValidationSeverity;
  field: string | null;
  message: string;
  expected_value: string | null;
  actual_value: string | null;
  resolved: boolean;
  created_at: string;
}

export interface AuditLog {
  id: string;
  invoice_id: string;
  action: string;
  actor: string;
  field_name: string | null;
  old_value: string | null;
  new_value: string | null;
  reason: string | null;
  created_at: string;
}

export interface InvoiceSummary {
  id: string;
  batch_id: string | null;
  filename: string;
  document_type: string | null;
  status: InvoiceStatus;
  invoice_number: string | null;
  invoice_date: string | null;
  due_date: string | null;
  vendor_name: string | null;
  customer_name: string | null;
  currency: string;
  total_amount: string | null;
  overall_confidence: number;
  validation_error_count: number;
  validation_warning_count: number;
  created_at: string;
  updated_at: string;
}

export interface InvoiceDetail {
  id: string;
  batch_id: string | null;
  filename: string;
  content_type: string;
  file_size_bytes: number;
  file_hash: string;
  document_type: string | null;
  page_count: number;
  status: InvoiceStatus;
  processing_stage: string;
  error_message: string | null;

  invoice_number: string | null;
  invoice_date: string | null;
  due_date: string | null;

  vendor_name: string | null;
  vendor_tax_id: string | null;
  vendor_address: string | null;
  vendor_email: string | null;
  vendor_phone: string | null;

  customer_name: string | null;
  customer_tax_id: string | null;
  customer_address: string | null;
  customer_email: string | null;
  customer_phone: string | null;

  currency: string;
  subtotal: string | null;
  tax: string | null;
  discount: string | null;
  total_amount: string | null;

  overall_confidence: number;
  field_confidences: Record<string, number>;
  extraction_method: string | null;
  raw_text: string | null;
  review_notes: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;

  line_items: LineItem[];
  validation_issues: ValidationIssue[];
  audit_logs: AuditLog[];

  created_at: string;
  updated_at: string;
}

export interface InvoiceListResponse {
  items: InvoiceSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface BatchUploadItemResult {
  filename: string;
  accepted: boolean;
  invoice_id: string | null;
  status: InvoiceStatus | null;
  error: string | null;
}

export interface BatchUploadResponse {
  batch_id: string;
  status: string;
  total_files: number;
  accepted_count: number;
  rejected_count: number;
  results: BatchUploadItemResult[];
}

export interface DashboardStats {
  total_invoices: number;
  pending_count: number;
  processing_count: number;
  needs_review_count: number;
  validated_count: number;
  approved_count: number;
  rejected_count: number;
  failed_count: number;
  total_approved_amount: string;
  average_confidence: number;
  status_breakdown: Record<string, number>;
}
