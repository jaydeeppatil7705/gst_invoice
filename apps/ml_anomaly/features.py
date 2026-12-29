"""Feature engineering for GST invoice anomaly detection using Pandas and NumPy."""

from typing import Any, Dict, List

import numpy as np
import pandas as pd

from apps.invoices.models import Invoice

FEATURE_COLUMNS: List[str] = [
    'log_taxable_amount',
    'log_total_amount',
    'tax_to_taxable_ratio',
    'cgst_sgst_diff_ratio',
    'igst_ratio',
    'pair_tx_count',
    'supplier_tx_count',
    'amount_vs_pair_mean_ratio',
]


def _to_float(val: Any, default: float = 0.0) -> float:
    if val is None:
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def extract_invoice_features(invoice: Invoice) -> Dict[str, float]:
    """
    Compute structured numerical features for a single Invoice instance,
    incorporating supplier-buyer transaction frequency from the database.
    """
    taxable = max(_to_float(invoice.taxable_amount, 0.0), 0.0)
    cgst = max(_to_float(invoice.cgst, 0.0), 0.0)
    sgst = max(_to_float(invoice.sgst, 0.0), 0.0)
    igst = max(_to_float(invoice.igst, 0.0), 0.0)
    total = max(_to_float(invoice.total_amount, 0.0), 0.0)

    total_tax = cgst + sgst + igst
    tax_ratio = (total_tax / taxable) if taxable > 0 else 0.0
    cgst_sgst_sum = cgst + sgst
    cgst_sgst_diff_ratio = (abs(cgst - sgst) / cgst_sgst_sum) if cgst_sgst_sum > 0 else 0.0
    igst_ratio = (igst / total_tax) if total_tax > 0 else 0.0

    sup = (invoice.supplier_gstin or '').strip().upper()
    buy = (invoice.buyer_gstin or '').strip().upper()

    pair_tx_count = 1
    supplier_tx_count = 1
    amount_vs_pair_mean_ratio = 1.0

    if sup:
        sup_qs = Invoice.objects.filter(is_confirmed=True, supplier_gstin__iexact=sup)
        supplier_tx_count = max(1, sup_qs.count())

        if buy:
            pair_qs = sup_qs.filter(buyer_gstin__iexact=buy)
            pair_tx_count = max(1, pair_qs.count())
            amounts = [float(a) for a in pair_qs.exclude(pk=invoice.pk).values_list('total_amount', flat=True) if a is not None]
            if amounts and total > 0:
                pair_mean = float(np.mean(amounts))
                if pair_mean > 0:
                    amount_vs_pair_mean_ratio = total / pair_mean

    return {
        'taxable_amount': round(taxable, 2),
        'total_amount': round(total, 2),
        'total_tax': round(total_tax, 2),
        'log_taxable_amount': round(float(np.log1p(taxable)), 6),
        'log_total_amount': round(float(np.log1p(total)), 6),
        'tax_to_taxable_ratio': round(tax_ratio, 4),
        'cgst_sgst_diff_ratio': round(cgst_sgst_diff_ratio, 4),
        'igst_ratio': round(igst_ratio, 4),
        'pair_tx_count': float(pair_tx_count),
        'supplier_tx_count': float(supplier_tx_count),
        'amount_vs_pair_mean_ratio': round(amount_vs_pair_mean_ratio, 4),
    }


def features_dict_to_dataframe(features: Dict[str, float]) -> pd.DataFrame:
    """Convert a feature dictionary into a single-row Pandas DataFrame ordered by FEATURE_COLUMNS."""
    row = {col: features.get(col, 0.0) for col in FEATURE_COLUMNS}
    return pd.DataFrame([row], columns=FEATURE_COLUMNS)
