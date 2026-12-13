"""Unit tests for layout-aware extraction and deterministic validation engine."""

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.application.extraction import HybridInvoiceExtractor
from app.application.validation import DeterministicValidationEngine
from app.core.config import Settings
from app.domain.enums import DocumentType, ValidationSeverity
from app.domain.interfaces import ProcessedDocument, ProcessedPage
from app.domain.schemas import ExtractedInvoiceData, LineItemSchema, PartyInfo
from app.infrastructure.database.repositories import InvoiceRepository


def test_extractor_parses_structured_invoice_text() -> None:
    raw_text = """
    Acme Cloud Systems Inc.
    120 Market St, San Francisco, CA
    Tax ID: US-94-882190
    billing@acmecloud.io

    INVOICE
    Invoice Number: INV-2026-409
    Invoice Date: 2026-06-01
    Due Date: 2026-07-01

    Bill To:
    Vertex Analytics LLC
    400 Pine St, Seattle, WA

    Description Qty Unit Price Total
    Managed GPU Cluster 4 $250.00 $1,000.00
    Object Storage 10 $15.00 $150.00

    Subtotal: $1,150.00
    Tax (10%): $115.00
    Discount: $50.00
    Total Amount: $1,215.00
    """
    doc = ProcessedDocument(
        document_type=DocumentType.PDF_DIGITAL,
        page_count=1,
        pages=[
            ProcessedPage(
                page_number=1,
                width=612.0,
                height=792.0,
                raw_text=raw_text,
                is_scanned=False,
                mean_confidence=0.98,
            )
        ],
        combined_text=raw_text,
        mean_ocr_confidence=0.98,
    )

    extracted = HybridInvoiceExtractor().extract(doc)
    assert extracted.invoice_number == "INV-2026-409"
    assert extracted.invoice_date == date(2026, 6, 1)
    assert extracted.due_date == date(2026, 7, 1)
    assert extracted.vendor.name == "Acme Cloud Systems Inc."
    assert extracted.vendor.tax_id == "US-94-882190"
    assert extracted.customer.name == "Vertex Analytics LLC"
    assert extracted.currency == "USD"
    assert len(extracted.line_items) == 2
    assert extracted.subtotal == Decimal("1150.00")
    assert extracted.tax == Decimal("115.00")
    assert extracted.discount == Decimal("50.00")
    assert extracted.total_amount == Decimal("1215.00")
    assert extracted.overall_confidence > 0.85


def test_deterministic_validation_catches_math_and_date_errors(
    test_settings: Settings, db_session: Session
) -> None:
    validator = DeterministicValidationEngine(test_settings)
    bad_data = ExtractedInvoiceData(
        invoice_number="INV-BAD-1",
        invoice_date=date(2026, 6, 15),
        due_date=date(2026, 6, 1),  # Due date before invoice date
        vendor=PartyInfo(name="Bad Math Co"),
        currency="USD",
        subtotal=Decimal("200.00"),  # Should be 150.00
        tax=Decimal("15.00"),
        discount=Decimal("0.00"),
        total_amount=Decimal("250.00"),  # Should be 215.00
        line_items=[
            LineItemSchema(
                line_number=1,
                description="Widget",
                quantity=Decimal("3"),
                unit_price=Decimal("50.00"),
                line_total=Decimal("160.00"),  # 3 * 50 != 160
                confidence=0.95,
            )
        ],
        overall_confidence=0.90,
    )

    report = validator.validate(bad_data)
    codes = {issue.code for issue in report.issues}
    assert report.is_valid is False
    assert report.requires_human_review is True
    assert "DUE_DATE_BEFORE_INVOICE_DATE" in codes
    assert "LINE_ITEM_MATH_MISMATCH" in codes
    assert "SUBTOTAL_MISMATCH" in codes
    assert "TOTAL_AMOUNT_MISMATCH" in codes
    assert all(
        issue.severity == ValidationSeverity.ERROR
        for issue in report.issues
        if issue.code in codes
    )


def test_deterministic_validation_detects_duplicates(
    test_settings: Settings, db_session: Session
) -> None:
    repo = InvoiceRepository(db_session)
    existing = repo.create_invoice(
        filename="orig.pdf",
        content_type="application/pdf",
        file_size_bytes=1024,
        file_hash="hash_dup_1",
        storage_path="/tmp/hash_dup_1.pdf",
    )
    existing.invoice_number = "INV-777"
    existing.vendor_name = "Northwind"
    db_session.commit()

    second = repo.create_invoice(
        filename="copy.pdf",
        content_type="application/pdf",
        file_size_bytes=1024,
        file_hash="hash_dup_1",
        storage_path="/tmp/hash_dup_1.pdf",
    )
    db_session.commit()

    validator = DeterministicValidationEngine(test_settings)
    data = ExtractedInvoiceData(
        invoice_number="INV-777",
        invoice_date=date(2026, 6, 1),
        vendor=PartyInfo(name="Northwind"),
        subtotal=Decimal("100.00"),
        total_amount=Decimal("100.00"),
        line_items=[
            LineItemSchema(
                line_number=1,
                description="Service",
                quantity=Decimal("1"),
                unit_price=Decimal("100.00"),
                line_total=Decimal("100.00"),
                confidence=0.95,
            )
        ],
        overall_confidence=0.95,
    )

    report = validator.validate(
        data,
        invoice_id=second.id,
        file_hash=second.file_hash,
        repository=repo,
    )
    assert any(i.code == "DUPLICATE_FILE" for i in report.issues)


def test_extractor_parses_persian_invoice_with_jalali_dates_and_digits(
    test_settings: Settings,
) -> None:
    raw_text = """
    فروشنده: شرکت پردازش هوشمند پارس
    شناسه ملی: 14009876543
    شماره فاکتور: FA-1405-88
    تاریخ فاکتور: ۱۴۰۵/۰۹/۰۱
    تاریخ سررسید: ۱۴۰۵/۰۹/۱۵
    خریدار: گروه فناوری آوا

    شرح کالا   تعداد   قیمت واحد   جمع
    سرور محاسباتی   ۲   ۵۰۰,۰۰۰   ۱,۰۰۰,۰۰۰ تومان

    جمع جزء: ۱,۰۰۰,۰۰۰ تومان
    مالیات بر ارزش افزوده (۹٪): ۹۰,۰۰۰ تومان
    تخفیف: ۴۰,۰۰۰ تومان
    مبلغ قابل پرداخت: ۱,۰۵۰,۰۰۰ تومان
    """
    doc = ProcessedDocument(
        document_type=DocumentType.PDF_DIGITAL,
        page_count=1,
        pages=[
            ProcessedPage(
                page_number=1,
                width=595.0,
                height=842.0,
                raw_text=raw_text,
                is_scanned=False,
                mean_confidence=0.97,
            )
        ],
        combined_text=raw_text,
        mean_ocr_confidence=0.97,
    )

    extracted = HybridInvoiceExtractor().extract(doc)
    assert extracted.invoice_number == "FA-1405-88"
    assert extracted.invoice_date == date(2026, 11, 22)
    assert extracted.due_date == date(2026, 12, 6)
    assert extracted.vendor.name == "شرکت پردازش هوشمند پارس"
    assert extracted.vendor.tax_id == "14009876543"
    assert extracted.customer.name == "گروه فناوری آوا"
    assert extracted.currency == "IRT"
    assert len(extracted.line_items) == 1
    assert extracted.line_items[0].quantity == Decimal("2")
    assert extracted.line_items[0].unit_price == Decimal("500000")
    assert extracted.line_items[0].line_total == Decimal("1000000")
    assert extracted.subtotal == Decimal("1000000")
    assert extracted.tax == Decimal("90000")
    assert extracted.discount == Decimal("40000")
    assert extracted.total_amount == Decimal("1050000")

    report = DeterministicValidationEngine(test_settings).validate(extracted)
    assert report.is_valid is True
    assert report.error_count == 0

