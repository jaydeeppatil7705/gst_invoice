"""Tests for duplicate invoice detection."""

from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.duplicate_detection.detector import detect_duplicates_for_invoice
from apps.invoices.models import DuplicateRecord, Invoice

User = get_user_model()


class DuplicateDetectionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='dup_user', password='Password123!')
        self.base_invoice = Invoice.objects.create(
            uploaded_by=self.user,
            original_filename='base.png',
            file_type='png',
            supplier_gstin='27AABCU9603R1ZM',
            buyer_gstin='27AADCB2230M1Z2',
            invoice_number='INV-2026-500',
            invoice_date=date(2026, 10, 20),
            taxable_amount=Decimal('50000.00'),
            cgst=Decimal('4500.00'),
            sgst=Decimal('4500.00'),
            igst=Decimal('0.00'),
            total_amount=Decimal('59000.00'),
            is_confirmed=True,
        )

    def test_exact_duplicate_detection(self):
        dup_inv = Invoice.objects.create(
            uploaded_by=self.user,
            original_filename='dup.png',
            file_type='png',
            supplier_gstin='27AABCU9603R1ZM',
            buyer_gstin='27AADCB2230M1Z2',
            invoice_number='INV-2026-500',
            invoice_date=date(2026, 10, 20),
            taxable_amount=Decimal('50000.00'),
            cgst=Decimal('4500.00'),
            sgst=Decimal('4500.00'),
            igst=Decimal('0.00'),
            total_amount=Decimal('59000.00'),
            is_confirmed=True,
        )
        records = detect_duplicates_for_invoice(dup_inv)
        self.assertEqual(len(records), 1)
        self.assertTrue(records[0].is_duplicate)
        self.assertEqual(records[0].match_type, DuplicateRecord.MATCH_EXACT)
        self.assertEqual(records[0].matched_invoice_id, self.base_invoice.id)
        self.assertEqual(records[0].similarity_score, 1.0)

    def test_partial_duplicate_same_supplier_and_invoice_number(self):
        partial_inv = Invoice.objects.create(
            uploaded_by=self.user,
            original_filename='partial.png',
            file_type='png',
            supplier_gstin='27AABCU9603R1ZM',
            buyer_gstin='27AADCB2230M1Z2',
            invoice_number='INV-2026-500',
            invoice_date=date(2026, 10, 21),
            total_amount=Decimal('61000.00'),
            is_confirmed=True,
        )
        records = detect_duplicates_for_invoice(partial_inv)
        self.assertTrue(records[0].is_duplicate)
        self.assertEqual(records[0].match_type, DuplicateRecord.MATCH_PARTIAL)

    def test_unique_invoice_no_duplicate(self):
        unique_inv = Invoice.objects.create(
            uploaded_by=self.user,
            original_filename='unique.png',
            file_type='png',
            supplier_gstin='27AABCU9603R1ZM',
            buyer_gstin='27AADCB2230M1Z2',
            invoice_number='INV-2026-999',
            invoice_date=date(2026, 10, 25),
            total_amount=Decimal('11800.00'),
            is_confirmed=True,
        )
        records = detect_duplicates_for_invoice(unique_inv)
        self.assertEqual(len(records), 1)
        self.assertFalse(records[0].is_duplicate)
        self.assertEqual(records[0].match_type, DuplicateRecord.MATCH_NONE)
