"""Layout-aware invoice information extraction with per-field confidence scoring."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re

from app.core.logging import get_logger
from app.domain.interfaces import OCRWord, ProcessedDocument
from app.domain.schemas import (
    ExtractedInvoiceData,
    LineItemSchema,
    PartyInfo,
)

logger = get_logger(__name__)

_CURRENCY_MAP = {
    "$": "USD",
    "USD": "USD",
    "US$": "USD",
    "€": "EUR",
    "EUR": "EUR",
    "£": "GBP",
    "GBP": "GBP",
    "CAD": "CAD",
    "AUD": "AUD",
    "AED": "AED",
    "CHF": "CHF",
    "JPY": "JPY",
    "¥": "JPY",
    "IRR": "IRR",
    "IRT": "IRT",
    "ریال": "IRR",
    "تومان": "IRT",
}

_DIGIT_TRANSLATION = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫٬،", "01234567890123456789.,,")

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%d-%m-%Y",
    "%m-%d-%Y",
    "%d.%m.%Y",
    "%b %d, %Y",
    "%B %d, %Y",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d %Y",
    "%B %d %Y",
)

_MONEY_PATTERN = re.compile(
    r"(?:US\$|USD|EUR|GBP|CAD|AUD|AED|CHF|JPY|IRR|IRT|ریال|تومان|[$€£¥])?\s*"
    r"(\(?\s*-?\d{1,3}(?:,\d{3})*(?:\.\d{1,4})?\s*\)?|\(?\s*-?\d+(?:\.\d{1,4})?\s*\)?)"
)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)\d{3,4}[\s.-]?\d{3,4}")
_TAX_ID_RE = re.compile(
    r"(?:TAX\s*ID|VAT(?:\s*NO|\s*ID)?|EIN|TIN|ABN|GSTIN|شناسه\s*ملی|کد\s*اقتصادی)\s*[:#-]?\s*([A-Z0-9-]{5,25})",
    re.IGNORECASE,
)


def _normalize_digits(text: str) -> str:
    """Convert Persian/Arabic-Indic numerals and separators to ASCII equivalents."""
    return text.translate(_DIGIT_TRANSLATION)


def _jalali_to_gregorian(jy: int, jm: int, jd: int) -> date | None:
    """Convert Solar Hijri (Jalali) date (1300-1499) to Gregorian datetime.date."""
    if not (1300 <= jy <= 1499 and 1 <= jm <= 12 and 1 <= jd <= 31):
        return None
    jy += 1595
    days = (
        -355668
        + (365 * jy)
        + ((jy // 33) * 8)
        + (((jy % 33) + 3) // 4)
        + jd
        + ((jm - 1) * 31 if jm < 7 else ((jm - 7) * 30) + 186)
    )
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    sal_a = [0, 31, 29 if ((gy % 4 == 0 and gy % 100 != 0) or (gy % 400 == 0)) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 0
    while gm < 13 and gd > sal_a[gm]:
        gd -= sal_a[gm]
        gm += 1
    try:
        return date(gy, gm, gd)
    except ValueError:
        return None


def _parse_decimal(raw: str | None) -> Decimal | None:
    if not raw:
        return None
    cleaned = _normalize_digits(raw).strip()
    negative = False
    if cleaned.startswith("(") and cleaned.endswith(")"):
        negative = True
        cleaned = cleaned[1:-1].strip()
    cleaned = re.sub(r"[^\d.,-]", "", cleaned)
    if not cleaned or cleaned in {"-", "."}:
        return None
    # Handle European comma-decimal when no dot exists and comma has 2 trailing digits
    if "," in cleaned and "." not in cleaned:
        parts = cleaned.split(",")
        if len(parts[-1]) in {1, 2}:
            cleaned = "".join(parts[:-1]) + "." + parts[-1]
        else:
            cleaned = cleaned.replace(",", "")
    else:
        cleaned = cleaned.replace(",", "")
    try:
        val = Decimal(cleaned)
        return -abs(val) if negative else val
    except InvalidOperation:
        return None


def _parse_date(raw: str | None) -> date | None:
    if not raw:
        return None
    candidate = _normalize_digits(re.sub(r"\s+", " ", raw.strip())).rstrip(".,;")
    # Strip ordinal suffixes like 1st, 2nd, 3rd, 4th
    candidate = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", candidate, flags=re.IGNORECASE)

    # Check Jalali YYYY/MM/DD or YYYY-MM-DD (13xx or 14xx)
    m_jalali = re.match(r"^(1[34]\d{2})[/-](\d{1,2})[/-](\d{1,2})$", candidate)
    if m_jalali:
        converted = _jalali_to_gregorian(
            int(m_jalali.group(1)),
            int(m_jalali.group(2)),
            int(m_jalali.group(3)),
        )
        if converted is not None:
            return converted

    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(candidate, fmt).date()
        except ValueError:
            continue
    return None


def _tokens_confidence(words: list[OCRWord], target: str | None, base_ocr_conf: float) -> float:
    """Estimate OCR confidence for an extracted value by matching against OCR words."""
    if not target:
        return 0.0
    if not words:
        return round(base_ocr_conf, 4)

    target_tokens = {tok.lower() for tok in re.split(r"\W+", target) if len(tok) >= 2}
    if not target_tokens:
        return round(base_ocr_conf, 4)

    matched_confs = [
        w.confidence
        for w in words
        if any(tok in w.text.lower() or w.text.lower() in tok for tok in target_tokens)
    ]
    if not matched_confs:
        return round(base_ocr_conf * 0.9, 4)
    return round(min(1.0, sum(matched_confs) / len(matched_confs)), 4)


class HybridInvoiceExtractor:
    """Extracts structured financial data from multi-page digital and scanned invoices."""

    def extract(self, document: ProcessedDocument) -> ExtractedInvoiceData:
        text = document.combined_text or ""
        normalized_text = _normalize_digits(text)
        lines = [ln.strip() for ln in normalized_text.splitlines() if ln.strip()]
        all_words = [w for page in document.pages for w in page.words]
        base_conf = document.mean_ocr_confidence or 0.7

        currency = self._extract_currency(normalized_text)
        invoice_number, inv_num_score = self._extract_invoice_number(lines)
        invoice_date, inv_date_score = self._extract_labeled_date(
            lines,
            labels=(
                "invoice date",
                "inv date",
                "issue date",
                "date of issue",
                "dated",
                "date",
                "تاریخ فاکتور",
                "تاریخ صدور",
                "تاریخ",
            ),
            exclude_labels=("due", "payment", "سررسید", "پرداخت"),
        )
        due_date, due_date_score = self._extract_labeled_date(
            lines,
            labels=("due date", "payment due", "pay by", "due on", "تاریخ سررسید", "سررسید", "مهلت پرداخت"),
        )

        vendor = self._extract_vendor(lines)
        customer = self._extract_customer(lines)

        line_items, line_items_score = self._extract_line_items(document, lines, base_conf)

        subtotal, subtotal_score = self._extract_labeled_amount(
            lines,
            labels=(
                "subtotal",
                "sub total",
                "sub-total",
                "net amount",
                "taxable amount",
                "جمع جزء",
                "جمع اقلام",
                "مبلغ قبل از مالیات",
                "جمع قبل از تخفیف",
            ),
        )
        tax, tax_score = self._extract_labeled_amount(
            lines,
            labels=("sales tax", "vat", "gst", "tax", "مالیات بر ارزش افزوده", "ارزش افزوده", "مالیات"),
            ignore_percentage_only=True,
        )
        discount, discount_score = self._extract_labeled_amount(
            lines,
            labels=("discount", "total discount", "promo", "تخفیف کل", "تخفیف"),
            allow_negative=True,
        )
        if discount is not None and discount < 0:
            discount = abs(discount)

        total_amount, total_score = self._extract_labeled_amount(
            lines,
            labels=(
                "grand total",
                "total amount",
                "amount due",
                "balance due",
                "total due",
                "invoice total",
                "total",
                "مبلغ قابل پرداخت",
                "قابل پرداخت",
                "جمع کل",
                "مبلغ کل",
                "جمع فاکتور",
            ),
            exclude_prefixes=("sub", "line", "item"),
        )

        # Combine label-match strength with actual OCR word confidence
        field_confidences = {
            "invoice_number": round(inv_num_score * _tokens_confidence(all_words, invoice_number, base_conf), 4)
            if invoice_number
            else 0.0,
            "invoice_date": round(inv_date_score * base_conf, 4) if invoice_date else 0.0,
            "due_date": round(due_date_score * base_conf, 4) if due_date else 0.0,
            "vendor_name": round(0.95 * _tokens_confidence(all_words, vendor.name, base_conf), 4)
            if vendor.name
            else 0.0,
            "customer_name": round(0.92 * _tokens_confidence(all_words, customer.name, base_conf), 4)
            if customer.name
            else 0.0,
            "currency": round(0.98 * base_conf, 4),
            "subtotal": round(subtotal_score * base_conf, 4) if subtotal is not None else 0.0,
            "tax": round(tax_score * base_conf, 4) if tax is not None else 0.0,
            "discount": round(discount_score * base_conf, 4) if discount is not None else 0.0,
            "total_amount": round(total_score * base_conf, 4) if total_amount is not None else 0.0,
            "line_items": round(line_items_score, 4) if line_items else 0.0,
        }

        core_keys = ("invoice_number", "invoice_date", "vendor_name", "total_amount", "line_items")
        overall = sum(field_confidences[k] for k in core_keys) / len(core_keys)

        return ExtractedInvoiceData(
            invoice_number=invoice_number,
            invoice_date=invoice_date,
            due_date=due_date,
            vendor=vendor,
            customer=customer,
            currency=currency,
            subtotal=subtotal,
            tax=tax,
            discount=discount,
            total_amount=total_amount,
            line_items=line_items,
            field_confidences=field_confidences,
            overall_confidence=round(overall, 4),
            page_count=document.page_count,
            extraction_method=f"hybrid_{document.document_type.value}",
            raw_text=text,
        )

    @staticmethod
    def _extract_currency(text: str) -> str:
        for code in ("USD", "EUR", "GBP", "CAD", "AUD", "AED", "CHF", "JPY", "IRR", "IRT"):
            if re.search(rf"\b{code}\b", text):
                return code
        if "تومان" in text:
            return "IRT"
        if "ریال" in text:
            return "IRR"
        for symbol, code in _CURRENCY_MAP.items():
            if len(symbol) == 1 and symbol in text:
                return code
        return "USD"

    @staticmethod
    def _extract_invoice_number(lines: list[str]) -> tuple[str | None, float]:
        patterns = [
            re.compile(
                r"(?:invoice\s*(?:number|no\.?|#)|inv\s*(?:no\.?|#)|bill\s*no\.?"
                r"|شماره\s*فاکتور|شماره\s*صورتحساب|شماره\s*سریال)\s*[:#-]?\s*([A-Z0-9][A-Z0-9/_-]{1,30})",
                re.IGNORECASE,
            ),
            re.compile(r"\b(INV[-_/]\d{2,12}(?:[-_/]\d+)?)\b", re.IGNORECASE),
        ]
        for idx, line in enumerate(lines[:35]):
            for p_idx, pattern in enumerate(patterns):
                match = pattern.search(line)
                if match:
                    val = match.group(1).strip(" .,:;")
                    if val.lower() not in {"date", "total", "page", "amount"}:
                        return val, (0.98 if p_idx == 0 else 0.90)
            # Check label at end of line with value on next line
            if re.search(r"(?:invoice\s*(?:number|no\.?|#))\s*:?\s*$", line, re.IGNORECASE) and idx + 1 < len(lines):
                nxt = lines[idx + 1].split()[0].strip(" .,:;")
                if re.match(r"^[A-Z0-9][A-Z0-9/_-]{2,30}$", nxt, re.IGNORECASE):
                    return nxt, 0.92
        return None, 0.0

    @staticmethod
    def _extract_labeled_date(
        lines: list[str],
        labels: tuple[str, ...],
        exclude_labels: tuple[str, ...] = (),
    ) -> tuple[date | None, float]:
        date_token = (
            r"(\d{4}[-/]\d{1,2}[-/]\d{1,2}"
            r"|\d{1,2}[./-]\d{1,2}[./-]\d{2,4}"
            r"|[A-Za-z]{3,9}\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}"
            r"|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\s+\d{4})"
        )
        for line in lines:
            lower = line.lower()
            if any(ex in lower for ex in exclude_labels):
                continue
            for label in labels:
                if label in lower:
                    after = re.split(re.escape(label), line, maxsplit=1, flags=re.IGNORECASE)[-1]
                    match = re.search(date_token, after)
                    if match:
                        parsed = _parse_date(match.group(1))
                        if parsed is not None:
                            return parsed, 0.96
        return None, 0.0

    @staticmethod
    def _extract_labeled_amount(
        lines: list[str],
        labels: tuple[str, ...],
        exclude_prefixes: tuple[str, ...] = (),
        ignore_percentage_only: bool = False,
        allow_negative: bool = False,
    ) -> tuple[Decimal | None, float]:
        # Search bottom-up so summary totals take priority over line-item mentions
        for line in reversed(lines):
            lower = line.lower()
            for label in labels:
                pattern = rf"(?<!\w){re.escape(label)}(?!\w)"
                m_label = re.search(pattern, lower)
                if not m_label:
                    continue
                prefix_window = lower[max(0, m_label.start() - 6) : m_label.start()]
                if any(ex in prefix_window for ex in exclude_prefixes):
                    continue

                tail = line[m_label.end() :]
                # Strip parenthetical tax percentage e.g. "(10%)" before finding monetary amount
                if ignore_percentage_only:
                    tail = re.sub(r"\(\s*\d+(?:\.\d+)?\s*%\s*\)", " ", tail)
                    tail = re.sub(r"\b\d+(?:\.\d+)?\s*%", " ", tail)

                matches = _MONEY_PATTERN.findall(tail)
                if not matches:
                    continue
                val = _parse_decimal(matches[-1])
                if val is not None:
                    if not allow_negative and val < 0:
                        val = abs(val)
                    return val, 0.96
        return None, 0.0

    @staticmethod
    def _extract_party_details(block_lines: list[str]) -> PartyInfo:
        if not block_lines:
            return PartyInfo()
        joined = "\n".join(block_lines)
        email_m = _EMAIL_RE.search(joined)
        phone_m = _PHONE_RE.search(joined)
        tax_m = _TAX_ID_RE.search(joined)

        cleaned_lines: list[str] = []
        for ln in block_lines:
            if email_m and email_m.group(0) in ln:
                continue
            if tax_m and tax_m.group(0) in ln:
                continue
            if re.match(r"^(?:phone|tel|email|vat|tax\s*id)\b", ln, re.IGNORECASE):
                continue
            cleaned_lines.append(ln)

        name = cleaned_lines[0] if cleaned_lines else None
        address = ", ".join(cleaned_lines[1:4]) if len(cleaned_lines) > 1 else None
        return PartyInfo(
            name=name,
            tax_id=tax_m.group(1) if tax_m else None,
            address=address,
            email=email_m.group(0) if email_m else None,
            phone=phone_m.group(0) if phone_m else None,
        )

    def _extract_vendor(self, lines: list[str]) -> PartyInfo:
        # 1. Explicit Vendor/From/Seller anchor
        for idx, ln in enumerate(lines[:30]):
            m = re.match(
                r"^(?:vendor|from|seller|supplier|فروشنده|صادرکننده|نام\s*فروشنده)\s*:\s*(.*)$",
                ln,
                re.IGNORECASE,
            )
            if m:
                block = [m.group(1).strip()] if m.group(1).strip() else []
                for nxt in lines[idx + 1 : idx + 6]:
                    if re.match(
                        r"^(?:bill\s*to|customer|client|ship\s*to|invoice\s*(?:no|#|date)|date"
                        r"|خریدار|مشتری|شماره\s*فاکتور|تاریخ)\b",
                        nxt,
                        re.IGNORECASE,
                    ):
                        break
                    block.append(nxt)
                return self._extract_party_details(block)

        # 2. Fallback: top header lines prior to Bill To / Invoice metadata
        header_block: list[str] = []
        for ln in lines[:10]:
            if re.match(
                r"^(?:invoice\b|tax\s+invoice\b|bill\s*to|sold\s*to|customer|date\b|صورتحساب|فاکتور|خریدار|تاریخ)",
                ln,
                re.IGNORECASE,
            ):
                if header_block:
                    break
                continue
            header_block.append(ln)
            if len(header_block) >= 4:
                break
        return self._extract_party_details(header_block)

    def _extract_customer(self, lines: list[str]) -> PartyInfo:
        for idx, ln in enumerate(lines):
            m = re.match(
                r"^(?:bill\s*to|sold\s*to|customer|client|billed\s*to|to|خریدار|نام\s*خریدار|مشتری|صورتحساب\s*به\s*نام)\s*:\s*(.*)$",
                ln,
                re.IGNORECASE,
            )
            if m or re.match(r"^(?:bill\s*to|sold\s*to|customer|client|خریدار|مشتری)\s*$", ln, re.IGNORECASE):
                block: list[str] = []
                if m and m.group(1).strip():
                    block.append(m.group(1).strip())
                for nxt in lines[idx + 1 : idx + 6]:
                    if re.match(
                        r"^(?:description|item|qty|quantity|invoice\s*(?:no|#|date)|due\s*date|subtotal|ship\s*to"
                        r"|شرح|نام\s*کالا|تعداد|تاریخ|جمع)\b",
                        nxt,
                        re.IGNORECASE,
                    ):
                        break
                    block.append(nxt)
                return self._extract_party_details(block)
        return PartyInfo()

    def _extract_line_items(
        self,
        document: ProcessedDocument,
        lines: list[str],
        base_conf: float,
    ) -> tuple[list[LineItemSchema], float]:
        # Strategy A: structured tables from pdfplumber
        table_items = self._parse_tables(document, base_conf)
        if table_items:
            return table_items, round(0.95 * base_conf, 4)

        # Strategy B: layout text line parser
        text_items = self._parse_text_line_items(lines, base_conf)
        if text_items:
            return text_items, round(0.85 * base_conf, 4)

        return [], 0.0

    @staticmethod
    def _parse_tables(document: ProcessedDocument, base_conf: float) -> list[LineItemSchema]:
        items: list[LineItemSchema] = []
        line_no = 1
        for page in document.pages:
            for table in page.tables:
                if len(table) < 2:
                    continue
                headers = [h.lower() for h in table[0]]
                desc_col = next(
                    (
                        i
                        for i, h in enumerate(headers)
                        if any(k in h for k in ("desc", "item", "service", "product", "شرح", "کالا", "خدمت"))
                    ),
                    None,
                )
                qty_col = next(
                    (
                        i
                        for i, h in enumerate(headers)
                        if any(k in h for k in ("qty", "quant", "hours", "units", "تعداد", "مقدار"))
                    ),
                    None,
                )
                price_col = next(
                    (
                        i
                        for i, h in enumerate(headers)
                        if any(k in h for k in ("unit", "rate", "price", "فی", "قیمت واحد", "قیمت"))
                    ),
                    None,
                )
                total_col = next(
                    (
                        i
                        for i, h in enumerate(headers)
                        if any(k in h for k in ("amount", "total", "ext", "جمع", "مبلغ کل"))
                    ),
                    None,
                )
                if desc_col is None or total_col is None:
                    continue

                for row in table[1:]:
                    if len(row) <= max(desc_col, total_col):
                        continue
                    desc = row[desc_col].strip()
                    if not desc or re.match(r"^(?:subtotal|tax|total|discount)\b", desc, re.IGNORECASE):
                        continue
                    line_total = _parse_decimal(row[total_col])
                    if line_total is None:
                        continue
                    qty = _parse_decimal(row[qty_col]) if qty_col is not None and qty_col < len(row) else Decimal("1")
                    unit_price = (
                        _parse_decimal(row[price_col])
                        if price_col is not None and price_col < len(row)
                        else line_total
                    )
                    items.append(
                        LineItemSchema(
                            line_number=line_no,
                            description=desc,
                            quantity=qty if qty is not None else Decimal("1"),
                            unit_price=unit_price if unit_price is not None else line_total,
                            line_total=line_total,
                            confidence=round(0.94 * base_conf, 4),
                        )
                    )
                    line_no += 1
        return items

    @staticmethod
    def _parse_text_line_items(lines: list[str], base_conf: float) -> list[LineItemSchema]:
        items: list[LineItemSchema] = []
        in_table = False
        line_no = 1

        row_3_nums = re.compile(
            r"^(?P<desc>.+?)\s+(?P<qty>\d+(?:\.\d+)?)\s+"
            r"(?:[$€£]?\s*(?P<price>\d{1,3}(?:,\d{3})*(?:\.\d{1,4})?|\d+(?:\.\d{1,4})?))\s+"
            r"(?:[$€£]?\s*(?P<total>\d{1,3}(?:,\d{3})*(?:\.\d{1,4})?|\d+(?:\.\d{1,4})?))\s*(?:ریال|تومان|IRR|IRT)?$"
        )
        row_2_nums = re.compile(
            r"^(?P<desc>.+?)\s+(?P<qty>\d+(?:\.\d+)?)\s*x\s*"
            r"(?:[$€£]?\s*(?P<price>\d{1,3}(?:,\d{3})*(?:\.\d{1,4})?|\d+(?:\.\d{1,4})?))\s*=?\s*"
            r"(?:[$€£]?\s*(?P<total>\d{1,3}(?:,\d{3})*(?:\.\d{1,4})?|\d+(?:\.\d{1,4})?))$"
        )

        for ln in lines:
            lower = ln.lower()
            if (
                re.search(r"\b(?:description|item|service)\b|شرح|نام\s*کالا|کالا", lower)
                and re.search(r"\b(?:qty|quantity|hours|rate|price|amount|total)\b|تعداد|مقدار|فی|قیمت|جمع|مبلغ", lower)
            ):
                in_table = True
                continue

            if in_table and re.match(
                r"^(?:subtotal|sub-total|sub total|tax|vat|gst|discount|total\b|amount due|notes|thank you"
                r"|جمع\s*جزء|جمع\s*اقلام|جمع\s*کل|مبلغ\s*کل|قابل\s*پرداخت|مالیات|تخفیف)",
                lower,
            ):
                in_table = False
                continue

            m = row_3_nums.match(ln) or row_2_nums.match(ln)
            if m:
                desc = m.group("desc").strip(" -|")
                if re.match(
                    r"^(?:subtotal|tax|vat|discount|total|invoice|due|page|جمع|مالیات|تخفیف|مبلغ|شماره|تاریخ)\b",
                    desc,
                    re.IGNORECASE,
                ):
                    continue
                qty = _parse_decimal(m.group("qty"))
                unit_price = _parse_decimal(m.group("price"))
                line_total = _parse_decimal(m.group("total"))
                if desc and qty is not None and unit_price is not None and line_total is not None:
                    items.append(
                        LineItemSchema(
                            line_number=line_no,
                            description=desc,
                            quantity=qty,
                            unit_price=unit_price,
                            line_total=line_total,
                            confidence=round(0.86 * base_conf, 4),
                        )
                    )
                    line_no += 1
        return items
