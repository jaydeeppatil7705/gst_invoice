from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AnomalyResult, DuplicateRecord, Invoice, InvoiceValidation


class InvoiceSummarySerializer(serializers.ModelSerializer):
    validation_status = serializers.SerializerMethodField()
    is_duplicate = serializers.SerializerMethodField()
    risk_score = serializers.SerializerMethodField()
    is_anomaly = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        fields = [
            'id',
            'original_filename',
            'invoice_number',
            'supplier_gstin',
            'buyer_gstin',
            'invoice_date',
            'taxable_amount',
            'cgst',
            'sgst',
            'igst',
            'total_amount',
            'is_confirmed',
            'validation_status',
            'is_duplicate',
            'risk_score',
            'is_anomaly',
            'created_at',
        ]

    def get_validation_status(self, obj):
        val = getattr(obj, 'validation', None)
        return val.status if val else 'PENDING'

    def get_is_duplicate(self, obj):
        return obj.duplicate_records.filter(is_duplicate=True).exists()

    def get_risk_score(self, obj):
        anom = getattr(obj, 'anomaly_result', None)
        return anom.risk_score if anom else None

    def get_is_anomaly(self, obj):
        anom = getattr(obj, 'anomaly_result', None)
        return anom.is_anomaly if anom else False


class InvoiceListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = (
            Invoice.objects.filter(uploaded_by=request.user)
            .select_related('validation', 'anomaly_result')
            .prefetch_related('duplicate_records')
            .order_by('-created_at')[:50]
        )
        serializer = InvoiceSummarySerializer(qs, many=True)
        return Response({'count': len(serializer.data), 'results': serializer.data})


class DashboardStatsAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user_invoices = Invoice.objects.filter(uploaded_by=request.user)
        total = user_invoices.count()
        valid = InvoiceValidation.objects.filter(
            invoice__uploaded_by=request.user,
            status=InvoiceValidation.STATUS_VALID,
        ).count()
        invalid = InvoiceValidation.objects.filter(
            invoice__uploaded_by=request.user,
            status=InvoiceValidation.STATUS_INVALID,
        ).count()
        review = InvoiceValidation.objects.filter(
            invoice__uploaded_by=request.user,
            status=InvoiceValidation.STATUS_REQUIRES_REVIEW,
        ).count()
        duplicates = (
            DuplicateRecord.objects.filter(
                invoice__uploaded_by=request.user,
                is_duplicate=True,
            )
            .values('invoice_id')
            .distinct()
            .count()
        )
        suspicious = AnomalyResult.objects.filter(
            invoice__uploaded_by=request.user,
            is_anomaly=True,
        ).count()

        return Response(
            {
                'total_invoices': total,
                'valid_invoices': valid,
                'invalid_invoices': invalid,
                'requires_review_invoices': review,
                'duplicate_invoices': duplicates,
                'suspicious_invoices': suspicious,
            },
            status=status.HTTP_200_OK,
        )
