"""
Modular rule-based GST validation engine.
Note: Performs local format, state-code, and tax arithmetic checks only.
Does not claim live GST portal / GSTN API verification.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import List, Tuple

from .preprocessor import parse_decimal, parse_invoice_date

# Official Indian GSTIN structure:
# 2 digits (state) + 5 letters + 4 digits + 1 letter + 1 alphanumeric (1-9/A-Z) + 'Z' + 1 check char
GSTIN_REGEX = re.compile(r'^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$')

# Valid Indian State / UT GST codes (01-38 plus 97 Other Territory and 99 Centre Jurisdiction)
VALID_STATE_CODES = {f'{i:02d}' for i in range(1, 39)} | {'97', '99'}

# Standard GST rate slabs in India (%)
STANDARD_GST_RATES = (Decimal('0'), Decimal('3'), Decimal('5'), Decimal('12'), Decimal('18'), Decimal('28'))
AMOUNT_TOLERANCE = Decimal('1.00')


@dataclass
class ValidationReport:
    status: str  # 'VALID', 'INVALID', 'REQUIRES_REVIEW'
    mandatory_fields_present: bool
    supplier_gstin_valid: bool
    buyer_gstin_valid: bool
    invoice_date_valid: bool
    tax_calculation_valid: bool
    total_amount_valid: bool
    issues: List[str] = field(default_factory=list)
    notes: str = ''


def validate_gstin(gstin: str) -> Tuple[bool, str]:
    """Validate GSTIN length, regex structure, and state code."""
    if not gstin:
        return False, 'GSTIN is missing.'
    clean = gstin.strip().upper()
    if len(clean) != 15:
        return False, f'GSTIN "{clean}" must be exactly 15 characters (got {len(clean)}).'
    if not GSTIN_REGEX.fullmatch(clean):
        return False, f'GSTIN "{clean}" does not match standard 15-character GSTIN format.'
    state_code = clean[:2]
    if state_code not in VALID_STATE_CODES:
        return False, f'GSTIN "{clean}" has invalid Indian state/UT code "{state_code}".'
    return True, ''


def validate_invoice_data(invoice) -> ValidationReport:
    """
    Validate an Invoice model instance (or object with matching attributes)
    against mandatory fields, GSTIN rules, date validity, and GST tax math.
    """
    hard_errors: List[str] = []
    review_warnings: List[str] = []

    supplier_gstin = (invoice.supplier_gstin or '').strip().upper()
    buyer_gstin = (invoice.buyer_gstin or '').strip().upper()
    invoice_number = (invoice.invoice_number or '').strip()

    inv_date = invoice.invoice_date
    if not inv_date and getattr(invoice, 'invoice_date_raw', ''):
        inv_date = parse_invoice_date(invoice.invoice_date_raw)

    taxable = parse_decimal(invoice.taxable_amount)
    cgst = parse_decimal(invoice.cgst, default=Decimal('0.00'))
    sgst = parse_decimal(invoice.sgst, default=Decimal('0.00'))
    igst = parse_decimal(invoice.igst, default=Decimal('0.00'))
    total = parse_decimal(invoice.total_amount)

    # 1. Mandatory fields check
    missing_fields = []
    if not supplier_gstin:
        missing_fields.append('Supplier GSTIN')
    if not buyer_gstin:
        missing_fields.append('Buyer GSTIN')
    if not invoice_number:
        missing_fields.append('Invoice Number')
    if not inv_date:
        missing_fields.append('Invoice Date')
    if taxable is None:
        missing_fields.append('Taxable Amount')
    if total is None:
        missing_fields.append('Total Invoice Amount')

    mandatory_ok = len(missing_fields) == 0
    if missing_fields:
        hard_errors.append(f'Missing mandatory fields: {", ".join(missing_fields)}.')

    # 2. GSTIN format & structure checks
    sup_valid, sup_err = validate_gstin(supplier_gstin)
    if supplier_gstin and not sup_valid:
        hard_errors.append(f'Supplier {sup_err}')

    buy_valid, buy_err = validate_gstin(buyer_gstin)
    if buyer_gstin and not buy_valid:
        hard_errors.append(f'Buyer {buy_err}')

    if sup_valid and buy_valid and supplier_gstin == buyer_gstin:
        review_warnings.append('Supplier GSTIN and Buyer GSTIN are identical; verify self-billing / transfer.')

    # 3. Invoice number check
    if invoice_number and len(invoice_number) < 2:
        review_warnings.append(f'Invoice number "{invoice_number}" appears unusually short.')

    # 4. Invoice date check
    date_valid = inv_date is not None
    if not date_valid and getattr(invoice, 'invoice_date_raw', ''):
        hard_errors.append(f'Invalid invoice date format: "{invoice.invoice_date_raw}".')
    elif inv_date and inv_date > date.today():
        review_warnings.append(f'Invoice date ({inv_date.isoformat()}) is in the future.')

    # 5. Taxable amount and tax calculation verification
    tax_calc_valid = True
    total_valid = True

    if taxable is not None and taxable <= Decimal('0.00'):
        hard_errors.append('Taxable amount must be greater than 0.00.')
        tax_calc_valid = False

    if any(x < Decimal('0.00') for x in (cgst, sgst, igst) if x is not None):
        hard_errors.append('Tax values (CGST, SGST, IGST) cannot be negative.')
        tax_calc_valid = False

    if (cgst > 0 or sgst > 0) and igst > 0:
        hard_errors.append('Invalid GST combination: CGST/SGST and IGST cannot both be non-zero on the same invoice.')
        tax_calc_valid = False

    # Intra-state vs Inter-state tax rule when both GSTINs are valid
    if sup_valid and buy_valid:
        same_state = supplier_gstin[:2] == buyer_gstin[:2]
        if same_state and igst > 0:
            hard_errors.append(
                f'Intra-state supply (state {supplier_gstin[:2]}) should apply CGST/SGST instead of IGST.'
            )
            tax_calc_valid = False
        elif not same_state and (cgst > 0 or sgst > 0):
            hard_errors.append(
                f'Inter-state supply ({supplier_gstin[:2]} -> {buyer_gstin[:2]}) should apply IGST instead of CGST/SGST.'
            )
            tax_calc_valid = False

    # CGST must match SGST within tolerance
    if (cgst > 0 or sgst > 0) and abs(cgst - sgst) > AMOUNT_TOLERANCE:
        hard_errors.append(f'CGST ({cgst}) and SGST ({sgst}) must be equal.')
        tax_calc_valid = False

    # Check effective GST rate slab
    total_tax = (cgst or Decimal('0')) + (sgst or Decimal('0')) + (igst or Decimal('0'))
    if taxable is not None and taxable > 0 and tax_calc_valid:
        eff_rate = (total_tax / taxable) * Decimal('100')
        if not any(abs(eff_rate - slab) <= Decimal('0.5') for slab in STANDARD_GST_RATES):
            review_warnings.append(
                f'Effective GST rate ({eff_rate:.2f}%) differs from standard GST slabs (0%, 5%, 12%, 18%, 28%).'
            )

    # 6. Total invoice amount verification
    if taxable is not None and total is not None:
        expected_total = taxable + total_tax
        if abs(expected_total - total) > AMOUNT_TOLERANCE:
            hard_errors.append(
                f'Total amount mismatch: Taxable ({taxable}) + Tax ({total_tax}) = {expected_total}, '
                f'but invoice shows {total}.'
            )
            total_valid = False
    else:
        total_valid = False

    # 7. Optional party names check (warning only)
    if not (invoice.supplier_name or '').strip() or not (invoice.buyer_name or '').strip():
        review_warnings.append('Supplier or Buyer legal name is missing; review recommended.')

    # Determine final validation status
    if hard_errors:
        status = 'INVALID'
    elif review_warnings:
        status = 'REQUIRES_REVIEW'
    else:
        status = 'VALID'

    all_issues = hard_errors + review_warnings
    notes = (
        'Local format and arithmetic GST validation completed '
        '(offline rule-based check; live GST portal verification is not enabled).'
    )

    return ValidationReport(
        status=status,
        mandatory_fields_present=mandatory_ok,
        supplier_gstin_valid=sup_valid,
        buyer_gstin_valid=buy_valid,
        invoice_date_valid=date_valid,
        tax_calculation_valid=tax_calc_valid,
        total_amount_valid=total_valid,
        issues=all_issues,
        notes=notes,
    )
