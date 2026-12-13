"""Hybrid PDF & Image DocumentProcessor combining PyMuPDF, pdfplumber, OpenCV, and Tesseract."""

from pathlib import Path
import shutil

import cv2
import pymupdf
import numpy as np
import pdfplumber
import pytesseract
from pytesseract import Output

from app.core.config import Settings
from app.core.exceptions import ExtractionError
from app.core.logging import get_logger
from app.domain.enums import DocumentType
from app.domain.interfaces import OCRWord, ProcessedDocument, ProcessedPage
from app.infrastructure.ocr.preprocessor import ImagePreprocessor

logger = get_logger(__name__)


def _group_words_into_lines(words: list[OCRWord], y_tolerance: float = 6.0) -> str:
    """Reconstruct reading-order lines from spatial word bounding boxes."""
    if not words:
        return ""

    sorted_words = sorted(words, key=lambda w: (w.y, w.x))
    lines: list[list[OCRWord]] = []
    current_line: list[OCRWord] = [sorted_words[0]]
    current_y = sorted_words[0].y

    for word in sorted_words[1:]:
        tol = max(y_tolerance, word.height * 0.45)
        if abs(word.y - current_y) <= tol:
            current_line.append(word)
        else:
            lines.append(sorted(current_line, key=lambda w: w.x))
            current_line = [word]
            current_y = word.y

    if current_line:
        lines.append(sorted(current_line, key=lambda w: w.x))

    return "\n".join(" ".join(w.text for w in line) for line in lines)


class HybridDocumentProcessor:
    """Extracts digital text/tables from PDFs and falls back to preprocessed OCR for scans/images."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.preprocessor = ImagePreprocessor()
        self._configure_tesseract()

    def _configure_tesseract(self) -> None:
        cmd_path = Path(self.settings.tesseract_cmd)
        if cmd_path.exists():
            pytesseract.pytesseract.tesseract_cmd = str(cmd_path)
        else:
            resolved = shutil.which(self.settings.tesseract_cmd) or shutil.which("tesseract")
            if resolved:
                pytesseract.pytesseract.tesseract_cmd = resolved

    def _resolve_ocr_language(self) -> str:
        """Keep only installed Tesseract language packs, falling back to 'eng'."""
        requested = [part.strip() for part in self.settings.ocr_language.split("+") if part.strip()]
        if not requested:
            return "eng"
        try:
            available = set(pytesseract.get_languages(config=""))
            valid = [lang for lang in requested if lang in available]
            if valid:
                return "+".join(valid)
        except Exception:
            pass
        return requested[0]

    def process(self, file_path: Path, extension: str) -> ProcessedDocument:
        ext = extension.lower().lstrip(".")
        if ext == "pdf":
            return self._process_pdf(file_path)
        if ext in {"png", "jpg", "jpeg"}:
            doc_type = DocumentType.IMAGE_PNG if ext == "png" else DocumentType.IMAGE_JPG
            return self._process_image(file_path, doc_type)
        raise ExtractionError(f"Unsupported extension for processing: {extension}")

    def _process_image(self, file_path: Path, doc_type: DocumentType) -> ProcessedDocument:
        image_bgr = cv2.imread(str(file_path))
        if image_bgr is None:
            raise ExtractionError(f"Failed to decode image '{file_path.name}'.")

        processed_page = self._ocr_image_array(image_bgr, page_number=1)
        return ProcessedDocument(
            document_type=doc_type,
            page_count=1,
            pages=[processed_page],
            combined_text=processed_page.raw_text,
            mean_ocr_confidence=processed_page.mean_confidence,
        )

    def _process_pdf(self, file_path: Path) -> ProcessedDocument:
        pages: list[ProcessedPage] = []
        any_scanned = False

        try:
            with pymupdf.open(str(file_path)) as pdf_doc, pdfplumber.open(str(file_path)) as plumber_doc:
                page_count = pdf_doc.page_count
                for idx in range(page_count):
                    page_number = idx + 1
                    fitz_page = pdf_doc.load_page(idx)
                    plumber_page = plumber_doc.pages[idx]
                    rect = fitz_page.rect

                    raw_text = fitz_page.get_text("text").strip()
                    tables = self._extract_pdfplumber_tables(plumber_page)

                    if len(raw_text) >= self.settings.min_digital_text_chars:
                        words = self._extract_fitz_words(fitz_page, page_number)
                        ordered_text = _group_words_into_lines(words, y_tolerance=4.0) or raw_text
                        pages.append(
                            ProcessedPage(
                                page_number=page_number,
                                width=float(rect.width),
                                height=float(rect.height),
                                raw_text=ordered_text,
                                words=words,
                                tables=tables,
                                is_scanned=False,
                                mean_confidence=0.98,
                            )
                        )
                    else:
                        any_scanned = True
                        pixmap = fitz_page.get_pixmap(dpi=self.settings.ocr_dpi, alpha=False)
                        img_array = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
                            pixmap.height, pixmap.width, pixmap.n
                        )
                        if pixmap.n == 3:
                            img_bgr = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
                        else:
                            img_bgr = img_array
                        ocr_page = self._ocr_image_array(img_bgr, page_number=page_number)
                        ocr_page.tables = tables
                        pages.append(ocr_page)
        except ExtractionError:
            raise
        except Exception as exc:
            raise ExtractionError(f"Failed to process PDF '{file_path.name}': {exc}") from exc

        combined_text = "\n\n--- PAGE BREAK ---\n\n".join(
            p.raw_text for p in pages if p.raw_text.strip()
        )
        mean_conf = (
            sum(p.mean_confidence for p in pages) / len(pages)
            if pages
            else 0.0
        )
        doc_type = DocumentType.PDF_SCANNED if any_scanned else DocumentType.PDF_DIGITAL

        logger.info(
            "document_processed",
            filename=file_path.name,
            doc_type=doc_type.value,
            page_count=len(pages),
            mean_confidence=round(mean_conf, 3),
        )
        return ProcessedDocument(
            document_type=doc_type,
            page_count=len(pages),
            pages=pages,
            combined_text=combined_text,
            mean_ocr_confidence=round(mean_conf, 4),
        )

    @staticmethod
    def _extract_fitz_words(fitz_page: pymupdf.Page, page_number: int) -> list[OCRWord]:
        raw_words = fitz_page.get_text("words")
        words: list[OCRWord] = []
        for item in raw_words:
            x0, y0, x1, y1, text, *_ = item
            cleaned = str(text).strip()
            if not cleaned:
                continue
            words.append(
                OCRWord(
                    text=cleaned,
                    x=float(x0),
                    y=float(y0),
                    width=float(x1 - x0),
                    height=float(y1 - y0),
                    confidence=0.98,
                    page_number=page_number,
                )
            )
        return words

    @staticmethod
    def _extract_pdfplumber_tables(plumber_page: pdfplumber.page.Page) -> list[list[list[str]]]:
        extracted: list[list[list[str]]] = []
        try:
            raw_tables = plumber_page.extract_tables() or []
            for tbl in raw_tables:
                normalized_rows = [
                    [str(cell).strip() if cell is not None else "" for cell in row]
                    for row in tbl
                    if any(cell is not None and str(cell).strip() for cell in row)
                ]
                if normalized_rows:
                    extracted.append(normalized_rows)
        except Exception:
            # Table extraction failure is non-fatal; line-item heuristic parser handles fallback
            pass
        return extracted

    def _ocr_image_array(self, image_bgr: np.ndarray, page_number: int) -> ProcessedPage:
        enhanced = self.preprocessor.preprocess(image_bgr)
        height, width = enhanced.shape[:2]

        try:
            data = pytesseract.image_to_data(
                enhanced,
                lang=self._resolve_ocr_language(),
                config="--oem 3 --psm 6",
                output_type=Output.DICT,
            )
        except Exception as exc:
            raise ExtractionError(f"Tesseract OCR failed on page {page_number}: {exc}") from exc

        words: list[OCRWord] = []
        confidences: list[float] = []
        n_boxes = len(data.get("text", []))

        for i in range(n_boxes):
            txt = str(data["text"][i]).strip()
            raw_conf = float(data["conf"][i])
            if not txt or raw_conf < 0:
                continue
            norm_conf = max(0.0, min(1.0, raw_conf / 100.0))
            words.append(
                OCRWord(
                    text=txt,
                    x=float(data["left"][i]),
                    y=float(data["top"][i]),
                    width=float(data["width"][i]),
                    height=float(data["height"][i]),
                    confidence=norm_conf,
                    page_number=page_number,
                )
            )
            confidences.append(norm_conf)

        ordered_text = _group_words_into_lines(words, y_tolerance=12.0)
        mean_conf = sum(confidences) / len(confidences) if confidences else 0.0

        return ProcessedPage(
            page_number=page_number,
            width=float(width),
            height=float(height),
            raw_text=ordered_text,
            words=words,
            tables=[],
            is_scanned=True,
            mean_confidence=round(mean_conf, 4),
        )
