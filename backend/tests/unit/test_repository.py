"""Unit tests for InvoiceRepository and SQLAlchemy models."""

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.domain.enums import DocumentType, InvoiceStatus, ValidationSeverity
from app.domain.schemas import (
    ExtractedInvoiceData,
    LineItemSchema,
    PartyInfo,
    ValidationIssueSchema,
)
from app.infrastructure.database.repositories import InvoiceRepository, count_issue_severities


def test_create_invoice_apply_extraction_and_validation(db_session: Session) -> None:
    repo = InvoiceRepository(db_session)
    invoice = repo.create_invoice(
        filename="sample_invoice.pdf",
        content_type="application/pdf",
        file_size_bytes=2048,
        file_hash="abc123hash",
        storage_path="/tmp/abc123hash.pdf",
    )
    db_session.commit()

    extracted = ExtractedInvoiceData(
        invoice_number="INV-2026-001",
        invoice_date=date(2026, 5, 1),
        due_date=date(2026, 5, 31),
        vendor=PartyInfo(name="Acme Cloud Corp", tax_id="US-99-123456"),
        customer=PartyInfo(name="Beta Analytics Ltd"),
        currency="USD",
        subtotal=Decimal("100.00"),
        tax=Decimal("10.00"),
        discount=Decimal("5.00"),
        total_amount=Decimal("105.00"),
        line_items=[
            LineItemSchema(
                line_number=1,
                description="GPU Compute Hours",
                quantity=Decimal("10"),
                unit_price=Decimal("10.00"),
                line_total=Decimal("100.00"),
                confidence=0.95,
            )
        ],
        field_confidences={"invoice_number": 0.98, "total_amount": 0.96},
        overall_confidence=0.97,
        page_count=1,
    )

    repo.apply_extraction(invoice, extracted, DocumentType.PDF_DIGITAL.value)
    repo.replace_validation_issues(
        invoice,
        [
            ValidationIssueSchema(
                code="DUE_DATE_OK",
                severity=ValidationSeverity.INFO,
                field="due_date",
                message="Due date is 30 days after invoice date.",
            )
        ],
    )
    repo.add_audit_log(
        invoice_id=invoice.id,
        action="extracted",
        actor="system",
        reason="Initial automated extraction",
    )
    invoice.status = InvoiceStatus.VALIDATED.value
    db_session.commit()

    loaded = repo.get_by_id(invoice.id)
    assert loaded is not None
    assert loaded.invoice_number == "INV-2026-001"
    assert loaded.total_amount == Decimal("105.0000")
    assert len(loaded.line_items) == 1
    assert loaded.line_items[0].description == "GPU Compute Hours"
    assert len(loaded.validation_issues) == 1
    assert len(loaded.audit_logs) == 1
    assert count_issue_severities(loaded) == (0, 0)

    stats = repo.get_dashboard_stats()
    assert stats.total_invoices == 1
    assert stats.validated_count == 1
