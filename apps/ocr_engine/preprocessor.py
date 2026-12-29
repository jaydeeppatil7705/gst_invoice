"""OpenCV image preprocessing and PDF rendering utilities for invoice OCR."""

from typing import List, Tuple

import cv2
import numpy as np


def load_image_cv2(file_path: str) -> np.ndarray:
    """Load an image file from disk as a BGR numpy array."""
    # np.fromfile handles Unicode paths cleanly on Windows
    data = np.fromfile(file_path, dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f'Unable to decode image file: {file_path}')
    return image


def pdf_to_images_and_text(file_path: str, dpi: int = 220, max_pages: int = 3) -> Tuple[List[np.ndarray], str]:
    """
    Render up to `max_pages` of a PDF into BGR OpenCV images and extract any embedded text.
    """
    import pymupdf as fitz  # PyMuPDF

    images: List[np.ndarray] = []
    embedded_texts: List[str] = []

    with fitz.open(file_path) as doc:
        page_limit = min(doc.page_count, max_pages)
        zoom = dpi / 72.0
        matrix = fitz.Matrix(zoom, zoom)

        for idx in range(page_limit):
            page = doc.load_page(idx)
            embedded_texts.append(page.get_text('text') or '')
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            img_rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            img_bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR)
            images.append(img_bgr)

    return images, '\n'.join(t.strip() for t in embedded_texts if t.strip())


def _deskew_image(gray: np.ndarray) -> np.ndarray:
    """Correct small scan skew angles using minimum-area bounding box of foreground text."""
    inverted = cv2.bitwise_not(gray)
    _, thresh = cv2.threshold(inverted, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(thresh > 0))
    if len(coords) < 50:
        return gray

    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle

    # Ignore extreme or negligible angles to avoid rotating clean documents erroneously
    if abs(angle) < 0.5 or abs(angle) > 12.0:
        return gray

    h, w = gray.shape[:2]
    center = (w // 2, h // 2)
    rot_matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
    return cv2.warpAffine(gray, rot_matrix, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def preprocess_for_ocr(image: np.ndarray) -> np.ndarray:
    """
    Apply OpenCV preprocessing pipeline for scanned or noisy invoices:
    1. Upscale low-resolution images for clearer glyph boundaries
    2. Convert to grayscale
    3. Denoise while preserving edges
    4. Enhance local contrast via CLAHE
    5. Correct mild scan skew
    """
    h, w = image.shape[:2]
    if w < 1200:
        scale = min(2.0, 1400.0 / max(w, 1))
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    elif w > 2600:
        scale = 2200.0 / w
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    if len(image.shape) == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    else:
        gray = image.copy()

    # Bilateral filter reduces scanner grain without blurring text edges
    denoised = cv2.bilateralFilter(gray, d=5, sigmaColor=50, sigmaSpace=50)

    # Adaptive contrast enhancement for uneven lighting
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(denoised)

    # Mild deskewing for tilted scans
    deskewed = _deskew_image(enhanced)
    return deskewed
