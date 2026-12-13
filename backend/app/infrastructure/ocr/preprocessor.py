"""OpenCV image preprocessing pipeline for scanned invoices and photos."""

import cv2
import numpy as np


class ImagePreprocessor:
    """Enhances scanned/photographed invoice pages for higher OCR accuracy."""

    def __init__(self, target_min_width: int = 1600) -> None:
        self.target_min_width = target_min_width

    def preprocess(self, image_bgr: np.ndarray) -> np.ndarray:
        """Apply upscaling, grayscale conversion, denoising, deskewing, and contrast enhancement."""
        if image_bgr is None or image_bgr.size == 0:
            raise ValueError("Empty image array passed to ImagePreprocessor.")

        # 1. Upscale low-resolution images so small invoice fonts are legible to Tesseract
        height, width = image_bgr.shape[:2]
        if width < self.target_min_width:
            scale = min(self.target_min_width / max(width, 1), 3.0)
            image_bgr = cv2.resize(
                image_bgr,
                None,
                fx=scale,
                fy=scale,
                interpolation=cv2.INTER_CUBIC,
            )

        # 2. Convert to grayscale
        if len(image_bgr.shape) == 3:
            gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        else:
            gray = image_bgr.copy()

        # 3. Mild denoising while preserving crisp text edges
        denoised = cv2.fastNlMeansDenoising(gray, h=7, templateWindowSize=7, searchWindowSize=21)

        # 4. Deskew tilted scans using minimum-area bounding rectangle of dark ink pixels
        deskewed = self._deskew(denoised)

        # 5. Local contrast normalization (CLAHE) instead of harsh global binarization
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(deskewed)
        return enhanced

    @staticmethod
    def _deskew(gray: np.ndarray) -> np.ndarray:
        """Correct small skew angles (-15 to +15 degrees) without cropping text."""
        # Invert and threshold to find text ink regions
        _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        coords = np.column_stack(np.where(thresh > 0))
        if len(coords) < 200:
            return gray

        angle = cv2.minAreaRect(coords)[-1]
        if angle < -45:
            angle = -(90 + angle)
        else:
            angle = -angle

        # Only rotate if angle is meaningful (> 0.4 deg) and plausible (< 15 deg)
        if abs(angle) < 0.4 or abs(angle) > 15.0:
            return gray

        h, w = gray.shape[:2]
        center = (w // 2, h // 2)
        matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
        return cv2.warpAffine(
            gray,
            matrix,
            (w, h),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )
