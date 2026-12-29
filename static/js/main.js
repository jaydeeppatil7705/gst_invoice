"use strict";
/**
 * Main UI interactions for the GST Invoice Monitoring Dashboard.
 */
function initSidebarToggle() {
    const toggleBtn = document.getElementById('sidebarToggle');
    const sidebar = document.getElementById('appSidebar');
    if (!toggleBtn || !sidebar)
        return;
    toggleBtn.addEventListener('click', () => {
        sidebar.classList.toggle('is-open');
    });
}
function initUploadDropzone() {
    const input = document.getElementById('id_invoice_file');
    const labelEl = document.getElementById('selectedFileName');
    const dropzone = document.getElementById('uploadDropzone');
    if (!input || !labelEl)
        return;
    const updateLabel = (file) => {
        if (file) {
            const sizeKb = (file.size / 1024).toFixed(1);
            labelEl.textContent = `Selected: ${file.name} (${sizeKb} KB)`;
            labelEl.classList.add('has-file');
        }
        else {
            labelEl.textContent = 'No file selected yet (PDF, JPG, JPEG, PNG up to 10 MB)';
            labelEl.classList.remove('has-file');
        }
    };
    input.addEventListener('change', () => {
        updateLabel(input.files?.[0]);
    });
    if (dropzone) {
        dropzone.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropzone.classList.add('is-dragover');
        });
        dropzone.addEventListener('dragleave', () => {
            dropzone.classList.remove('is-dragover');
        });
        dropzone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropzone.classList.remove('is-dragover');
            if (e.dataTransfer?.files && e.dataTransfer.files.length > 0) {
                input.files = e.dataTransfer.files;
                updateLabel(e.dataTransfer.files[0]);
            }
        });
    }
}
function initTableSearch() {
    const searchInput = document.getElementById('tableQuickSearch');
    const tableBody = document.getElementById('searchableTableBody');
    if (!searchInput || !tableBody)
        return;
    searchInput.addEventListener('input', () => {
        const query = searchInput.value.trim().toLowerCase();
        const rows = tableBody.querySelectorAll('tr');
        rows.forEach((row) => {
            const text = (row.textContent || '').toLowerCase();
            row.style.display = text.includes(query) ? '' : 'none';
        });
    });
}
document.addEventListener('DOMContentLoaded', () => {
    initSidebarToggle();
    initUploadDropzone();
    initTableSearch();
});
