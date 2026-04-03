/**
 * Templates component — reference image library.
 */

import * as api from '../api.js';
import { state, showToast } from '../app.js';

export function initTemplates() {
    document.getElementById('upload-template-input').addEventListener('change', async (e) => {
        if (!state.currentClientId || !e.target.files.length) return;
        try {
            for (const file of e.target.files) {
                await api.uploadTemplate(state.currentClientId, file);
            }
            await loadTemplates();
            showToast(`${e.target.files.length} template(s) uploaded`);
        } catch (err) {
            showToast('Error: ' + err.message, true);
        }
        e.target.value = '';
    });
}

export async function loadTemplates() {
    if (!state.currentClientId) return;

    try {
        const templates = await api.getTemplates(state.currentClientId);
        const grid = document.getElementById('templates-grid');

        if (templates.length === 0) {
            grid.innerHTML = `
                <div class="empty-state" style="grid-column: 1 / -1;">
                    <div class="empty-state-icon">&#128247;</div>
                    <h3>No reference templates yet</h3>
                    <p>Upload reference images to use during generation.</p>
                </div>
            `;
            return;
        }

        grid.innerHTML = templates.map(t => `
            <div class="template-card">
                <img src="${t.image_path}" alt="${t.name}" loading="lazy">
                <div class="card-footer">
                    <span class="card-name">${t.name}</span>
                    <button class="card-delete" data-id="${t.id}" title="Delete">&times;</button>
                </div>
            </div>
        `).join('');

        // Delete handlers
        grid.querySelectorAll('.card-delete').forEach(btn => {
            btn.addEventListener('click', async () => {
                if (!confirm('Delete this template?')) return;
                try {
                    await api.deleteTemplate(state.currentClientId, parseInt(btn.dataset.id));
                    await loadTemplates();
                    showToast('Template deleted');
                } catch (e) {
                    showToast('Error: ' + e.message, true);
                }
            });
        });
    } catch (e) {
        console.error('Failed to load templates:', e);
    }
}
