"""Duplicate invoice detection across GSTINs, Invoice Number, Date, and Total Amount."""

import re
from decimal import Decimal
from typing import Any, Dict, List

from apps.invoices.models import DuplicateRecord, Invoice


def _norm_inv_no(value: str) -> str:
    return re.sub(r'[^A-Z0-9]', '', (value or '').upper())


def _amounts_equal(a: Any, b: Any, tol: Decimal = Decimal('0.01')) -> bool:
    if a is None or b is None:
        return False
    return abs(Decimal(a) - Decimal(b)) <= tol


def detect_duplicates_for_invoice(invoice: Invoice) -> List[DuplicateRecord]:
    """
    Compare `invoice` against existing confirmed invoices on:
    - Supplier GSTIN
    - Buyer GSTIN
    - Invoice Number
    - Invoice Date
    - Invoice Amount (total_amount)

    Replaces any prior DuplicateRecord rows for `invoice` and returns the newly saved records.
    """
    DuplicateRecord.objects.filter(invoice=invoice).delete()

    candidates = (
        Invoice.objects.exclude(pk=invoice.pk)
        .filter(is_confirmed=True)
        .order_by('-created_at')
    )

    sup = (invoice.supplier_gstin or '').strip().upper()
    buy = (invoice.buyer_gstin or '').strip().upper()
    inv_no = _norm_inv_no(invoice.invoice_number)
    inv_date = invoice.invoice_date
    total = invoice.total_amount

    created_records: List[DuplicateRecord] = []

    for cand in candidates:
        matched_fields: List[str] = []

        if sup and sup == (cand.supplier_gstin or '').strip().upper():
            matched_fields.append('supplier_gstin')
        if buy and buy == (cand.buyer_gstin or '').strip().upper():
            matched_fields.append('buyer_gstin')
        if inv_no and inv_no == _norm_inv_no(cand.invoice_number):
            matched_fields.append('invoice_number')
        if inv_date and cand.invoice_date and inv_date == cand.invoice_date:
            matched_fields.append('invoice_date')
        if _amounts_equal(total, cand.total_amount):
            matched_fields.append('total_amount')

        score = round(len(matched_fields) / 5.0, 2)

        # Exact duplicate: all 5 comparison attributes match
        if len(matched_fields) == 5:
            match_type = DuplicateRecord.MATCH_EXACT
            warning = (
                f'Exact duplicate detected against Invoice #{cand.pk} '
                f'({cand.invoice_number or "N/A"}) on all 5 fields.'
            )
            created_records.append(
                DuplicateRecord.objects.create(
                    invoice=invoice,
                    matched_invoice=cand,
                    match_type=match_type,
                    is_duplicate=True,
                    matched_fields=matched_fields,
                    similarity_score=score,
                    warning_message=warning,
                )
            )
        # Partial / high-risk duplicate: same Supplier GSTIN + Invoice Number OR >= 4/5 matching fields
        elif (
            ('supplier_gstin' in matched_fields and 'invoice_number' in matched_fields)
            or len(matched_fields) >= 4
        ):
            match_type = DuplicateRecord.MATCH_PARTIAL
            warning = (
                f'Potential duplicate detected against Invoice #{cand.pk} '
                f'({cand.invoice_number or "N/A"}) matching: {", ".join(matched_fields)}.'
            )
            created_records.append(
                DuplicateRecord.objects.create(
                    invoice=invoice,
                    matched_invoice=cand,
                    match_type=match_type,
                    is_duplicate=True,
                    matched_fields=matched_fields,
                    similarity_score=score,
                    warning_message=warning,
                )
            )

    if not created_records:
        created_records.append(
            DuplicateRecord.objects.create(
                invoice=invoice,
                matched_invoice=None,
                match_type=DuplicateRecord.MATCH_NONE,
                is_duplicate=False,
                matched_fields=[],
                similarity_score=0.0,
                warning_message='No duplicate invoices detected.',
            )
        )

    return created_records
