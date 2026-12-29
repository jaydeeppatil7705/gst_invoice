"use strict";
/**
 * Live client-side GSTIN format feedback and tax/total calculation check
 * on the editable OCR invoice review form.
 */
const GSTIN_PATTERN = /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;
function parseNum(inputId) {
    const el = document.getElementById(inputId);
    if (!el || !el.value)
        return 0;
    const parsed = parseFloat(el.value);
    return Number.isFinite(parsed) ? parsed : 0;
}
function initGstinValidationHints() {
    const fields = [
        { inputId: 'id_supplier_gstin', badgeId: 'supplierGstinBadge' },
        { inputId: 'id_buyer_gstin', badgeId: 'buyerGstinBadge' },
    ];
    fields.forEach(({ inputId, badgeId }) => {
        const input = document.getElementById(inputId);
        const badge = document.getElementById(badgeId);
        if (!input || !badge)
            return;
        const refresh = () => {
            const val = input.value.trim().toUpperCase();
            input.value = val;
            if (!val) {
                badge.textContent = 'Missing';
                badge.className = 'inline-hint badge-warn';
            }
            else if (GSTIN_PATTERN.test(val)) {
                badge.textContent = 'Format OK';
                badge.className = 'inline-hint badge-valid';
            }
            else {
                badge.textContent = 'Invalid Format';
                badge.className = 'inline-hint badge-invalid';
            }
        };
        input.addEventListener('input', refresh);
        refresh();
    });
}
function initLiveTaxCalculator() {
    const previewEl = document.getElementById('liveTaxPreview');
    if (!previewEl)
        return;
    const fieldIds = ['id_taxable_amount', 'id_cgst', 'id_sgst', 'id_igst', 'id_total_amount'];
    const recalculate = () => {
        const taxable = parseNum('id_taxable_amount');
        const cgst = parseNum('id_cgst');
        const sgst = parseNum('id_sgst');
        const igst = parseNum('id_igst');
        const enteredTotal = parseNum('id_total_amount');
        const totalTax = cgst + sgst + igst;
        const computedTotal = taxable + totalTax;
        const diff = Math.abs(computedTotal - enteredTotal);
        const statusText = enteredTotal > 0 && diff <= 1.0
            ? 'Matches entered total'
            : `Differs from entered total by INR ${diff.toFixed(2)}`;
        previewEl.textContent =
            `Calculated Tax: INR ${totalTax.toFixed(2)} | Computed Total: INR ${computedTotal.toFixed(2)} (${statusText})`;
        previewEl.className =
            enteredTotal > 0 && diff <= 1.0 ? 'calc-preview is-ok' : 'calc-preview is-warn';
    };
    fieldIds.forEach((id) => {
        const el = document.getElementById(id);
        if (el) {
            el.addEventListener('input', recalculate);
        }
    });
    recalculate();
}
document.addEventListener('DOMContentLoaded', () => {
    initGstinValidationHints();
    initLiveTaxCalculator();
});
