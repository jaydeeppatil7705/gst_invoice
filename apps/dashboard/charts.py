"""Matplotlib chart generation for the GST Invoice Monitoring Dashboard."""

import base64
import os
import tempfile
from io import BytesIO
from pathlib import Path
from typing import Dict, List

if 'MPLCONFIGDIR' not in os.environ:
    _mpl_dir = Path(tempfile.gettempdir()) / 'gst_invoice_monitor_mpl'
    _mpl_dir.mkdir(parents=True, exist_ok=True)
    os.environ['MPLCONFIGDIR'] = str(_mpl_dir)

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def _fig_to_base64(fig) -> str:
    buf = BytesIO()
    fig.savefig(buf, format='png', dpi=140, bbox_inches='tight', facecolor='white')
    plt.close(fig)
    buf.seek(0)
    return 'data:image/png;base64,' + base64.b64encode(buf.read()).decode('ascii')


def build_status_overview_chart(stats: Dict[str, int]) -> str:
    """Generate a horizontal bar chart summarizing invoice validation, duplicate, and ML statuses."""
    labels = ['Valid', 'Requires Review', 'Invalid', 'Duplicates', 'Suspicious (ML)']
    values = [
        stats.get('valid_invoices', 0),
        stats.get('review_invoices', 0),
        stats.get('invalid_invoices', 0),
        stats.get('duplicate_invoices', 0),
        stats.get('suspicious_invoices', 0),
    ]
    colors = ['#16a34a', '#d97706', '#dc2626', '#7c3aed', '#0284c7']

    fig, ax = plt.subplots(figsize=(6.2, 3.3))
    y_pos = range(len(labels))
    bars = ax.barh(y_pos, values, color=colors, height=0.55, edgecolor='none')

    ax.set_yticks(list(y_pos))
    ax.set_yticklabels(labels, fontsize=9.5, fontweight='bold', color='#1e293b')
    ax.invert_yaxis()
    ax.set_xlabel('Invoice Count', fontsize=9, color='#475569')
    ax.set_title('GST Compliance & Risk Breakdown', fontsize=11, fontweight='bold', color='#0f172a', pad=10)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.spines['left'].set_color('#cbd5e1')
    ax.spines['bottom'].set_color('#cbd5e1')
    ax.grid(axis='x', linestyle='--', alpha=0.4, color='#cbd5e1')

    max_val = max(values) if values else 0
    ax.set_xlim(0, max(5, max_val + 1))

    for bar, val in zip(bars, values):
        ax.text(
            bar.get_width() + 0.15,
            bar.get_y() + bar.get_height() / 2,
            str(val),
            va='center',
            fontsize=9,
            fontweight='bold',
            color='#334155',
        )

    return _fig_to_base64(fig)


def build_risk_score_chart(risk_scores: List[float]) -> str:
    """Generate a risk score distribution chart from Isolation Forest results."""
    fig, ax = plt.subplots(figsize=(6.2, 3.3))

    if not risk_scores:
        ax.text(
            0.5,
            0.5,
            'No analyzed invoices yet.\nUpload and confirm invoices to view ML risk distribution.',
            ha='center',
            va='center',
            fontsize=9.5,
            color='#64748b',
            transform=ax.transAxes,
        )
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.set_title('Isolation Forest Risk Score Distribution', fontsize=11, fontweight='bold', color='#0f172a')
        return _fig_to_base64(fig)

    bins = [0, 20, 40, 60, 80, 100]
    counts, edges, patches = ax.hist(risk_scores, bins=bins, edgecolor='white', linewidth=1.2)
    bin_colors = ['#16a34a', '#22c55e', '#f59e0b', '#f97316', '#dc2626']
    for patch, color in zip(patches, bin_colors):
        patch.set_facecolor(color)

    ax.axvline(65, color='#dc2626', linestyle='--', linewidth=1.2, label='Review Threshold (65)')
    ax.set_xlabel('Anomaly Risk Score (0 - 100)', fontsize=9, color='#475569')
    ax.set_ylabel('Invoices', fontsize=9, color='#475569')
    ax.set_title('Isolation Forest Risk Score Distribution', fontsize=11, fontweight='bold', color='#0f172a', pad=10)
    ax.legend(loc='upper right', frameon=False, fontsize=8.5)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.spines['left'].set_color('#cbd5e1')
    ax.spines['bottom'].set_color('#cbd5e1')
    ax.grid(axis='y', linestyle='--', alpha=0.4, color='#cbd5e1')

    return _fig_to_base64(fig)
