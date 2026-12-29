"""Tests for valid/invalid invoice uploads and EasyOCR + OpenCV extraction."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image, ImageDraw, ImageFont

from apps.invoices.models import Invoice
from apps.ocr_engine.extractor import extract_invoice_data

User = get_user_model()


def _build_sample_invoice_png_bytes() -> bytes:
    """Render a clean synthetic GST invoice PNG image for OCR verification."""
    img = Image.new('RGB', (1200, 900), color='white')
    draw = ImageDraw.Draw(img)

    try:
        font = ImageFont.truetype('arial.ttf', 30)
        title_font = ImageFont.truetype('arial.ttf', 38)
    except OSError:
        font = ImageFont.load_default()
        title_font = font

    lines = [
        ('TAX INVOICE', 460, 40, title_font),
        ('Supplier Name: Apex Industrial Supplies Pvt Ltd', 70, 120, font),
        ('Supplier GSTIN: 27AABCU9603R1ZM', 70, 165, font),
        ('Buyer Name: Horizon Manufacturing Co', 70, 225, font),
        ('Buyer GSTIN: 27AADCB2230M1Z5', 70, 270, font),
        ('Invoice No: INV-2026-1042', 70, 340, font),
        ('Invoice Date: 15/11/2026', 70, 385, font),
        ('Taxable Amount: 10000.00', 70, 470, font),
        ('CGST (9%): 900.00', 70, 515, font),
        ('SGST (9%): 900.00', 70, 560, font),
        ('IGST (0%): 0.00', 70, 605, font),
        ('Total Invoice Amount: 11800.00', 70, 665, font),
    ]
    for text, x, y, fnt in lines:
        draw.text((x, y), text, fill='black', font=fnt)

    buf = BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()


def _build_sample_invoice_pdf_bytes() -> bytes:
    """Create a valid single-page PDF GST invoice using PyMuPDF."""
    import pymupdf as fitz

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    text_lines = [
        'TAX INVOICE',
        'Supplier Name: Apex Industrial Supplies Pvt Ltd',
        'Supplier GSTIN: 27AABCU9603R1ZM',
        'Buyer Name: Horizon Manufacturing Co',
        'Buyer GSTIN: 27AADCB2230M1Z2',
        'Invoice No: INV-PDF-2026-88',
        'Invoice Date: 2026-11-18',
        'Taxable Amount: 20000.00',
        'CGST: 1800.00',
        'SGST: 1800.00',
        'IGST: 0.00',
        'Total Invoice Amount: 23600.00',
    ]
    y = 60
    for line in text_lines:
        page.insert_text((50, y), line, fontsize=13)
        y += 28
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


class InvoiceUploadAndOCRTests(TestCase):
    def setUp(self):
        self.temp_media = TemporaryDirectory()
        self.user = User.objects.create_user(
            username='analyst1',
            email='analyst1@example.com',
            password='StrongPassword123!',
        )
        self.client.force_login(self.user)

    def tearDown(self):
        self.temp_media.cleanup()

    def test_valid_invoice_upload_png_and_pdf(self):
        with override_settings(MEDIA_ROOT=self.temp_media.name):
            png_file = SimpleUploadedFile('sample_invoice.png', _build_sample_invoice_png_bytes(), content_type='image/png')
            resp_png = self.client.post(reverse('invoices:upload'), {'invoice_file': png_file})
            self.assertEqual(resp_png.status_code, 302)
            self.assertEqual(Invoice.objects.filter(file_type='png').count(), 1)

            pdf_file = SimpleUploadedFile('sample_invoice.pdf', _build_sample_invoice_pdf_bytes(), content_type='application/pdf')
            resp_pdf = self.client.post(reverse('invoices:upload'), {'invoice_file': pdf_file})
            self.assertEqual(resp_pdf.status_code, 302)
            self.assertEqual(Invoice.objects.filter(file_type='pdf').count(), 1)

    def test_invalid_file_upload_rejected(self):
        with override_settings(MEDIA_ROOT=self.temp_media.name):
            # 1. Unsupported extension (.txt)
            bad_ext = SimpleUploadedFile('notes.txt', b'not an invoice', content_type='text/plain')
            resp1 = self.client.post(reverse('invoices:upload'), {'invoice_file': bad_ext})
            self.assertEqual(resp1.status_code, 200)
            self.assertContains(resp1, 'Unsupported file type')
            self.assertEqual(Invoice.objects.count(), 0)

            # 2. Fake corrupted PDF
            bad_pdf = SimpleUploadedFile('fake.pdf', b'corrupted bytes', content_type='application/pdf')
            resp2 = self.client.post(reverse('invoices:upload'), {'invoice_file': bad_pdf})
            self.assertEqual(resp2.status_code, 200)
            self.assertContains(resp2, 'Invalid PDF file header')
            self.assertEqual(Invoice.objects.count(), 0)

            # 3. Corrupted PNG
            bad_img = SimpleUploadedFile('broken.png', b'not-a-real-png', content_type='image/png')
            resp3 = self.client.post(reverse('invoices:upload'), {'invoice_file': bad_img})
            self.assertEqual(resp3.status_code, 200)
            self.assertContains(resp3, 'Corrupted or invalid image file')
            self.assertEqual(Invoice.objects.count(), 0)
    def test_successful_ocr_extraction(self):
                            png_path = Path(self.temp_media.name) / 'ocr_test_invoice.png'
                            png_path.write_bytes(_build_sample_invoice_png_bytes())

                            result = extract_invoice_data(str(png_path), 'png')
                            print("\n===== GITHUB OCR RAW TEXT =====")
                            print(result.raw_text)

                            print("\n===== GITHUB OCR EXTRACTED FIELDS =====")
                            print(result.fields)
                            self.assertTrue(len(result.raw_text) > 30)
                            self.assertEqual(result.fields.get('supplier_gstin'), '27AABCU9603R1ZM')
                            self.assertEqual(result.fields.get('buyer_gstin'), '27AADCB2230M1Z5')
                            self.assertIn('1042', result.fields.get('invoice_number', ''))
                            self.assertEqual(float(result.fields.get('taxable_amount')), 10000.0)
                            self.assertEqual(float(result.fields.get('cgst')), 900.0)
                            self.assertEqual(float(result.fields.get('sgst')), 900.0)
                            self.assertEqual(float(result.fields.get('total_amount')), 11800.0)
