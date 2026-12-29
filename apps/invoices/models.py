from django.conf import settings
from django.db import models


class Invoice(models.Model):
    """Stores uploaded GST invoice files along with OCR-extracted and user-verified fields."""

    FILE_TYPE_CHOICES = [
        ('pdf', 'PDF'),
        ('jpg', 'JPG'),
        ('jpeg', 'JPEG'),
        ('png', 'PNG'),
    ]

    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='invoices',
    )
    file = models.FileField(upload_to='invoices/%Y/%m/')
    original_filename = models.CharField(max_length=255)
    file_type = models.CharField(max_length=10, choices=FILE_TYPE_CHOICES)
    file_size = models.PositiveIntegerField(default=0)

    # OCR metadata
    raw_ocr_text = models.TextField(blank=True, default='')
    ocr_confidence = models.FloatField(null=True, blank=True)

    # Extracted / user-corrected GST invoice fields
    supplier_gstin = models.CharField(max_length=15, blank=True, default='', db_index=True)
    buyer_gstin = models.CharField(max_length=15, blank=True, default='', db_index=True)
    invoice_number = models.CharField(max_length=64, blank=True, default='', db_index=True)
    invoice_date = models.DateField(null=True, blank=True, db_index=True)
    invoice_date_raw = models.CharField(max_length=64, blank=True, default='')
    supplier_name = models.CharField(max_length=255, blank=True, default='')
    buyer_name = models.CharField(max_length=255, blank=True, default='')

    taxable_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    cgst = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    sgst = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    igst = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)

    is_confirmed = models.BooleanField(
        default=False,
        help_text='True once the user reviews and saves OCR-extracted values.',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'invoices'
        ordering = ['-created_at']

    def __str__(self) -> str:
        inv_no = self.invoice_number or f'#{self.pk}'
        return f'Invoice {inv_no} ({self.supplier_gstin or "Unknown Supplier"})'

    @property
    def total_tax(self):
        cgst = self.cgst or 0
        sgst = self.sgst or 0
        igst = self.igst or 0
        return cgst + sgst + igst


class InvoiceValidation(models.Model):
    """Rule-based local GST validation outcome for an Invoice."""

    STATUS_VALID = 'VALID'
    STATUS_INVALID = 'INVALID'
    STATUS_REQUIRES_REVIEW = 'REQUIRES_REVIEW'

    STATUS_CHOICES = [
        (STATUS_VALID, 'Valid'),
        (STATUS_INVALID, 'Invalid'),
        (STATUS_REQUIRES_REVIEW, 'Requires Review'),
    ]

    invoice = models.OneToOneField(
        Invoice,
        on_delete=models.CASCADE,
        related_name='validation',
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_REQUIRES_REVIEW,
        db_index=True,
    )
    mandatory_fields_present = models.BooleanField(default=False)
    supplier_gstin_valid = models.BooleanField(default=False)
    buyer_gstin_valid = models.BooleanField(default=False)
    invoice_date_valid = models.BooleanField(default=False)
    tax_calculation_valid = models.BooleanField(default=False)
    total_amount_valid = models.BooleanField(default=False)

    issues = models.JSONField(default=list, blank=True)
    notes = models.TextField(blank=True, default='')
    validated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'invoice_validations'
        ordering = ['-validated_at']

    def __str__(self) -> str:
        return f'Validation({self.invoice_id}): {self.status}'


class DuplicateRecord(models.Model):
    """Tracks potential duplicate invoice matches against existing confirmed invoices."""

    MATCH_NONE = 'NONE'
    MATCH_EXACT = 'EXACT'
    MATCH_PARTIAL = 'PARTIAL'

    MATCH_TYPE_CHOICES = [
        (MATCH_NONE, 'No Duplicate'),
        (MATCH_EXACT, 'Exact Duplicate'),
        (MATCH_PARTIAL, 'Partial Match'),
    ]

    invoice = models.ForeignKey(
        Invoice,
        on_delete=models.CASCADE,
        related_name='duplicate_records',
    )
    matched_invoice = models.ForeignKey(
        Invoice,
        on_delete=models.CASCADE,
        related_name='matched_by_duplicates',
        null=True,
        blank=True,
    )
    match_type = models.CharField(
        max_length=16,
        choices=MATCH_TYPE_CHOICES,
        default=MATCH_NONE,
        db_index=True,
    )
    is_duplicate = models.BooleanField(default=False, db_index=True)
    matched_fields = models.JSONField(default=list, blank=True)
    similarity_score = models.FloatField(default=0.0)
    warning_message = models.TextField(blank=True, default='')
    detected_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'duplicate_records'
        ordering = ['-detected_at']

    def __str__(self) -> str:
        return f'DuplicateRecord(inv={self.invoice_id}, match={self.matched_invoice_id}, type={self.match_type})'


class AnomalyResult(models.Model):
    """Stores Isolation Forest anomaly detection scores (requires human review, not confirmed fraud)."""

    RISK_LOW = 'LOW'
    RISK_MEDIUM = 'MEDIUM'
    RISK_HIGH = 'HIGH'

    RISK_LEVEL_CHOICES = [
        (RISK_LOW, 'Low'),
        (RISK_MEDIUM, 'Medium'),
        (RISK_HIGH, 'High'),
    ]

    invoice = models.OneToOneField(
        Invoice,
        on_delete=models.CASCADE,
        related_name='anomaly_result',
    )
    is_anomaly = models.BooleanField(default=False, db_index=True)
    anomaly_label = models.IntegerField(default=1, help_text='1 = Normal, -1 = Potential Anomaly')
    anomaly_score = models.FloatField(
        default=0.0,
        help_text='Isolation Forest decision_function score (lower indicates stronger anomaly).',
    )
    risk_score = models.FloatField(
        default=0.0,
        help_text='Normalized 0-100 indicator for review prioritization.',
    )
    risk_level = models.CharField(max_length=10, choices=RISK_LEVEL_CHOICES, default=RISK_LOW)
    reasons = models.JSONField(default=list, blank=True)
    feature_snapshot = models.JSONField(default=dict, blank=True)
    model_version = models.CharField(max_length=64, default='IsolationForest-v1')
    analyzed_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'anomaly_results'
        ordering = ['-risk_score', '-analyzed_at']

    def __str__(self) -> str:
        flag = 'Anomaly' if self.is_anomaly else 'Normal'
        return f'AnomalyResult(inv={self.invoice_id}, {flag}, risk={self.risk_score:.1f})'
