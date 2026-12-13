"""End-to-end invoice processing pipeline and Human-in-the-Loop (HITL) review service."""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import uuid

from app.application.extraction import HybridInvoiceExtractor
from app.application.validation import DeterministicValidationEngine
from app.core.config import Settings
from app.core.exceptions import EntityNotFoundError, InvalidStateTransitionError
from app.core.logging import get_logger
from app.domain.enums import InvoiceStatus, ValidationSeverity
from app.domain.interfaces import DocumentProcessor, InvoiceExtractor
from app.domain.schemas import InvoiceUpdateRequest, ReviewActionRequest
from app.infrastructure.database.models import Invoice, InvoiceLineItem
from app.infrastructure.database.repositories import InvoiceRepository
from app.infrastructure.ocr.processor import HybridDocumentProcessor

logger = get_logger(__name__)

_EDITABLE_SCALAR_FIELDS = (
    "invoice_number",
    "invoice_date",
    "due_date",
    "vendor_name",
    "vendor_tax_id",
    "vendor_address",
    "vendor_email",
    "vendor_phone",
    "customer_name",
    "customer_tax_id",
    "customer_address",
    "customer_email",
    "customer_phone",
    "currency",
    "subtotal",
    "tax",
    "discount",
    "total_amount",
)


class InvoiceProcessingService:
    """Orchestrates OCR, structured extraction, deterministic validation, and HITL actions."""

    def __init__(
        self,
        settings: Settings,
        repository: InvoiceRepository,
        processor: DocumentProcessor | None = None,
        extractor: InvoiceExtractor | None = None,
        validator: DeterministicValidationEngine | None = None,
    ) -> None:
        self.settings = settings
        self.repository = repository
        self.processor = processor or HybridDocumentProcessor(settings)
        self.extractor = extractor or HybridInvoiceExtractor()
        self.validator = validator or DeterministicValidationEngine(settings)

    def process_invoice(self, invoice_id: uuid.UUID) -> Invoice:
        """Execute OCR/PDF extraction and deterministic validation for a single invoice."""
        invoice = self.repository.get_by_id(invoice_id)
        if invoice is None:
            raise EntityNotFoundError(f"Invoice {invoice_id} not found.")

        invoice.status = InvoiceStatus.PROCESSING.value
        invoice.processing_stage = "ocr_and_layout"
        invoice.error_message = None
        self.repository.session.commit()

        try:
            file_path = Path(invoice.storage_path)
            extension = file_path.suffix.lstrip(".") or Path(invoice.filename).suffix.lstrip(".")
            processed_doc = self.processor.process(file_path, extension)

            invoice.processing_stage = "extracting_fields"
            self.repository.session.flush()
            extracted = self.extractor.extract(processed_doc)

            self.repository.apply_extraction(
                invoice,
                extracted,
                document_type=processed_doc.document_type.value,
            )

            invoice.processing_stage = "validating"
            self.repository.session.flush()
            report = self.validator.validate(
                extracted,
                invoice_id=invoice.id,
                file_hash=invoice.file_hash,
                repository=self.repository,
            )
            self.repository.replace_validation_issues(invoice, report.issues)

            next_status = (
                InvoiceStatus.NEEDS_REVIEW
                if report.requires_human_review
                else InvoiceStatus.VALIDATED
            )
            invoice.status = next_status.value
            invoice.processing_stage = "completed"

            self.repository.add_audit_log(
                invoice_id=invoice.id,
                action="processed",
                actor="system",
                new_value=next_status.value,
                reason=(
                    f"confidence={extracted.overall_confidence:.2f}, "
                    f"errors={report.error_count}, warnings={report.warning_count}"
                ),
            )
            self.repository.session.commit()
            logger.info(
                "invoice_processed",
                invoice_id=str(invoice.id),
                status=invoice.status,
                confidence=invoice.overall_confidence,
                errors=report.error_count,
                warnings=report.warning_count,
            )
            return self.repository.get_by_id(invoice.id)  # type: ignore[return-value]

        except Exception as exc:
            self.repository.session.rollback()
            failed = self.repository.get_by_id(invoice_id)
            if failed is not None:
                failed.status = InvoiceStatus.FAILED.value
                failed.processing_stage = "failed"
                failed.error_message = str(exc)
                self.repository.add_audit_log(
                    invoice_id=failed.id,
                    action="processing_failed",
                    actor="system",
                    new_value=InvoiceStatus.FAILED.value,
                    reason=str(exc),
                )
                self.repository.session.commit()
            logger.exception("invoice_processing_failed", invoice_id=str(invoice_id))
            raise

    def update_extracted_data(
        self,
        invoice_id: uuid.UUID,
        payload: InvoiceUpdateRequest,
    ) -> Invoice:
        """Apply human corrections, record field-level audit logs, and re-run deterministic validation."""
        invoice = self.repository.get_by_id(invoice_id)
        if invoice is None:
            raise EntityNotFoundError(f"Invoice {invoice_id} not found.")

        if invoice.status in {InvoiceStatus.APPROVED.value, InvoiceStatus.REJECTED.value}:
            raise InvalidStateTransitionError(
                f"Cannot modify invoice in '{invoice.status}' state."
            )

        updated_confidences = dict(invoice.field_confidences or {})
        payload_data = payload.model_dump(exclude_unset=True)

        for field_name in _EDITABLE_SCALAR_FIELDS:
            if field_name not in payload_data:
                continue
            new_val = payload_data[field_name]
            old_val = getattr(invoice, field_name)
            if old_val != new_val:
                setattr(invoice, field_name, new_val)
                if field_name in updated_confidences or field_name in {
                    "invoice_number",
                    "invoice_date",
                    "due_date",
                    "vendor_name",
                    "customer_name",
                    "subtotal",
                    "tax",
                    "discount",
                    "total_amount",
                }:
                    updated_confidences[field_name] = 1.0
                self.repository.add_audit_log(
                    invoice_id=invoice.id,
                    action="field_corrected",
                    actor=payload.actor,
                    field_name=field_name,
                    old_value=str(old_val) if old_val is not None else None,
                    new_value=str(new_val) if new_val is not None else None,
                    reason=payload.reason,
                )

        if payload.line_items is not None:
            old_count = len(invoice.line_items)
            invoice.line_items.clear()
            self.repository.session.flush()
            for item in payload.line_items:
                invoice.line_items.append(
                    InvoiceLineItem(
                        line_number=item.line_number,
                        description=item.description,
                        quantity=item.quantity,
                        unit_price=item.unit_price,
                        tax_amount=item.tax_amount,
                        discount_amount=item.discount_amount,
                        line_total=item.line_total,
                        confidence=1.0,
                    )
                )
            updated_confidences["line_items"] = 1.0
            self.repository.add_audit_log(
                invoice_id=invoice.id,
                action="line_items_updated",
                actor=payload.actor,
                field_name="line_items",
                old_value=f"{old_count} items",
                new_value=f"{len(payload.line_items)} items",
                reason=payload.reason,
            )

        invoice.field_confidences = updated_confidences
        core_keys = ("invoice_number", "invoice_date", "vendor_name", "total_amount", "line_items")
        invoice.overall_confidence = round(
            sum(float(updated_confidences.get(k, 0.0)) for k in core_keys) / len(core_keys),
            4,
        )

        # Re-run deterministic validation after edits
        report = self.validator.validate_persisted_invoice(invoice, self.repository)
        self.repository.replace_validation_issues(invoice, report.issues)
        invoice.status = (
            InvoiceStatus.NEEDS_REVIEW.value
            if report.requires_human_review
            else InvoiceStatus.VALIDATED.value
        )

        self.repository.session.commit()
        return self.repository.get_by_id(invoice.id)  # type: ignore[return-value]

    def approve_invoice(
        self,
        invoice_id: uuid.UUID,
        payload: ReviewActionRequest,
    ) -> Invoice:
        """Approve an invoice after verifying no unresolved ERROR-level validation issues exist."""
        invoice = self.repository.get_by_id(invoice_id)
        if invoice is None:
            raise EntityNotFoundError(f"Invoice {invoice_id} not found.")

        if invoice.status in {
            InvoiceStatus.PENDING.value,
            InvoiceStatus.PROCESSING.value,
            InvoiceStatus.FAILED.value,
            InvoiceStatus.REJECTED.value,
        }:
            raise InvalidStateTransitionError(
                f"Cannot approve invoice while in '{invoice.status}' state."
            )

        blocking_errors = [
            issue.code
            for issue in invoice.validation_issues
            if not issue.resolved and issue.severity == ValidationSeverity.ERROR.value
        ]
        if blocking_errors:
            raise InvalidStateTransitionError(
                "Cannot approve invoice with unresolved validation errors. "
                "Please correct the flagged fields first.",
                details={"blocking_errors": blocking_errors},
            )

        previous_status = invoice.status
        for issue in invoice.validation_issues:
            issue.resolved = True

        invoice.status = InvoiceStatus.APPROVED.value
        invoice.reviewed_by = payload.actor
        invoice.reviewed_at = datetime.now(timezone.utc)
        invoice.review_notes = payload.notes

        self.repository.add_audit_log(
            invoice_id=invoice.id,
            action="approved",
            actor=payload.actor,
            field_name="status",
            old_value=previous_status,
            new_value=InvoiceStatus.APPROVED.value,
            reason=payload.notes,
        )
        self.repository.session.commit()
        return self.repository.get_by_id(invoice.id)  # type: ignore[return-value]

    def reject_invoice(
        self,
        invoice_id: uuid.UUID,
        payload: ReviewActionRequest,
    ) -> Invoice:
        """Reject an invoice and record the reason in the audit log."""
        invoice = self.repository.get_by_id(invoice_id)
        if invoice is None:
            raise EntityNotFoundError(f"Invoice {invoice_id} not found.")

        if invoice.status == InvoiceStatus.APPROVED.value:
            raise InvalidStateTransitionError("Cannot reject an already approved invoice.")

        previous_status = invoice.status
        invoice.status = InvoiceStatus.REJECTED.value
        invoice.reviewed_by = payload.actor
        invoice.reviewed_at = datetime.now(timezone.utc)
        invoice.review_notes = payload.notes

        self.repository.add_audit_log(
            invoice_id=invoice.id,
            action="rejected",
            actor=payload.actor,
            field_name="status",
            old_value=previous_status,
            new_value=InvoiceStatus.REJECTED.value,
            reason=payload.notes,
        )
        self.repository.session.commit()
        return self.repository.get_by_id(invoice.id)  # type: ignore[return-value]
