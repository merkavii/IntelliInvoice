"""Deterministic, LLM-independent financial & consistency validation engine."""

from decimal import Decimal
import uuid

from app.core.config import Settings
from app.domain.enums import ValidationSeverity
from app.domain.schemas import (
    ExtractedInvoiceData,
    ValidationIssueSchema,
    ValidationReportSchema,
)
from app.infrastructure.database.models import Invoice
from app.infrastructure.database.repositories import InvoiceRepository


class DeterministicValidationEngine:
    """Executes pure deterministic checks for math, duplicates, completeness, and confidence."""

    def __init__(self, settings: Settings) -> None:
        self.tolerance = settings.math_tolerance
        self.confidence_threshold = settings.confidence_review_threshold

    def validate(
        self,
        data: ExtractedInvoiceData,
        *,
        invoice_id: uuid.UUID | None = None,
        file_hash: str | None = None,
        repository: InvoiceRepository | None = None,
    ) -> ValidationReportSchema:
        issues: list[ValidationIssueSchema] = []

        self._check_completeness(data, issues)
        self._check_logical_consistency(data, issues)
        self._check_financial_math(data, issues)
        self._check_confidence(data, issues)

        if repository is not None and invoice_id is not None and file_hash is not None:
            self._check_duplicates(
                data=data,
                invoice_id=invoice_id,
                file_hash=file_hash,
                repository=repository,
                issues=issues,
            )

        error_count = sum(1 for i in issues if i.severity == ValidationSeverity.ERROR)
        warning_count = sum(1 for i in issues if i.severity == ValidationSeverity.WARNING)
        requires_review = error_count > 0 or warning_count > 0

        return ValidationReportSchema(
            is_valid=error_count == 0,
            requires_human_review=requires_review,
            error_count=error_count,
            warning_count=warning_count,
            issues=issues,
        )

    def validate_persisted_invoice(
        self,
        invoice: Invoice,
        repository: InvoiceRepository,
    ) -> ValidationReportSchema:
        """Validate a persisted ORM Invoice (e.g. after HITL manual edits)."""
        from app.domain.schemas import LineItemSchema, PartyInfo

        data = ExtractedInvoiceData(
            invoice_number=invoice.invoice_number,
            invoice_date=invoice.invoice_date,
            due_date=invoice.due_date,
            vendor=PartyInfo(name=invoice.vendor_name, tax_id=invoice.vendor_tax_id),
            customer=PartyInfo(name=invoice.customer_name, tax_id=invoice.customer_tax_id),
            currency=invoice.currency,
            subtotal=invoice.subtotal,
            tax=invoice.tax,
            discount=invoice.discount,
            total_amount=invoice.total_amount,
            line_items=[
                LineItemSchema(
                    line_number=li.line_number,
                    description=li.description,
                    quantity=li.quantity,
                    unit_price=li.unit_price,
                    tax_amount=li.tax_amount,
                    discount_amount=li.discount_amount,
                    line_total=li.line_total,
                    confidence=li.confidence,
                )
                for li in invoice.line_items
            ],
            field_confidences=invoice.field_confidences or {},
            overall_confidence=invoice.overall_confidence,
            page_count=invoice.page_count,
        )
        return self.validate(
            data,
            invoice_id=invoice.id,
            file_hash=invoice.file_hash,
            repository=repository,
        )

    @staticmethod
    def _check_completeness(
        data: ExtractedInvoiceData, issues: list[ValidationIssueSchema]
    ) -> None:
        if not data.invoice_number:
            issues.append(
                ValidationIssueSchema(
                    code="MISSING_INVOICE_NUMBER",
                    severity=ValidationSeverity.ERROR,
                    field="invoice_number",
                    message="Invoice number could not be extracted.",
                )
            )
        if not data.vendor.name:
            issues.append(
                ValidationIssueSchema(
                    code="MISSING_VENDOR_NAME",
                    severity=ValidationSeverity.ERROR,
                    field="vendor_name",
                    message="Vendor name is missing.",
                )
            )
        if data.total_amount is None:
            issues.append(
                ValidationIssueSchema(
                    code="MISSING_TOTAL_AMOUNT",
                    severity=ValidationSeverity.ERROR,
                    field="total_amount",
                    message="Total invoice amount could not be determined.",
                )
            )
        if data.invoice_date is None:
            issues.append(
                ValidationIssueSchema(
                    code="MISSING_INVOICE_DATE",
                    severity=ValidationSeverity.WARNING,
                    field="invoice_date",
                    message="Invoice issue date is missing.",
                )
            )
        if not data.line_items:
            issues.append(
                ValidationIssueSchema(
                    code="MISSING_LINE_ITEMS",
                    severity=ValidationSeverity.WARNING,
                    field="line_items",
                    message="No structured line items were extracted.",
                )
            )

    @staticmethod
    def _check_logical_consistency(
        data: ExtractedInvoiceData, issues: list[ValidationIssueSchema]
    ) -> None:
        if data.invoice_date and data.due_date and data.due_date < data.invoice_date:
            issues.append(
                ValidationIssueSchema(
                    code="DUE_DATE_BEFORE_INVOICE_DATE",
                    severity=ValidationSeverity.ERROR,
                    field="due_date",
                    message="Due date precedes invoice issue date.",
                    expected_value=f">= {data.invoice_date.isoformat()}",
                    actual_value=data.due_date.isoformat(),
                )
            )

        for field_name, value in (
            ("subtotal", data.subtotal),
            ("tax", data.tax),
            ("discount", data.discount),
            ("total_amount", data.total_amount),
        ):
            if value is not None and value < Decimal("0"):
                issues.append(
                    ValidationIssueSchema(
                        code="NEGATIVE_MONETARY_VALUE",
                        severity=ValidationSeverity.ERROR,
                        field=field_name,
                        message=f"{field_name} cannot be negative.",
                        expected_value=">= 0.00",
                        actual_value=str(value),
                    )
                )

        if (
            data.subtotal is not None
            and data.discount is not None
            and data.discount > data.subtotal
        ):
            issues.append(
                ValidationIssueSchema(
                    code="DISCOUNT_EXCEEDS_SUBTOTAL",
                    severity=ValidationSeverity.ERROR,
                    field="discount",
                    message="Discount exceeds subtotal amount.",
                    expected_value=f"<= {data.subtotal}",
                    actual_value=str(data.discount),
                )
            )

    def _check_financial_math(
        self, data: ExtractedInvoiceData, issues: list[ValidationIssueSchema]
    ) -> None:
        # 1. Line item math: qty * unit_price + tax - discount == line_total
        line_sum = Decimal("0")
        for item in data.line_items:
            expected_line = (
                (item.quantity * item.unit_price)
                + item.tax_amount
                - item.discount_amount
            ).quantize(Decimal("0.01"))
            actual_line = item.line_total.quantize(Decimal("0.01"))
            line_sum += item.line_total

            if abs(expected_line - actual_line) > self.tolerance:
                issues.append(
                    ValidationIssueSchema(
                        code="LINE_ITEM_MATH_MISMATCH",
                        severity=ValidationSeverity.ERROR,
                        field=f"line_items[{item.line_number - 1}].line_total",
                        message=(
                            f"Line {item.line_number} ('{item.description}') total mismatch: "
                            f"{item.quantity} x {item.unit_price} != {item.line_total}."
                        ),
                        expected_value=str(expected_line),
                        actual_value=str(actual_line),
                    )
                )

        # 2. Sum of line items == subtotal
        if data.line_items and data.subtotal is not None:
            expected_sub = line_sum.quantize(Decimal("0.01"))
            actual_sub = data.subtotal.quantize(Decimal("0.01"))
            if abs(expected_sub - actual_sub) > self.tolerance:
                issues.append(
                    ValidationIssueSchema(
                        code="SUBTOTAL_MISMATCH",
                        severity=ValidationSeverity.ERROR,
                        field="subtotal",
                        message="Sum of line item totals does not match subtotal.",
                        expected_value=str(expected_sub),
                        actual_value=str(actual_sub),
                    )
                )

        # 3. Subtotal + Tax - Discount == Total Amount
        base_subtotal = data.subtotal if data.subtotal is not None else (line_sum if data.line_items else None)
        if base_subtotal is not None and data.total_amount is not None:
            tax_val = data.tax or Decimal("0")
            discount_val = data.discount or Decimal("0")
            expected_total = (base_subtotal + tax_val - discount_val).quantize(Decimal("0.01"))
            actual_total = data.total_amount.quantize(Decimal("0.01"))

            if abs(expected_total - actual_total) > self.tolerance:
                issues.append(
                    ValidationIssueSchema(
                        code="TOTAL_AMOUNT_MISMATCH",
                        severity=ValidationSeverity.ERROR,
                        field="total_amount",
                        message="Subtotal + tax - discount does not equal total amount.",
                        expected_value=str(expected_total),
                        actual_value=str(actual_total),
                    )
                )

    def _check_confidence(
        self, data: ExtractedInvoiceData, issues: list[ValidationIssueSchema]
    ) -> None:
        if data.overall_confidence < self.confidence_threshold:
            issues.append(
                ValidationIssueSchema(
                    code="LOW_OVERALL_CONFIDENCE",
                    severity=ValidationSeverity.WARNING,
                    field="overall_confidence",
                    message=(
                        f"Overall extraction confidence ({data.overall_confidence:.2f}) is below "
                        f"review threshold ({self.confidence_threshold:.2f})."
                    ),
                    expected_value=f">= {self.confidence_threshold:.2f}",
                    actual_value=f"{data.overall_confidence:.2f}",
                )
            )

    @staticmethod
    def _check_duplicates(
        *,
        data: ExtractedInvoiceData,
        invoice_id: uuid.UUID,
        file_hash: str,
        repository: InvoiceRepository,
        issues: list[ValidationIssueSchema],
    ) -> None:
        duplicates = repository.find_duplicates(
            exclude_invoice_id=invoice_id,
            file_hash=file_hash,
            invoice_number=data.invoice_number,
            vendor_name=data.vendor.name,
        )
        for dup in duplicates:
            if dup.file_hash == file_hash:
                issues.append(
                    ValidationIssueSchema(
                        code="DUPLICATE_FILE",
                        severity=ValidationSeverity.ERROR,
                        field="file_hash",
                        message=f"Exact file duplicate of invoice {dup.id} ({dup.filename}).",
                        actual_value=str(dup.id),
                    )
                )
                break
            issues.append(
                ValidationIssueSchema(
                    code="DUPLICATE_INVOICE_NUMBER",
                    severity=ValidationSeverity.ERROR,
                    field="invoice_number",
                    message=(
                        f"Invoice number '{data.invoice_number}' for vendor '{data.vendor.name}' "
                        f"already exists on invoice {dup.id}."
                    ),
                    actual_value=str(dup.id),
                )
            )
            break
