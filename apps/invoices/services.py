"""
Service layer orchestrating Invoice Upload -> OCR -> Preprocessing -> GST Validation
-> Duplicate Detection -> ML Anomaly Screening.
Keeps business logic cleanly decoupled from Django views.
"""

from typing import Dict, Tuple

from django.db import transaction

from apps.duplicate_detection.detector import detect_duplicates_for_invoice
from apps.gst_validation.engine import validate_invoice_data
from apps.gst_validation.preprocessor import preprocess_invoice_payload
from apps.ml_anomaly.detector import analyze_invoice_anomaly
from apps.ocr_engine.extractor import extract_invoice_data
from apps.ocr_engine.validators import validate_uploaded_invoice_file

from .models import AnomalyResult, DuplicateRecord, Invoice, InvoiceValidation


def process_uploaded_invoice(user, uploaded_file) -> Invoice:
    """
    Validate file, save initial Invoice record, run OpenCV+EasyOCR extraction,
    and populate normalized initial fields (pending user review).
    """
    file_ext = validate_uploaded_invoice_file(uploaded_file)

    invoice = Invoice.objects.create(
        uploaded_by=user,
        file=uploaded_file,
        original_filename=getattr(uploaded_file, 'name', 'invoice'),
        file_type=file_ext,
        file_size=getattr(uploaded_file, 'size', 0) or 0,
        is_confirmed=False,
    )

    try:
        ocr_result = extract_invoice_data(invoice.file.path, invoice.file_type)
        normalized = preprocess_invoice_payload(ocr_result.fields)

        invoice.raw_ocr_text = ocr_result.raw_text
        invoice.ocr_confidence = ocr_result.confidence
        invoice.supplier_gstin = normalized['supplier_gstin']
        invoice.buyer_gstin = normalized['buyer_gstin']
        invoice.invoice_number = normalized['invoice_number']
        invoice.invoice_date = normalized['invoice_date']
        invoice.invoice_date_raw = normalized['invoice_date_raw']
        invoice.supplier_name = normalized['supplier_name']
        invoice.buyer_name = normalized['buyer_name']
        invoice.taxable_amount = normalized['taxable_amount']
        invoice.cgst = normalized['cgst']
        invoice.sgst = normalized['sgst']
        invoice.igst = normalized['igst']
        invoice.total_amount = normalized['total_amount']
        invoice.save()
    except Exception as exc:
        # Keep the uploaded file record and surface diagnostic message in raw_ocr_text
        invoice.raw_ocr_text = f'OCR processing encountered an error: {exc}'
        invoice.ocr_confidence = 0.0
        invoice.save(update_fields=['raw_ocr_text', 'ocr_confidence', 'updated_at'])

    return invoice


@transaction.atomic
def confirm_and_analyze_invoice(
    invoice: Invoice,
    submitted_data: Dict,
) -> Tuple[InvoiceValidation, list, AnomalyResult]:
    """
    Save user-verified invoice fields and execute:
    1. GST Validation Engine
    2. Duplicate Invoice Detection
    3. Isolation Forest Anomaly Detection
    """
    normalized = preprocess_invoice_payload(submitted_data)

    invoice.supplier_gstin = normalized['supplier_gstin']
    invoice.buyer_gstin = normalized['buyer_gstin']
    invoice.invoice_number = normalized['invoice_number']
    invoice.invoice_date = normalized['invoice_date']
    invoice.invoice_date_raw = normalized['invoice_date_raw']
    invoice.supplier_name = normalized['supplier_name']
    invoice.buyer_name = normalized['buyer_name']
    invoice.taxable_amount = normalized['taxable_amount']
    invoice.cgst = normalized['cgst']
    invoice.sgst = normalized['sgst']
    invoice.igst = normalized['igst']
    invoice.total_amount = normalized['total_amount']
    invoice.is_confirmed = True
    invoice.save()

    # Phase 3: GST Validation
    report = validate_invoice_data(invoice)
    validation_obj, _ = InvoiceValidation.objects.update_or_create(
        invoice=invoice,
        defaults={
            'status': report.status,
            'mandatory_fields_present': report.mandatory_fields_present,
            'supplier_gstin_valid': report.supplier_gstin_valid,
            'buyer_gstin_valid': report.buyer_gstin_valid,
            'invoice_date_valid': report.invoice_date_valid,
            'tax_calculation_valid': report.tax_calculation_valid,
            'total_amount_valid': report.total_amount_valid,
            'issues': report.issues,
            'notes': report.notes,
        },
    )

    # Phase 4: Duplicate Detection
    duplicate_records = detect_duplicates_for_invoice(invoice)

    # Phase 5: ML Anomaly Detection (Isolation Forest)
    anomaly_result = analyze_invoice_anomaly(invoice)

    return validation_obj, duplicate_records, anomaly_result
