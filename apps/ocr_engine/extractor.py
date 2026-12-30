"""EasyOCR extraction and GST invoice field parsing module."""

import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from django.conf import settings

from .preprocessor import load_image_cv2, pdf_to_images_and_text, preprocess_for_ocr

_READER_LOCK = threading.Lock()
_READER_INSTANCE = None


@dataclass
class OCRExtractionResult:
    raw_text: str
    confidence: float
    fields: Dict[str, Any] = field(default_factory=dict)


def get_easyocr_reader():
    """Return a thread-safe singleton EasyOCR Reader instance."""
    global _READER_INSTANCE
    if _READER_INSTANCE is None:
        with _READER_LOCK:
            if _READER_INSTANCE is None:
                import easyocr

                langs = getattr(settings, 'EASYOCR_LANGUAGES', ['en'])
                gpu = getattr(settings, 'EASYOCR_GPU', False)
                model_dir = Path(
                    getattr(settings, 'EASYOCR_MODEL_DIR', settings.BASE_DIR / 'ml_artifacts' / 'easyocr_models')
                )
                model_dir.mkdir(parents=True, exist_ok=True)
                _READER_INSTANCE = easyocr.Reader(
                    langs,
                    gpu=gpu,
                    model_storage_directory=str(model_dir),
                    user_network_directory=str(model_dir),
                    verbose=False,
                )
    return _READER_INSTANCE


def _group_boxes_into_lines(ocr_results: List[Tuple[Any, str, float]], y_tolerance: float = 16.0) -> Tuple[str, float]:
    """
    Sort EasyOCR bounding boxes top-to-bottom and group boxes on the same visual row
    left-to-right so label-value pairs stay together on the same line.
    """
    if not ocr_results:
        return '', 0.0

    items = []
    confidences = []
    for bbox, text, conf in ocr_results:
        clean = (text or '').strip()
        if not clean:
            continue
        ys = [pt[1] for pt in bbox]
        xs = [pt[0] for pt in bbox]
        y_mid = sum(ys) / len(ys)
        x_min = min(xs)
        items.append((y_mid, x_min, clean))
        confidences.append(float(conf))

    if not items:
        return '', 0.0

    items.sort(key=lambda item: (item[0], item[1]))

    lines: List[List[Tuple[float, str]]] = []
    current_y: Optional[float] = None

    for y_mid, x_min, text in items:
        if current_y is None or abs(y_mid - current_y) > y_tolerance:
            lines.append([(x_min, text)])
            current_y = y_mid
        else:
            lines[-1].append((x_min, text))

    rendered_lines = []
    for line in lines:
        line.sort(key=lambda pair: pair[0])
        rendered_lines.append(' '.join(pair[1] for pair in line))

    avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
    return '\n'.join(rendered_lines), round(avg_conf * 100.0, 2)


# Regexes for GST invoice parsing
GSTIN_PATTERN = re.compile(r'\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b')
GSTIN_LOOSE_PATTERN = re.compile(r'\b([0-9O]{2}[A-Z0-9]{10}[0-9A-Z]Z[0-9A-Z])\b', re.IGNORECASE)

DATE_PATTERN = re.compile(
    r'\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2}|'
    r'\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[\s,]+\d{2,4})\b',
    re.IGNORECASE,
)

AMOUNT_PATTERN = re.compile(r'(?:Rs\.?|INR|₹)?\s*([0-9]{1,3}(?:,[0-9]{2,3})+(?:\.[0-9]{1,2})?|[0-9]+(?:\.[0-9]{1,2})?)')


def _normalize_ocr_gstin(candidate: str) -> str:
    """Fix common OCR character confusions in a 15-character GSTIN string."""
    s = re.sub(r'[^A-Z0-9]', '', candidate.upper())
    if len(s) != 15:
        return s
    # Positions 0-1 (state digits), 7-10 (PAN digits) should be digits
    chars = list(s)
    digit_fix = {'O': '0', 'Q': '0', 'D': '0', 'I': '1', 'L': '1', 'Z': '2', 'S': '5', 'B': '8'}
    for idx in (0, 1, 7, 8, 9, 10):
        if idx == 8 and chars[idx] == 'B':
            chars[idx] = '6'
        elif chars[idx] in digit_fix:
            chars[idx] = digit_fix[chars[idx]]
    # Position 12 is entity registration number (almost always 1-9; OCR commonly misreads '1' as 'I'/'L')
    if chars[12] in ('I', 'L'):
        chars[12] = '1'
    if chars[13] in ('2',):
        chars[13] = 'Z'
    # Position 13 is always 'Z'
    if chars[14] in ('S',):
        chars[14] = '5'
    return ''.join(chars)


def _extract_last_amount(line: str) -> Optional[str]:
    """Extract the rightmost currency amount and correct common OCR digit errors."""
    amount_pattern = re.compile(
        r'(?<![A-Z0-9])([0-9OQDI,]+(?:\.[0-9OQDI]+)?)(?![A-Z0-9])',
        re.IGNORECASE,
    )

    matches = amount_pattern.findall(line)
    valid = []

    for match in matches:
        cleaned = match.replace(',', '').upper()
        digit_fix = {
            'O': '0',
            'Q': '0',
            'D': '0',
            'I': '1',
        }

        cleaned = ''.join(digit_fix.get(ch, ch) for ch in cleaned)

        try:
            float(cleaned)
            valid.append(cleaned)
        except ValueError:
            continue

    return valid[-1] if valid else None


def parse_gst_invoice_fields(raw_text: str) -> Dict[str, Any]:
    """Parse key GST invoice fields from OCR text using label proximity and structured patterns."""
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    joined = '\n'.join(lines)

    fields: Dict[str, Any] = {
        'supplier_gstin': '',
        'buyer_gstin': '',
        'invoice_number': '',
        'invoice_date_raw': '',
        'supplier_name': '',
        'buyer_name': '',
        'taxable_amount': None,
        'cgst': None,
        'sgst': None,
        'igst': None,
        'total_amount': None,
    }

    # 1. Extract GSTINs with context labels first, then fallback to positional GSTINs
    all_gstins: List[str] = []
    for match in GSTIN_PATTERN.findall(joined.upper()):
        if match not in all_gstins:
            all_gstins.append(match)
    if len(all_gstins) < 2:
        for match in GSTIN_LOOSE_PATTERN.findall(joined.upper()):
            norm = _normalize_ocr_gstin(match)
            if GSTIN_PATTERN.fullmatch(norm) and norm not in all_gstins:
                all_gstins.append(norm)

    for ln in lines:
        upper = ln.upper()
        gstin_text = re.sub(r'(?<=\d)\s+(?=[A-Z0-9])', '', upper)
        m = GSTIN_PATTERN.search(gstin_text) or GSTIN_LOOSE_PATTERN.search(gstin_text)
        if not m:
            continue
        gstin_val = _normalize_ocr_gstin(m.group(1))
        if any(k in upper for k in ('SUPPLIER', 'SELLER', 'VENDOR', 'FROM')):
            if not fields['supplier_gstin']:
                fields['supplier_gstin'] = gstin_val
        elif any(k in upper for k in ('BUYER', 'RECIPIENT', 'BILL TO', 'BILLED TO', 'CUSTOMER', 'CONSIGNEE')):
            if not fields['buyer_gstin']:
                fields['buyer_gstin'] = gstin_val

    if not fields['supplier_gstin'] and all_gstins:
        fields['supplier_gstin'] = all_gstins[0]
    if not fields['buyer_gstin'] and len(all_gstins) > 1:
        for g in all_gstins:
            if g != fields['supplier_gstin']:
                fields['buyer_gstin'] = g
                break

    # 2. Line-by-line label matching for invoice number, date, names, and tax amounts
    for idx, ln in enumerate(lines):
        lower = ln.lower()

        # Invoice number
        if not fields['invoice_number']:
            inv_match = re.search(
               r'(?:invo[il]ce\s*(?:no\.?|na\.?|number|#)|inv\s*(?:no\.?|na\.?|#)|bill\s*(?:no\.?|na\.?|number))\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-/]{1,30})',
                ln,
                re.IGNORECASE,
            )
            if inv_match:
                candidate = inv_match.group(1).strip(' .:-')
                if candidate.lower() not in ('date', 'amount', 'gstin', 'tax'):
                    fields['invoice_number'] = candidate

        # Invoice date
        if not fields['invoice_date_raw']:
            if any(k in lower for k in ('invoice date', 'inv date', 'dated', 'date')):
                dm = DATE_PATTERN.search(ln)
                if dm:
                    fields['invoice_date_raw'] = dm.group(1).strip()

        # Supplier name
        if not fields['supplier_name']:
            sup_match = re.search(
                r'(?:supplier\s*name|seller\s*name|vendor\s*name|supplier|seller)\s*[:\-]\s*(.+)$',
                ln,
                re.IGNORECASE,
            )
            if sup_match and 'gstin' not in sup_match.group(1).lower():
                fields['supplier_name'] = sup_match.group(1).strip(' .:-')[:255]

        # Buyer name
        if not fields['buyer_name']:
            buy_match = re.search(
                r'(?:buyer\s*name|recipient\s*name|bill\s*to|billed\s*to|customer\s*name|buyer)\s*[:\-]\s*(.+)$',
                ln,
                re.IGNORECASE,
            )
            if buy_match and 'gstin' not in buy_match.group(1).lower():
                fields['buyer_name'] = buy_match.group(1).strip(' .:-')[:255]

        # Amounts (order matters: check specific labels before generic 'total')
        if fields['taxable_amount'] is None and any(
            k in lower for k in ('taxable amount', 'taxable value', 'sub total', 'subtotal', 'base amount')
        ):
            amt = _extract_last_amount(ln)
            if amt is not None:
                fields['taxable_amount'] = amt

        if fields['cgst'] is None and 'cgst' in lower:
            amt = _extract_last_amount(ln)
            if amt is not None:
                fields['cgst'] = amt

        if fields['sgst'] is None and 'sgst' in lower:
            amt = _extract_last_amount(ln)
            if amt is not None:
                fields['sgst'] = amt

        if fields['igst'] is None and 'igst' in lower:
            amt = _extract_last_amount(ln)
            if amt is not None:
                fields['igst'] = amt

        if any(
            k in lower
                for k in (
                    'total invoice amount',
                    'total involce amount',
                    'grand total',
                    'invoice total',
                    'total amount',
                    'net payable',
                )
        ):
            amt = _extract_last_amount(ln)
            if amt is not None:
                fields['total_amount'] = amt

    # Fallback for invoice date if no "date" label appeared near the date
    if not fields['invoice_date_raw']:
        dm = DATE_PATTERN.search(joined)
        if dm:
            fields['invoice_date_raw'] = dm.group(1).strip()

    # Fallback for generic "Total:" line if total_amount still None
    if fields['total_amount'] is None:
        for ln in reversed(lines):
            if re.search(r'\btotal\b', ln, re.IGNORECASE) and 'sub' not in ln.lower() and 'taxable' not in ln.lower():
                amt = _extract_last_amount(ln)
                if amt is not None:
                    fields['total_amount'] = amt
                    break
                    # Fallback: recover total when OCR misses the taxable amount
    # and detects only the combined tax amount.
    if (
        fields['total_amount'] is not None
        and fields['taxable_amount'] is not None
        and fields['cgst'] is not None
        and fields['sgst'] is not None
        and fields['igst'] is not None
    ):
        taxable = float(fields['taxable_amount'])
        cgst = float(fields['cgst'])
        sgst = float(fields['sgst'])
        igst = float(fields['igst'])
        detected_total = float(fields['total_amount'])

        tax_total = cgst + sgst + igst

        if (
            taxable > 0
            and detected_total < taxable
            and abs(detected_total - tax_total) < 0.01
        ):
            fields['total_amount'] = f"{taxable + tax_total:.2f}"

    return fields


def extract_invoice_data(file_path: str, file_type: str) -> OCRExtractionResult:
    """
    Run OpenCV preprocessing + EasyOCR extraction on an uploaded PDF or image invoice.
    For digital PDFs with selectable text, uses embedded text directly; for scanned PDFs and images,
    applies OpenCV preprocessing and EasyOCR.
    """
    all_lines: List[str] = []
    confidences: List[float] = []
    embedded_text = ''

    if file_type.lower() == 'pdf':
        page_images, embedded_text = pdf_to_images_and_text(file_path)
        if embedded_text and len(embedded_text.strip()) >= 80:
            # Digital PDF with selectable text: use fast extracted text directly
            avg_conf = 98.0
            ocr_text = embedded_text.strip()
        else:
            # Scanned PDF: run OpenCV preprocessing + EasyOCR on rendered pages
            reader = get_easyocr_reader()
            for img in page_images:
                processed = preprocess_for_ocr(img)
                ocr_out = reader.readtext(processed, detail=1, paragraph=False)
                page_text, page_conf = _group_boxes_into_lines(ocr_out)
                if page_text:
                    all_lines.append(page_text)
                    confidences.append(page_conf)
            ocr_text = '\n'.join(all_lines).strip()
            avg_conf = round(sum(confidences) / len(confidences), 2) if confidences else 0.0
    else:
        reader = get_easyocr_reader()
        img = load_image_cv2(file_path)
        processed = preprocess_for_ocr(img)
        ocr_out = reader.readtext(processed, detail=1, paragraph=False)
        page_text, page_conf = _group_boxes_into_lines(ocr_out)
        if page_text:
            all_lines.append(page_text)
            confidences.append(page_conf)
        ocr_text = '\n'.join(all_lines).strip()
        avg_conf = round(sum(confidences) / len(confidences), 2) if confidences else 0.0

    parsing_source = embedded_text if (embedded_text and len(embedded_text.strip()) >= 80) else ocr_text
    combined_raw = ocr_text if ocr_text else embedded_text

    parsed_fields = parse_gst_invoice_fields(parsing_source)
    return OCRExtractionResult(
        raw_text=combined_raw,
        confidence=avg_conf,
        fields=parsed_fields,
    )
