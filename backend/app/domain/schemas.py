"""Canonical Pydantic v2 schemas for extraction, validation, and API contracts."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import (
    BatchStatus,
    DocumentType,
    InvoiceStatus,
    ValidationSeverity,
)


class PartyInfo(BaseModel):
    """Structured vendor or customer contact/entity details."""

    name: str | None = None
    tax_id: str | None = None
    address: str | None = None
    email: str | None = None
    phone: str | None = None


class LineItemSchema(BaseModel):
    """Structured invoice line item with deterministic monetary precision."""

    line_number: int = Field(ge=1)
    description: str
    quantity: Decimal = Field(default=Decimal("1"), ge=Decimal("0"))
    unit_price: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    tax_amount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    discount_amount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    line_total: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class ExtractedInvoiceData(BaseModel):
    """Canonical structured extraction output adhering to a strict financial schema."""

    invoice_number: str | None = None
    invoice_date: date | None = None
    due_date: date | None = None
    vendor: PartyInfo = Field(default_factory=PartyInfo)
    customer: PartyInfo = Field(default_factory=PartyInfo)
    currency: str = Field(default="USD", min_length=3, max_length=10)
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    discount: Decimal | None = None
    total_amount: Decimal | None = None
    line_items: list[LineItemSchema] = Field(default_factory=list)
    field_confidences: dict[str, float] = Field(default_factory=dict)
    overall_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    page_count: int = Field(default=1, ge=1)
    extraction_method: str = "hybrid_layout"
    raw_text: str | None = None


class ValidationIssueSchema(BaseModel):
    """Single deterministic validation finding."""

    code: str
    severity: ValidationSeverity
    field: str | None = None
    message: str
    expected_value: str | None = None
    actual_value: str | None = None


class ValidationReportSchema(BaseModel):
    """Aggregated deterministic validation results for an invoice."""

    is_valid: bool
    requires_human_review: bool
    error_count: int = 0
    warning_count: int = 0
    issues: list[ValidationIssueSchema] = Field(default_factory=list)


class AuditLogResponse(BaseModel):
    """Immutable audit trail record for human corrections and status transitions."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    invoice_id: UUID
    action: str
    actor: str
    field_name: str | None = None
    old_value: str | None = None
    new_value: str | None = None
    reason: str | None = None
    created_at: datetime


class InvoiceLineItemResponse(BaseModel):
    """Persisted line item representation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    line_number: int
    description: str
    quantity: Decimal
    unit_price: Decimal
    tax_amount: Decimal
    discount_amount: Decimal
    line_total: Decimal
    confidence: float


class ValidationIssueResponse(BaseModel):
    """Persisted validation issue representation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    severity: ValidationSeverity
    field: str | None = None
    message: str
    expected_value: str | None = None
    actual_value: str | None = None
    resolved: bool
    created_at: datetime


class InvoiceSummaryResponse(BaseModel):
    """Lightweight invoice summary for paginated list views."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    batch_id: UUID | None = None
    filename: str
    document_type: DocumentType | None = None
    status: InvoiceStatus
    invoice_number: str | None = None
    invoice_date: date | None = None
    due_date: date | None = None
    vendor_name: str | None = None
    customer_name: str | None = None
    currency: str
    total_amount: Decimal | None = None
    overall_confidence: float
    validation_error_count: int = 0
    validation_warning_count: int = 0
    created_at: datetime
    updated_at: datetime


class InvoiceDetailResponse(BaseModel):
    """Full invoice representation including extracted fields, line items, validation, and audit."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    batch_id: UUID | None = None
    filename: str
    content_type: str
    file_size_bytes: int
    file_hash: str
    document_type: DocumentType | None = None
    page_count: int
    status: InvoiceStatus
    processing_stage: str
    error_message: str | None = None

    invoice_number: str | None = None
    invoice_date: date | None = None
    due_date: date | None = None

    vendor_name: str | None = None
    vendor_tax_id: str | None = None
    vendor_address: str | None = None
    vendor_email: str | None = None
    vendor_phone: str | None = None

    customer_name: str | None = None
    customer_tax_id: str | None = None
    customer_address: str | None = None
    customer_email: str | None = None
    customer_phone: str | None = None

    currency: str
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    discount: Decimal | None = None
    total_amount: Decimal | None = None

    overall_confidence: float
    field_confidences: dict[str, float] = Field(default_factory=dict)
    extraction_method: str | None = None
    raw_text: str | None = None
    review_notes: str | None = None
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None

    line_items: list[InvoiceLineItemResponse] = Field(default_factory=list)
    validation_issues: list[ValidationIssueResponse] = Field(default_factory=list)
    audit_logs: list[AuditLogResponse] = Field(default_factory=list)

    created_at: datetime
    updated_at: datetime


class InvoiceListResponse(BaseModel):
    """Paginated list response."""

    items: list[InvoiceSummaryResponse]
    total: int
    limit: int
    offset: int


class ProcessingStatusResponse(BaseModel):
    """Processing telemetry for a single invoice."""

    invoice_id: UUID
    status: InvoiceStatus
    processing_stage: str
    overall_confidence: float
    error_message: str | None = None
    updated_at: datetime


class LineItemUpdateInput(BaseModel):
    """Editable line item payload for Human-in-the-loop correction."""

    line_number: int = Field(ge=1)
    description: str = Field(min_length=1)
    quantity: Decimal = Field(ge=Decimal("0"))
    unit_price: Decimal = Field(ge=Decimal("0"))
    tax_amount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    discount_amount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    line_total: Decimal = Field(ge=Decimal("0"))


class InvoiceUpdateRequest(BaseModel):
    """Human-in-the-loop field correction payload."""

    actor: str = Field(default="reviewer", min_length=1, max_length=100)
    reason: str | None = Field(default=None, max_length=500)

    invoice_number: str | None = None
    invoice_date: date | None = None
    due_date: date | None = None

    vendor_name: str | None = None
    vendor_tax_id: str | None = None
    vendor_address: str | None = None
    vendor_email: str | None = None
    vendor_phone: str | None = None

    customer_name: str | None = None
    customer_tax_id: str | None = None
    customer_address: str | None = None
    customer_email: str | None = None
    customer_phone: str | None = None

    currency: str | None = Field(default=None, min_length=3, max_length=10)
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    discount: Decimal | None = None
    total_amount: Decimal | None = None
    line_items: list[LineItemUpdateInput] | None = None


class ReviewActionRequest(BaseModel):
    """Approve or reject action payload."""

    actor: str = Field(default="reviewer", min_length=1, max_length=100)
    notes: str | None = Field(default=None, max_length=1000)


class BatchUploadItemResult(BaseModel):
    """Outcome of ingesting an individual file in a batch upload."""

    filename: str
    accepted: bool
    invoice_id: UUID | None = None
    status: InvoiceStatus | None = None
    error: str | None = None


class BatchUploadResponse(BaseModel):
    """Batch upload summary."""

    batch_id: UUID
    status: BatchStatus
    total_files: int
    accepted_count: int
    rejected_count: int
    results: list[BatchUploadItemResult]


class DashboardStatsResponse(BaseModel):
    """System-wide processing analytics."""

    total_invoices: int
    pending_count: int
    processing_count: int
    needs_review_count: int
    validated_count: int
    approved_count: int
    rejected_count: int
    failed_count: int
    total_approved_amount: Decimal
    average_confidence: float
    status_breakdown: dict[str, int] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    """Health & readiness status payload."""

    status: str
    app_name: str
    version: str
    environment: str
    database: str
    ocr_engine: str
    details: dict[str, Any] = Field(default_factory=dict)
