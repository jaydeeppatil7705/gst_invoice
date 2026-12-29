"""
Synthetic GST invoice dataset generator for development and initial Isolation Forest training.
NOTE: All rows generated here are clearly labelled SYNTHETIC_DEV_SAMPLE for academic/prototype use.
"""

from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd


def generate_synthetic_gst_dataset(output_path: Optional[Path] = None, seed: int = 42) -> pd.DataFrame:
    """
    Generate a labelled synthetic dataset of normal and abnormal GST invoice patterns.
    Columns match engineered features + metadata labels.
    """
    rng = np.random.default_rng(seed)

    # 1. Normal GST invoice transactions (n = 360)
    n_normal = 360
    normal_taxable = rng.lognormal(mean=10.2, sigma=0.75, size=n_normal)  # ~10k - 1.5L typical
    normal_taxable = np.clip(normal_taxable, 1500.0, 350000.0)
    slabs = rng.choice([0.05, 0.12, 0.18, 0.28], size=n_normal, p=[0.20, 0.25, 0.45, 0.10])
    is_interstate = rng.choice([0, 1], size=n_normal, p=[0.65, 0.35])

    normal_tax = normal_taxable * slabs
    normal_total = normal_taxable + normal_tax
    normal_cgst_sgst_diff = np.zeros(n_normal)
    normal_igst_ratio = np.where(is_interstate == 1, 1.0, 0.0)
    normal_pair_count = rng.integers(1, 4, size=n_normal)
    normal_supplier_count = normal_pair_count + rng.integers(0, 4, size=n_normal)
    normal_amt_vs_mean = rng.normal(loc=1.0, scale=0.22, size=n_normal)
    normal_amt_vs_mean = np.clip(normal_amt_vs_mean, 0.4, 1.8)

    df_normal = pd.DataFrame({
        'taxable_amount': np.round(normal_taxable, 2),
        'total_amount': np.round(normal_total, 2),
        'tax_to_taxable_ratio': np.round(slabs, 4),
        'cgst_sgst_diff_ratio': normal_cgst_sgst_diff,
        'igst_ratio': normal_igst_ratio,
        'pair_tx_count': normal_pair_count,
        'supplier_tx_count': normal_supplier_count,
        'amount_vs_pair_mean_ratio': np.round(normal_amt_vs_mean, 3),
        'synthetic_label': 1,
        'pattern_type': 'normal_transaction',
        'data_origin': 'SYNTHETIC_DEV_SAMPLE',
    })

    # 2. Abnormal / suspicious invoice patterns (n = 40)
    n_anom = 40
    anom_taxable = np.concatenate([
        rng.uniform(1500000.0, 8500000.0, size=12),   # Unusually high invoice amounts
        rng.uniform(15000.0, 180000.0, size=10),     # Abnormal tax ratio (too high / too low)
        rng.uniform(45000.0, 220000.0, size=10),     # Repeated rapid supplier-buyer transactions
        rng.uniform(49000.0, 49999.0, size=8),       # Unusual threshold-splitting pattern
    ])
    anom_tax_ratio = np.concatenate([
        rng.choice([0.18, 0.28], size=12),
        rng.choice([0.0, 0.42, 0.58, 0.72], size=10),  # Distorted tax ratios
        rng.choice([0.18, 0.12], size=10),
        rng.choice([0.02, 0.36], size=8),
    ])
    anom_total = anom_taxable * (1.0 + anom_tax_ratio)
    anom_cgst_sgst_diff = np.concatenate([
        np.zeros(12),
        rng.uniform(0.15, 0.6, size=10),             # Asymmetric CGST/SGST
        np.zeros(10),
        rng.uniform(0.0, 0.3, size=8),
    ])
    anom_igst_ratio = rng.choice([0.0, 0.5, 1.0], size=n_anom)
    anom_pair_count = np.concatenate([
        rng.integers(1, 4, size=12),
        rng.integers(1, 5, size=10),
        rng.integers(12, 28, size=10),               # High repeated pair frequency
        rng.integers(8, 16, size=8),
    ])
    anom_supplier_count = anom_pair_count + rng.integers(0, 8, size=n_anom)
    anom_amt_vs_mean = np.concatenate([
        rng.uniform(4.5, 12.0, size=12),             # Spike vs historical pair average
        rng.uniform(0.8, 2.5, size=10),
        rng.uniform(1.0, 2.0, size=10),
        rng.uniform(2.5, 5.0, size=8),
    ])

    df_anom = pd.DataFrame({
        'taxable_amount': np.round(anom_taxable, 2),
        'total_amount': np.round(anom_total, 2),
        'tax_to_taxable_ratio': np.round(anom_tax_ratio, 4),
        'cgst_sgst_diff_ratio': np.round(anom_cgst_sgst_diff, 4),
        'igst_ratio': anom_igst_ratio,
        'pair_tx_count': anom_pair_count,
        'supplier_tx_count': anom_supplier_count,
        'amount_vs_pair_mean_ratio': np.round(anom_amt_vs_mean, 3),
        'synthetic_label': -1,
        'pattern_type': (
            ['high_amount'] * 12
            + ['abnormal_tax'] * 10
            + ['repeated_pair'] * 10
            + ['unusual_pattern'] * 8
        ),
        'data_origin': 'SYNTHETIC_DEV_SAMPLE',
    })

    df = pd.concat([df_normal, df_anom], ignore_index=True)
    df['log_taxable_amount'] = np.log1p(df['taxable_amount'])
    df['log_total_amount'] = np.log1p(df['total_amount'])

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(output_path, index=False)

    return df
