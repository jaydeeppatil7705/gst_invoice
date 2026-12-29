"""Tests for local rule-based GST validation engine."""

from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.gst_validation.engine import validate_invoice_data
from apps.invoices.models import Invoice, InvoiceValidation

User = get_user_model()


class GSTValidationEngineTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='val_user', password='Password123!')

    def _make_invoice(self, **overrides) -> Invoice:
        defaults = {
            'uploaded_by': self.user,
            'original_filename': 'test.png',
            'file_type': 'png',
            'supplier_gstin': '27AABCU9603R1ZM',
            'buyer_gstin': '27AADCB2230M1Z2',
            'invoice_number': 'INV-1001',
            'invoice_date': date(2026, 10, 15),
            'supplier_name': 'Supplier Pvt Ltd',
            'buyer_name': 'Buyer Corp',
            'taxable_amount': Decimal('10000.00'),
            'cgst': Decimal('900.00'),
            'sgst': Decimal('900.00'),
            'igst': Decimal('0.00'),
            'total_amount': Decimal('11800.00'),
        }
        defaults.update(overrides)
        return Invoice(**defaults)

    def test_valid_intra_state_invoice(self):
        inv = self._make_invoice()
        report = validate_invoice_data(inv)
        self.assertEqual(report.status, InvoiceValidation.STATUS_VALID)
        self.assertTrue(report.mandatory_fields_present)
        self.assertTrue(report.supplier_gstin_valid)
        self.assertTrue(report.buyer_gstin_valid)
        self.assertTrue(report.tax_calculation_valid)
        self.assertTrue(report.total_amount_valid)

    def test_valid_inter_state_invoice(self):
        inv = self._make_invoice(
            supplier_gstin='27AABCU9603R1ZM',
            buyer_gstin='29AADCB2230M1Z2',
            cgst=Decimal('0.00'),
            sgst=Decimal('0.00'),
            igst=Decimal('1800.00'),
        )
        report = validate_invoice_data(inv)
        self.assertEqual(report.status, InvoiceValidation.STATUS_VALID)

    def test_missing_gstin(self):
        inv = self._make_invoice(supplier_gstin='')
        report = validate_invoice_data(inv)
        self.assertEqual(report.status, InvoiceValidation.STATUS_INVALID)
        self.assertFalse(report.mandatory_fields_present)
        self.assertFalse(report.supplier_gstin_valid)
        self.assertTrue(any('Supplier GSTIN' in msg for msg in report.issues))

    def test_invalid_gstin_format(self):
        inv = self._make_invoice(buyer_gstin='INVALID12345')
        report = validate_invoice_data(inv)
        self.assertEqual(report.status, InvoiceValidation.STATUS_INVALID)
        self.assertFalse(report.buyer_gstin_valid)
        self.assertTrue(any('GSTIN' in msg for msg in report.issues))

    def test_incorrect_gst_calculation(self):
        # 1. Total mismatch
        inv_total_err = self._make_invoice(total_amount=Decimal('12500.00'))
        report1 = validate_invoice_data(inv_total_err)
        self.assertEqual(report1.status, InvoiceValidation.STATUS_INVALID)
        self.assertFalse(report1.total_amount_valid)

        # 2. CGST != SGST
        inv_asymmetric = self._make_invoice(cgst=Decimal('1200.00'), sgst=Decimal('600.00'))
        report2 = validate_invoice_data(inv_asymmetric)
        self.assertEqual(report2.status, InvoiceValidation.STATUS_INVALID)
        self.assertFalse(report2.tax_calculation_valid)

        # 3. IGST charged for same-state transaction
        inv_igst_same_state = self._make_invoice(
            cgst=Decimal('0.00'),
            sgst=Decimal('0.00'),
            igst=Decimal('1800.00'),
        )
        report3 = validate_invoice_data(inv_igst_same_state)
        self.assertEqual(report3.status, InvoiceValidation.STATUS_INVALID)
        self.assertFalse(report3.tax_calculation_valid)

    def test_non_standard_gst_rate_requires_review(self):
        # 22% effective rate with valid arithmetic -> REQUIRES_REVIEW
        inv = self._make_invoice(
            taxable_amount=Decimal('10000.00'),
            cgst=Decimal('1100.00'),
            sgst=Decimal('1100.00'),
            igst=Decimal('0.00'),
            total_amount=Decimal('12200.00'),
        )
        report = validate_invoice_data(inv)
        self.assertEqual(report.status, InvoiceValidation.STATUS_REQUIRES_REVIEW)
