"""Data preprocessing utilities to normalize OCR-extracted invoice fields before validation."""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Optional

DATE_FORMATS = (
    '%Y-%m-%d',
    '%d/%m/%Y',
    '%d-%m-%Y',
    '%d.%m.%Y',
    '%d/%m/%y',
    '%d-%m-%y',
    '%d %b %Y',
    '%d %B %Y',
    '%d %b, %Y',
    '%d %B, %Y',
)


def normalize_gstin(value: Any) -> str:
    """Clean whitespace/hyphens and uppercase a GSTIN candidate."""
    if not value:
        return ''
    return re.sub(r'[^A-Z0-9]', '', str(value).upper().strip())[:15]


def normalize_text(value: Any, max_len: int = 255) -> str:
    """Collapse repeated whitespace and strip control characters."""
    if not value:
        return ''
    cleaned = re.sub(r'\s+', ' ', str(value)).strip()
    return cleaned[:max_len]


def parse_decimal(value: Any, default: Optional[Decimal] = None) -> Optional[Decimal]:
    """Parse currency string or numeric value into a 2-decimal-place Decimal."""
    if value is None or value == '':
        return default
    if isinstance(value, Decimal):
        return value.quantize(Decimal('0.01'))
    cleaned = re.sub(r'[,₹\s]|(?:Rs\.?|INR)', '', str(value), flags=re.IGNORECASE).strip()
    if not cleaned:
        return default
    try:
        return Decimal(cleaned).quantize(Decimal('0.01'))
    except (InvalidOperation, ValueError):
        return default


def parse_invoice_date(value: Any) -> Optional[date]:
    """Parse a date object or raw date string into a Python `date`."""
    if not value:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raw = normalize_text(value, max_len=64)
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def preprocess_invoice_payload(raw_data: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize all 11 GST invoice fields into clean canonical types."""
    date_raw = normalize_text(raw_data.get('invoice_date_raw') or raw_data.get('invoice_date') or '', max_len=64)
    parsed_date = parse_invoice_date(raw_data.get('invoice_date')) or parse_invoice_date(date_raw)

    return {
        'supplier_gstin': normalize_gstin(raw_data.get('supplier_gstin')),
        'buyer_gstin': normalize_gstin(raw_data.get('buyer_gstin')),
        'invoice_number': normalize_text(raw_data.get('invoice_number'), max_len=64).upper(),
        'invoice_date': parsed_date,
        'invoice_date_raw': date_raw,
        'supplier_name': normalize_text(raw_data.get('supplier_name'), max_len=255),
        'buyer_name': normalize_text(raw_data.get('buyer_name'), max_len=255),
        'taxable_amount': parse_decimal(raw_data.get('taxable_amount')),
        'cgst': parse_decimal(raw_data.get('cgst'), default=Decimal('0.00')),
        'sgst': parse_decimal(raw_data.get('sgst'), default=Decimal('0.00')),
        'igst': parse_decimal(raw_data.get('igst'), default=Decimal('0.00')),
        'total_amount': parse_decimal(raw_data.get('total_amount')),
    }
