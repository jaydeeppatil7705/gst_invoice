from django.contrib import admin

from .models import AnomalyResult, DuplicateRecord, Invoice, InvoiceValidation


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'invoice_number',
        'supplier_gstin',
        'buyer_gstin',
        'invoice_date',
        'total_amount',
        'is_confirmed',
        'created_at',
    )
    list_filter = ('file_type', 'is_confirmed', 'created_at')
    search_fields = ('invoice_number', 'supplier_gstin', 'buyer_gstin', 'supplier_name', 'buyer_name')


@admin.register(InvoiceValidation)
class InvoiceValidationAdmin(admin.ModelAdmin):
    list_display = ('invoice', 'status', 'supplier_gstin_valid', 'buyer_gstin_valid', 'tax_calculation_valid', 'validated_at')
    list_filter = ('status',)


@admin.register(DuplicateRecord)
class DuplicateRecordAdmin(admin.ModelAdmin):
    list_display = ('invoice', 'matched_invoice', 'match_type', 'is_duplicate', 'similarity_score', 'detected_at')
    list_filter = ('match_type', 'is_duplicate')


@admin.register(AnomalyResult)
class AnomalyResultAdmin(admin.ModelAdmin):
    list_display = ('invoice', 'is_anomaly', 'risk_score', 'risk_level', 'model_version', 'analyzed_at')
    list_filter = ('is_anomaly', 'risk_level')
