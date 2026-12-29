"""Tests for Isolation Forest ML anomaly detection module."""

from datetime import date
from decimal import Decimal
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from apps.invoices.models import AnomalyResult, Invoice
from apps.ml_anomaly.detector import analyze_invoice_anomaly, train_isolation_forest_model

User = get_user_model()


class MLAnomalyDetectionTests(TestCase):
    def setUp(self):
        self.temp_ml = TemporaryDirectory()
        self.user = User.objects.create_user(username='ml_user', password='Password123!')

    def tearDown(self):
        self.temp_ml.cleanup()

    def test_normal_invoice_low_risk(self):
        with override_settings(ML_ARTIFACTS_DIR=self.temp_ml.name):
            train_isolation_forest_model(force_retrain=True)
            normal_inv = Invoice.objects.create(
                uploaded_by=self.user,
                original_filename='normal.png',
                file_type='png',
                supplier_gstin='27AABCU9603R1ZM',
                buyer_gstin='27AADCB2230M1Z2',
                invoice_number='INV-NRM-01',
                invoice_date=date(2026, 10, 10),
                taxable_amount=Decimal('25000.00'),
                cgst=Decimal('2250.00'),
                sgst=Decimal('2250.00'),
                igst=Decimal('0.00'),
                total_amount=Decimal('29500.00'),
                is_confirmed=True,
            )
            result = analyze_invoice_anomaly(normal_inv)
            self.assertFalse(result.is_anomaly)
            self.assertEqual(result.risk_level, AnomalyResult.RISK_LOW)
            self.assertLess(result.risk_score, 65.0)

    def test_high_amount_and_abnormal_tax_flagged(self):
        with override_settings(ML_ARTIFACTS_DIR=self.temp_ml.name):
            train_isolation_forest_model(force_retrain=True)
            suspicious_inv = Invoice.objects.create(
                uploaded_by=self.user,
                original_filename='high.png',
                file_type='png',
                supplier_gstin='27AABCU9603R1ZM',
                buyer_gstin='29AADCB2230M1Z2',
                invoice_number='INV-HIGH-99',
                invoice_date=date(2026, 10, 11),
                taxable_amount=Decimal('4500000.00'),
                cgst=Decimal('0.00'),
                sgst=Decimal('0.00'),
                igst=Decimal('2700000.00'),  # 60% abnormal tax
                total_amount=Decimal('7200000.00'),
                is_confirmed=True,
            )
            result = analyze_invoice_anomaly(suspicious_inv)
            self.assertTrue(result.is_anomaly)
            self.assertEqual(result.anomaly_label, -1)
            self.assertEqual(result.risk_level, AnomalyResult.RISK_HIGH)
            self.assertGreaterEqual(result.risk_score, 65.0)
            self.assertTrue(len(result.reasons) >= 1)

    def test_repeated_supplier_buyer_transactions_flagged(self):
        with override_settings(ML_ARTIFACTS_DIR=self.temp_ml.name):
            train_isolation_forest_model(force_retrain=True)
            for idx in range(14):
                last_inv = Invoice.objects.create(
                    uploaded_by=self.user,
                    original_filename=f'rep_{idx}.png',
                    file_type='png',
                    supplier_gstin='27AABCU9603R1ZM',
                    buyer_gstin='27AADCB2230M1Z2',
                    invoice_number=f'INV-REP-{idx}',
                    invoice_date=date(2026, 10, 12),
                    taxable_amount=Decimal('49950.00'),
                    cgst=Decimal('4495.50'),
                    sgst=Decimal('4495.50'),
                    igst=Decimal('0.00'),
                    total_amount=Decimal('58941.00'),
                    is_confirmed=True,
                )
            result = analyze_invoice_anomaly(last_inv)
            self.assertTrue(result.is_anomaly)
            self.assertTrue(any('Repeated supplier-buyer' in r for r in result.reasons))
