from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.views import View

from apps.invoices.models import AnomalyResult, DuplicateRecord, Invoice, InvoiceValidation
from apps.ml_anomaly.detector import analyze_invoice_anomaly, train_isolation_forest_model

from .charts import build_risk_score_chart, build_status_overview_chart


class DashboardIndexView(LoginRequiredMixin, View):
    template_name = 'dashboard/index.html'

    def get(self, request):
        user_invoices = Invoice.objects.filter(uploaded_by=request.user)

        total_invoices = user_invoices.count()
        valid_invoices = InvoiceValidation.objects.filter(
            invoice__uploaded_by=request.user,
            status=InvoiceValidation.STATUS_VALID,
        ).count()
        invalid_invoices = InvoiceValidation.objects.filter(
            invoice__uploaded_by=request.user,
            status=InvoiceValidation.STATUS_INVALID,
        ).count()
        review_invoices = InvoiceValidation.objects.filter(
            invoice__uploaded_by=request.user,
            status=InvoiceValidation.STATUS_REQUIRES_REVIEW,
        ).count()
        duplicate_invoices = (
            DuplicateRecord.objects.filter(
                invoice__uploaded_by=request.user,
                is_duplicate=True,
            )
            .values('invoice_id')
            .distinct()
            .count()
        )
        suspicious_invoices = AnomalyResult.objects.filter(
            invoice__uploaded_by=request.user,
            is_anomaly=True,
        ).count()

        stats = {
            'total_invoices': total_invoices,
            'valid_invoices': valid_invoices,
            'invalid_invoices': invalid_invoices,
            'review_invoices': review_invoices,
            'duplicate_invoices': duplicate_invoices,
            'suspicious_invoices': suspicious_invoices,
        }

        recent_invoices = (
            user_invoices.select_related('validation', 'anomaly_result')
            .prefetch_related('duplicate_records')
            .order_by('-created_at')[:10]
        )

        # Annotate duplicate boolean cleanly for template rendering
        for inv in recent_invoices:
            inv.has_duplicate = any(d.is_duplicate for d in inv.duplicate_records.all())

        risk_scores = list(
            AnomalyResult.objects.filter(invoice__uploaded_by=request.user).values_list('risk_score', flat=True)
        )

        context = {
            'stats': stats,
            'recent_invoices': recent_invoices,
            'status_chart': build_status_overview_chart(stats),
            'risk_chart': build_risk_score_chart(risk_scores),
        }
        return render(request, self.template_name, context)


class ValidationResultsView(LoginRequiredMixin, View):
    template_name = 'dashboard/validation_results.html'

    def get(self, request):
        status_filter = request.GET.get('status', '').upper()
        qs = InvoiceValidation.objects.filter(invoice__uploaded_by=request.user).select_related('invoice')
        if status_filter in (
            InvoiceValidation.STATUS_VALID,
            InvoiceValidation.STATUS_INVALID,
            InvoiceValidation.STATUS_REQUIRES_REVIEW,
        ):
            qs = qs.filter(status=status_filter)

        return render(
            request,
            self.template_name,
            {
                'validations': qs.order_by('-validated_at'),
                'status_filter': status_filter,
            },
        )


class DuplicateDetectionView(LoginRequiredMixin, View):
    template_name = 'dashboard/duplicate_detection.html'

    def get(self, request):
        show_all = request.GET.get('all') == '1'
        qs = DuplicateRecord.objects.filter(invoice__uploaded_by=request.user).select_related(
            'invoice',
            'matched_invoice',
        )
        if not show_all:
            qs = qs.filter(is_duplicate=True)

        total_flagged = (
            DuplicateRecord.objects.filter(invoice__uploaded_by=request.user, is_duplicate=True)
            .values('invoice_id')
            .distinct()
            .count()
        )
        return render(
            request,
            self.template_name,
            {
                'records': qs.order_by('-detected_at'),
                'show_all': show_all,
                'total_flagged': total_flagged,
            },
        )


class AnomalyDetectionView(LoginRequiredMixin, View):
    template_name = 'dashboard/anomaly_detection.html'

    def get(self, request):
        only_flagged = request.GET.get('flagged') == '1'
        qs = AnomalyResult.objects.filter(invoice__uploaded_by=request.user).select_related('invoice')
        if only_flagged:
            qs = qs.filter(is_anomaly=True)

        all_results = AnomalyResult.objects.filter(invoice__uploaded_by=request.user)
        risk_scores = list(all_results.values_list('risk_score', flat=True))
        return render(
            request,
            self.template_name,
            {
                'anomalies': qs.order_by('-risk_score', '-analyzed_at'),
                'only_flagged': only_flagged,
                'flagged_count': all_results.filter(is_anomaly=True).count(),
                'total_analyzed': all_results.count(),
                'risk_chart': build_risk_score_chart(risk_scores),
            },
        )

    def post(self, request):
        """Retrain the Isolation Forest model and re-score the user's confirmed invoices."""
        _, meta = train_isolation_forest_model(force_retrain=True)
        confirmed = Invoice.objects.filter(uploaded_by=request.user, is_confirmed=True)
        rescored = 0
        for inv in confirmed:
            analyze_invoice_anomaly(inv)
            rescored += 1

        messages.success(
            request,
            f'Isolation Forest model retrained ({meta.get("total_training_rows", 0)} baseline rows) '
            f'and re-scored {rescored} confirmed invoice(s).',
        )
        return redirect('dashboard:anomalies')
