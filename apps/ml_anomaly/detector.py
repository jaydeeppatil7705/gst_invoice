"""
Isolation Forest anomaly detection engine.
Screens structured invoice features to flag potential anomalies for human review.
Does NOT claim confirmed GST fraud.
"""

from pathlib import Path
from typing import Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
from django.conf import settings
from django.db.utils import OperationalError
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from apps.invoices.models import AnomalyResult, Invoice

from .features import FEATURE_COLUMNS, extract_invoice_features, features_dict_to_dataframe
from .synthetic_data import generate_synthetic_gst_dataset

MODEL_VERSION = 'IsolationForest-v1-synthetic'


def _artifacts_dir() -> Path:
    path = Path(getattr(settings, 'ML_ARTIFACTS_DIR', settings.BASE_DIR / 'ml_artifacts'))
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_model_path() -> Path:
    return _artifacts_dir() / 'isolation_forest_pipeline.joblib'


def get_synthetic_csv_path() -> Path:
    return _artifacts_dir() / 'synthetic_gst_invoices.csv'


def train_isolation_forest_model(force_retrain: bool = False) -> Tuple[Pipeline, Dict[str, int]]:
    """
    Train (or load cached) StandardScaler + IsolationForest pipeline using the
    labelled synthetic sample dataset supplemented with confirmed database invoices.
    """
    model_path = get_model_path()
    csv_path = get_synthetic_csv_path()

    if model_path.exists() and not force_retrain:
        pipeline = joblib.load(model_path)
        return pipeline, {'loaded_from_cache': 1}

    df_synth = generate_synthetic_gst_dataset(output_path=csv_path)
    X_frames = [df_synth[FEATURE_COLUMNS]]

    # Include confirmed real/uploaded invoices when sufficient history exists
    real_rows = []
    try:
        confirmed_qs = Invoice.objects.filter(is_confirmed=True, total_amount__isnull=False)
        for inv in confirmed_qs[:500]:
            feat = extract_invoice_features(inv)
            real_rows.append({col: feat[col] for col in FEATURE_COLUMNS})
    except OperationalError:
        real_rows = []

    if len(real_rows) >= 10:
        X_frames.append(pd.DataFrame(real_rows, columns=FEATURE_COLUMNS))

    X_train = pd.concat(X_frames, ignore_index=True)

    contamination = float(getattr(settings, 'ML_CONTAMINATION', 0.12))
    pipeline = Pipeline([
        ('scaler', StandardScaler()),
        (
            'iforest',
            IsolationForest(
                n_estimators=200,
                contamination=contamination,
                max_features=0.75,
                random_state=42,
                n_jobs=1,
            ),
        ),
    ])
    pipeline.fit(X_train)
    joblib.dump(pipeline, model_path)

    return pipeline, {
        'synthetic_samples': len(df_synth),
        'confirmed_db_samples': len(real_rows),
        'total_training_rows': len(X_train),
    }


def _explain_feature_signals(features: Dict[str, float], is_anomaly: bool) -> List[str]:
    """Generate clear, review-oriented indicators explaining why an invoice scored high or low."""
    reasons: List[str] = []

    total = features.get('total_amount', 0.0)
    tax_ratio = features.get('tax_to_taxable_ratio', 0.0)
    diff_ratio = features.get('cgst_sgst_diff_ratio', 0.0)
    pair_count = features.get('pair_tx_count', 1.0)
    amt_vs_mean = features.get('amount_vs_pair_mean_ratio', 1.0)

    if total >= 1000000.0:
        reasons.append(f'Unusually high total invoice amount (INR {total:,.2f}) compared to typical baseline.')
    if tax_ratio > 0.30 or (total > 0 and tax_ratio == 0.0):
        reasons.append(f'Abnormal effective GST ratio ({tax_ratio * 100:.1f}% of taxable amount).')
    if diff_ratio > 0.05:
        reasons.append('Asymmetry detected between CGST and SGST amounts.')
    if pair_count >= 8:
        reasons.append(f'Repeated supplier-buyer transaction pattern ({int(pair_count)} transactions recorded).')
    if amt_vs_mean >= 3.0:
        reasons.append(f'Invoice amount is {amt_vs_mean:.1f}x higher than historical average for this supplier-buyer pair.')

    if is_anomaly and not reasons:
        reasons.append(
            'Multivariate feature combination deviates from baseline transaction distribution (Isolation Forest outlier).'
        )
    elif not is_anomaly and not reasons:
        reasons.append('Transaction amounts, tax ratios, and frequency align with baseline patterns.')

    return reasons


def _compute_risk_score(decision_score: float, rule_signals: int) -> float:
    """
    Convert Isolation Forest decision_function score into a 0-100 review indicator.
    In scikit-learn IsolationForest, negative decision_function scores indicate outliers.
    """
    # Map decision_score around [-0.25, +0.25] onto [95, 5] smoothly
    raw = 50.0 - (decision_score * 220.0) + (rule_signals * 5.0)
    return round(float(np.clip(raw, 5.0, 98.0)), 2)


def analyze_invoice_anomaly(invoice: Invoice) -> AnomalyResult:
    """Run Isolation Forest screening on `invoice` and persist its AnomalyResult."""
    pipeline, _ = train_isolation_forest_model(force_retrain=False)
    features = extract_invoice_features(invoice)
    X = features_dict_to_dataframe(features)

    pred_label = int(pipeline.predict(X)[0])  # 1 = normal, -1 = anomaly
    decision_score = float(pipeline.decision_function(X)[0])

    is_anomaly = pred_label == -1
    reasons = _explain_feature_signals(features, is_anomaly=is_anomaly)
    signal_count = 0 if (len(reasons) == 1 and not is_anomaly) else len(reasons)
    risk_score = _compute_risk_score(decision_score, signal_count)

    # Ensure risk_level aligns clearly with screening outcome
    if is_anomaly or risk_score >= 65.0:
        risk_level = AnomalyResult.RISK_HIGH
        is_anomaly = True
        pred_label = -1
    elif risk_score >= 45.0:
        risk_level = AnomalyResult.RISK_MEDIUM
    else:
        risk_level = AnomalyResult.RISK_LOW

    result, _ = AnomalyResult.objects.update_or_create(
        invoice=invoice,
        defaults={
            'is_anomaly': is_anomaly,
            'anomaly_label': pred_label,
            'anomaly_score': round(decision_score, 6),
            'risk_score': risk_score,
            'risk_level': risk_level,
            'reasons': reasons,
            'feature_snapshot': features,
            'model_version': MODEL_VERSION,
        },
    )
    return result
