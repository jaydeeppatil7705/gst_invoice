from django import forms

from apps.ocr_engine.validators import InvoiceFileValidationError, validate_uploaded_invoice_file

from .models import Invoice


class InvoiceUploadForm(forms.Form):
    invoice_file = forms.FileField(
        label='Invoice Document (PDF, JPG, JPEG, PNG)',
        widget=forms.ClearableFileInput(
            attrs={
                'class': 'file-input',
                'accept': '.pdf,.jpg,.jpeg,.png',
                'id': 'id_invoice_file',
            }
        ),
    )

    def clean_invoice_file(self):
        uploaded = self.cleaned_data.get('invoice_file')
        try:
            validate_uploaded_invoice_file(uploaded)
        except InvoiceFileValidationError as exc:
            raise forms.ValidationError(str(exc))
        return uploaded


class InvoiceReviewForm(forms.ModelForm):
    """Editable form allowing users to review and correct OCR-extracted GST invoice fields."""

    invoice_date = forms.DateField(
        required=False,
        widget=forms.DateInput(
            attrs={'type': 'date', 'class': 'form-input'},
            format='%Y-%m-%d',
        ),
    )

    class Meta:
        model = Invoice
        fields = [
            'supplier_gstin',
            'buyer_gstin',
            'invoice_number',
            'invoice_date',
            'supplier_name',
            'buyer_name',
            'taxable_amount',
            'cgst',
            'sgst',
            'igst',
            'total_amount',
        ]
        widgets = {
            'supplier_gstin': forms.TextInput(attrs={'class': 'form-input gstin-input', 'maxlength': '15', 'placeholder': 'e.g. 27AABCU9603R1ZM'}),
            'buyer_gstin': forms.TextInput(attrs={'class': 'form-input gstin-input', 'maxlength': '15', 'placeholder': 'e.g. 27AADCB2230M1Z2'}),
            'invoice_number': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. INV-2026-001'}),
            'supplier_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Supplier legal/trade name'}),
            'buyer_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Buyer legal/trade name'}),
            'taxable_amount': forms.NumberInput(attrs={'class': 'form-input amount-input', 'step': '0.01', 'min': '0'}),
            'cgst': forms.NumberInput(attrs={'class': 'form-input amount-input', 'step': '0.01', 'min': '0'}),
            'sgst': forms.NumberInput(attrs={'class': 'form-input amount-input', 'step': '0.01', 'min': '0'}),
            'igst': forms.NumberInput(attrs={'class': 'form-input amount-input', 'step': '0.01', 'min': '0'}),
            'total_amount': forms.NumberInput(attrs={'class': 'form-input amount-input', 'step': '0.01', 'min': '0'}),
        }
