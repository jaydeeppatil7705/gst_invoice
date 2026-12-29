"""File validation utilities for uploaded GST invoices (PDF, JPG, JPEG, PNG)."""

from io import BytesIO
from pathlib import Path

from django.conf import settings
from PIL import Image, UnidentifiedImageError


class InvoiceFileValidationError(ValueError):
    """Raised when an uploaded invoice file fails format, size, or integrity checks."""


def validate_uploaded_invoice_file(uploaded_file) -> str:
    """
    Validate file extension, size, and internal file header/integrity.
    Returns the normalized lowercase extension without leading dot (e.g., 'pdf', 'png').
    """
    if not uploaded_file:
        raise InvoiceFileValidationError('No invoice file was provided.')

    filename = getattr(uploaded_file, 'name', '') or ''
    ext = Path(filename).suffix.lower()
    allowed_exts = getattr(settings, 'ALLOWED_INVOICE_EXTENSIONS', ['.pdf', '.jpg', '.jpeg', '.png'])

    if ext not in allowed_exts:
        raise InvoiceFileValidationError(
            f'Unsupported file type "{ext or "unknown"}". Allowed formats: PDF, JPG, JPEG, PNG.'
        )

    file_size = getattr(uploaded_file, 'size', 0) or 0
    max_size = getattr(settings, 'MAX_INVOICE_FILE_SIZE', 10 * 1024 * 1024)
    if file_size <= 0:
        raise InvoiceFileValidationError('Uploaded file is empty.')
    if file_size > max_size:
        max_mb = max_size / (1024 * 1024)
        raise InvoiceFileValidationError(f'File exceeds maximum allowed size of {max_mb:.0f} MB.')

    # Read bytes once and reset pointer so Django can save the file afterwards
    raw_bytes = uploaded_file.read()
    uploaded_file.seek(0)

    if ext == '.pdf':
        if not raw_bytes.startswith(b'%PDF-'):
            raise InvoiceFileValidationError('Invalid PDF file header. Please upload a valid PDF invoice.')
        try:
            import pymupdf as fitz  # PyMuPDF

            with fitz.open(stream=raw_bytes, filetype='pdf') as doc:
                if doc.page_count == 0:
                    raise InvoiceFileValidationError('Uploaded PDF contains no pages.')
        except InvoiceFileValidationError:
            raise
        except Exception as exc:
            raise InvoiceFileValidationError(f'Corrupted or unreadable PDF file: {exc}') from exc
    else:
        try:
            with Image.open(BytesIO(raw_bytes)) as img:
                img.verify()
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise InvoiceFileValidationError(
                'Corrupted or invalid image file. Please upload a valid JPG, JPEG, or PNG invoice.'
            ) from exc

    return ext.lstrip('.')
