"""Repository pattern for clean persistence access."""

import uuid
from decimal import Decimal
from typing import Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.domain.enums import InvoiceStatus, ValidationSeverity
from app.domain.schemas import DashboardStatsResponse, ExtractedInvoiceData, ValidationIssueSchema
from app.infrastructure.database.models import (
    AuditLog,
    BatchJob,
    Invoice,
    InvoiceLineItem,
    ValidationIssue,
)


class InvoiceRepository:
    """Encapsulates all SQLAlchemy queries and mutations for invoices and related entities."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create_batch(self, total_files: int) -> BatchJob:
        batch = BatchJob(total_files=total_files)
        self.session.add(batch)
        self.session.flush()
        return batch

    def get_batch(self, batch_id: uuid.UUID) -> BatchJob | None:
        return self.session.get(BatchJob, batch_id)

    def create_invoice(
        self,
        *,
        filename: str,
        content_type: str,
        file_size_bytes: int,
        file_hash: str,
        storage_path: str,
        batch_id: uuid.UUID | None = None,
        status: InvoiceStatus = InvoiceStatus.PENDING,
        processing_stage: str = "queued",
    ) -> Invoice:
        invoice = Invoice(
            batch_id=batch_id,
            filename=filename,
            content_type=content_type,
            file_size_bytes=file_size_bytes,
            file_hash=file_hash,
            storage_path=storage_path,
            status=status.value,
            processing_stage=processing_stage,
        )
        self.session.add(invoice)
        self.session.flush()
        return invoice

    def get_by_id(self, invoice_id: uuid.UUID, include_relations: bool = True) -> Invoice | None:
        stmt = select(Invoice).where(Invoice.id == invoice_id)
        if include_relations:
            stmt = stmt.options(
                selectinload(Invoice.line_items),
                selectinload(Invoice.validation_issues),
                selectinload(Invoice.audit_logs),
            )
        return self.session.scalar(stmt)

    def list_invoices(
        self,
        *,
        status: InvoiceStatus | None = None,
        search: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[Sequence[Invoice], int]:
        stmt = select(Invoice).options(selectinload(Invoice.validation_issues))
        count_stmt = select(func.count(Invoice.id))

        if status is not None:
            stmt = stmt.where(Invoice.status == status.value)
            count_stmt = count_stmt.where(Invoice.status == status.value)

        if search:
            term = f"%{search.strip()}%"
            filter_expr = or_(
                Invoice.filename.ilike(term),
                Invoice.invoice_number.ilike(term),
                Invoice.vendor_name.ilike(term),
                Invoice.customer_name.ilike(term),
            )
            stmt = stmt.where(filter_expr)
            count_stmt = count_stmt.where(filter_expr)

        stmt = stmt.order_by(Invoice.created_at.desc()).limit(limit).offset(offset)
        items = self.session.scalars(stmt).all()
        total = int(self.session.scalar(count_stmt) or 0)
        return items, total

    def find_duplicates(
        self,
        *,
        exclude_invoice_id: uuid.UUID,
        file_hash: str,
        invoice_number: str | None,
        vendor_name: str | None,
    ) -> list[Invoice]:
        """Find potential duplicates by exact file hash or invoice number + vendor."""
        conditions = [Invoice.file_hash == file_hash]
        if invoice_number and vendor_name:
            conditions.append(
                (func.lower(Invoice.invoice_number) == invoice_number.strip().lower())
                & (func.lower(Invoice.vendor_name) == vendor_name.strip().lower())
            )
        stmt = (
            select(Invoice)
            .where(Invoice.id != exclude_invoice_id)
            .where(Invoice.status != InvoiceStatus.REJECTED.value)
            .where(or_(*conditions))
        )
        return list(self.session.scalars(stmt).all())

    def apply_extraction(
        self,
        invoice: Invoice,
        data: ExtractedInvoiceData,
        document_type: str,
    ) -> Invoice:
        """Persist extracted fields and replace line items."""
        invoice.document_type = document_type
        invoice.page_count = data.page_count
        invoice.invoice_number = data.invoice_number
        invoice.invoice_date = data.invoice_date
        invoice.due_date = data.due_date

        invoice.vendor_name = data.vendor.name
        invoice.vendor_tax_id = data.vendor.tax_id
        invoice.vendor_address = data.vendor.address
        invoice.vendor_email = data.vendor.email
        invoice.vendor_phone = data.vendor.phone

        invoice.customer_name = data.customer.name
        invoice.customer_tax_id = data.customer.tax_id
        invoice.customer_address = data.customer.address
        invoice.customer_email = data.customer.email
        invoice.customer_phone = data.customer.phone

        invoice.currency = data.currency
        invoice.subtotal = data.subtotal
        invoice.tax = data.tax
        invoice.discount = data.discount
        invoice.total_amount = data.total_amount

        invoice.overall_confidence = data.overall_confidence
        invoice.field_confidences = data.field_confidences
        invoice.extraction_method = data.extraction_method
        invoice.raw_text = data.raw_text

        invoice.line_items.clear()
        self.session.flush()
        for item in data.line_items:
            invoice.line_items.append(
                InvoiceLineItem(
                    line_number=item.line_number,
                    description=item.description,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    tax_amount=item.tax_amount,
                    discount_amount=item.discount_amount,
                    line_total=item.line_total,
                    confidence=item.confidence,
                )
            )
        self.session.flush()
        return invoice

    def replace_validation_issues(
        self,
        invoice: Invoice,
        issues: Sequence[ValidationIssueSchema],
    ) -> None:
        """Replace validation issues with freshly computed deterministic checks."""
        invoice.validation_issues.clear()
        self.session.flush()
        for issue in issues:
            invoice.validation_issues.append(
                ValidationIssue(
                    code=issue.code,
                    severity=issue.severity.value,
                    field=issue.field,
                    message=issue.message,
                    expected_value=issue.expected_value,
                    actual_value=issue.actual_value,
                    resolved=False,
                )
            )
        self.session.flush()

    def add_audit_log(
        self,
        *,
        invoice_id: uuid.UUID,
        action: str,
        actor: str = "system",
        field_name: str | None = None,
        old_value: str | None = None,
        new_value: str | None = None,
        reason: str | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            invoice_id=invoice_id,
            action=action,
            actor=actor,
            field_name=field_name,
            old_value=old_value,
            new_value=new_value,
            reason=reason,
        )
        self.session.add(entry)
        self.session.flush()
        return entry

    def get_dashboard_stats(self) -> DashboardStatsResponse:
        """Aggregate invoice counts, total approved amount, and average confidence."""
        rows = self.session.execute(
            select(Invoice.status, func.count(Invoice.id)).group_by(Invoice.status)
        ).all()
        breakdown = {status: int(cnt) for status, cnt in rows}
        total = sum(breakdown.values())

        approved_sum = self.session.scalar(
            select(func.coalesce(func.sum(Invoice.total_amount), 0)).where(
                Invoice.status == InvoiceStatus.APPROVED.value
            )
        )
        avg_conf = self.session.scalar(
            select(func.coalesce(func.avg(Invoice.overall_confidence), 0.0)).where(
                Invoice.status != InvoiceStatus.PENDING.value
            )
        )

        return DashboardStatsResponse(
            total_invoices=total,
            pending_count=breakdown.get(InvoiceStatus.PENDING.value, 0),
            processing_count=breakdown.get(InvoiceStatus.PROCESSING.value, 0),
            needs_review_count=breakdown.get(InvoiceStatus.NEEDS_REVIEW.value, 0),
            validated_count=breakdown.get(InvoiceStatus.VALIDATED.value, 0),
            approved_count=breakdown.get(InvoiceStatus.APPROVED.value, 0),
            rejected_count=breakdown.get(InvoiceStatus.REJECTED.value, 0),
            failed_count=breakdown.get(InvoiceStatus.FAILED.value, 0),
            total_approved_amount=Decimal(str(approved_sum or 0)),
            average_confidence=round(float(avg_conf or 0.0), 4),
            status_breakdown=breakdown,
        )


def count_issue_severities(invoice: Invoice) -> tuple[int, int]:
    """Return (error_count, warning_count) for unresolved validation issues."""
    errors = sum(
        1
        for issue in invoice.validation_issues
        if not issue.resolved and issue.severity == ValidationSeverity.ERROR.value
    )
    warnings = sum(
        1
        for issue in invoice.validation_issues
        if not issue.resolved and issue.severity == ValidationSeverity.WARNING.value
    )
    return errors, warnings
