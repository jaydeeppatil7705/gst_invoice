from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from .forms import InvoiceReviewForm, InvoiceUploadForm
from .models import Invoice
from .services import confirm_and_analyze_invoice, process_uploaded_invoice


class InvoiceUploadView(LoginRequiredMixin, View):
    template_name = 'invoices/upload.html'

    def get(self, request):
        recent_drafts = Invoice.objects.filter(
            uploaded_by=request.user,
            is_confirmed=False,
        ).order_by('-created_at')[:5]
        return render(
            request,
            self.template_name,
            {'form': InvoiceUploadForm(), 'recent_drafts': recent_drafts},
        )

    def post(self, request):
        form = InvoiceUploadForm(request.POST, request.FILES)
        if not form.is_valid():
            recent_drafts = Invoice.objects.filter(
                uploaded_by=request.user,
                is_confirmed=False,
            ).order_by('-created_at')[:5]
            return render(
                request,
                self.template_name,
                {'form': form, 'recent_drafts': recent_drafts},
            )

        uploaded_file = form.cleaned_data['invoice_file']
        invoice = process_uploaded_invoice(request.user, uploaded_file)
        messages.info(
            request,
            'OCR extraction completed. Please verify or correct the extracted fields before saving.',
        )
        return redirect('invoices:review', pk=invoice.pk)


class InvoiceReviewView(LoginRequiredMixin, View):
    """Displays OCR-extracted invoice information in an editable form for user correction."""

    template_name = 'invoices/review.html'

    def get(self, request, pk: int):
        invoice = get_object_or_404(Invoice, pk=pk, uploaded_by=request.user)
        form = InvoiceReviewForm(instance=invoice)
        return render(request, self.template_name, {'invoice': invoice, 'form': form})

    def post(self, request, pk: int):
        invoice = get_object_or_404(Invoice, pk=pk, uploaded_by=request.user)
        form = InvoiceReviewForm(request.POST, instance=invoice)
        if not form.is_valid():
            return render(request, self.template_name, {'invoice': invoice, 'form': form})

        validation, duplicates, anomaly = confirm_and_analyze_invoice(
            invoice,
            form.cleaned_data,
        )
        dup_flagged = any(d.is_duplicate for d in duplicates)
        messages.success(
            request,
            f'Invoice saved and analyzed: Validation={validation.get_status_display()}, '
            f'Duplicate={"Flagged" if dup_flagged else "None"}, '
            f'Anomaly Risk={anomaly.risk_score:.1f}/100 ({anomaly.risk_level}).',
        )
        return redirect('invoices:detail', pk=invoice.pk)


class InvoiceDetailView(LoginRequiredMixin, View):
    """Invoice Details Page displaying extracted data, validation, duplicate & ML anomaly outcomes."""

    template_name = 'invoices/detail.html'

    def get(self, request, pk: int):
        invoice = get_object_or_404(
            Invoice.objects.select_related('validation', 'anomaly_result', 'uploaded_by'),
            pk=pk,
            uploaded_by=request.user,
        )
        duplicates = invoice.duplicate_records.select_related('matched_invoice').all()
        has_duplicate = any(d.is_duplicate for d in duplicates)
        return render(
            request,
            self.template_name,
            {
                'invoice': invoice,
                'validation': getattr(invoice, 'validation', None),
                'duplicates': duplicates,
                'has_duplicate': has_duplicate,
                'anomaly': getattr(invoice, 'anomaly_result', None),
            },
        )


class InvoiceReanalyzeView(LoginRequiredMixin, View):
    """Re-run GST validation, duplicate check, and Isolation Forest screening for an invoice."""

    def post(self, request, pk: int):
        invoice = get_object_or_404(Invoice, pk=pk, uploaded_by=request.user)
        payload = {
            'supplier_gstin': invoice.supplier_gstin,
            'buyer_gstin': invoice.buyer_gstin,
            'invoice_number': invoice.invoice_number,
            'invoice_date': invoice.invoice_date,
            'invoice_date_raw': invoice.invoice_date_raw,
            'supplier_name': invoice.supplier_name,
            'buyer_name': invoice.buyer_name,
            'taxable_amount': invoice.taxable_amount,
            'cgst': invoice.cgst,
            'sgst': invoice.sgst,
            'igst': invoice.igst,
            'total_amount': invoice.total_amount,
        }
        confirm_and_analyze_invoice(invoice, payload)
        messages.success(request, 'Invoice re-analyzed successfully.')
        return redirect('invoices:detail', pk=invoice.pk)
