"""End-to-end tests for Authentication, Dashboard pages, Editable Review flow, and DRF APIs."""

from decimal import Decimal
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.invoices.models import Invoice

from .test_upload_and_ocr import _build_sample_invoice_pdf_bytes

User = get_user_model()


class ViewsAndAPITests(TestCase):
    def setUp(self):
        self.temp_media = TemporaryDirectory()
        self.temp_ml = TemporaryDirectory()

    def tearDown(self):
        self.temp_media.cleanup()
        self.temp_ml.cleanup()

    def test_registration_login_and_dashboard_pages(self):
        # Register a new user
        reg_resp = self.client.post(
            reverse('accounts:register'),
            {
                'username': 'new_auditor',
                'email': 'auditor@example.com',
                'organization': 'Audit Co',
                'password1': 'ComplexPass123!',
                'password2': 'ComplexPass123!',
            },
        )
        self.assertEqual(reg_resp.status_code, 302)

        # Verify all required UI pages render HTTP 200
        for url_name in (
            'dashboard:index',
            'invoices:upload',
            'dashboard:validations',
            'dashboard:duplicates',
            'dashboard:anomalies',
        ):
            resp = self.client.get(reverse(url_name))
            self.assertEqual(resp.status_code, 200, f'Failed loading {url_name}')

    def test_upload_review_confirm_detail_and_api_flow(self):
        user = User.objects.create_user(username='flow_user', password='Password123!')
        self.client.force_login(user)

        with override_settings(MEDIA_ROOT=self.temp_media.name, ML_ARTIFACTS_DIR=self.temp_ml.name):
            pdf_file = SimpleUploadedFile(
                'digital_gst.pdf',
                _build_sample_invoice_pdf_bytes(),
                content_type='application/pdf',
            )
            upload_resp = self.client.post(reverse('invoices:upload'), {'invoice_file': pdf_file})
            self.assertEqual(upload_resp.status_code, 302)

            inv = Invoice.objects.get(uploaded_by=user)
            self.assertFalse(inv.is_confirmed)

            # Open editable review page
            review_get = self.client.get(reverse('invoices:review', args=[inv.pk]))
            self.assertEqual(review_get.status_code, 200)

            # Submit corrected/confirmed form
            review_post = self.client.post(
                reverse('invoices:review', args=[inv.pk]),
                {
                    'supplier_gstin': '27AABCU9603R1ZM',
                    'buyer_gstin': '27AADCB2230M1Z2',
                    'invoice_number': 'INV-PDF-2026-88',
                    'invoice_date': '2026-11-18',
                    'supplier_name': 'Apex Industrial Supplies Pvt Ltd',
                    'buyer_name': 'Horizon Manufacturing Co',
                    'taxable_amount': '20000.00',
                    'cgst': '1800.00',
                    'sgst': '1800.00',
                    'igst': '0.00',
                    'total_amount': '23600.00',
                },
            )
            self.assertEqual(review_post.status_code, 302)

            inv.refresh_from_db()
            self.assertTrue(inv.is_confirmed)
            self.assertEqual(inv.total_amount, Decimal('23600.00'))
            self.assertEqual(inv.validation.status, 'VALID')
            self.assertFalse(inv.anomaly_result.is_anomaly)

            # Detail page & DRF API endpoints
            detail_resp = self.client.get(reverse('invoices:detail', args=[inv.pk]))
            self.assertEqual(detail_resp.status_code, 200)

            stats_resp = self.client.get(reverse('invoices:api_stats'))
            self.assertEqual(stats_resp.status_code, 200)
            self.assertEqual(stats_resp.json()['total_invoices'], 1)
            self.assertEqual(stats_resp.json()['valid_invoices'], 1)
