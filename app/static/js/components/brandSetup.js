/**
 * Brand Setup component — brand kit + product assets.
 */

import * as api from '../api.js';
import { state, showToast } from '../app.js';

export function initBrandSetup() {
    // Save brand
    document.getElementById('btn-save-brand').addEventListener('click', async () => {
        if (!state.currentClientId) return;
        try {
            await api.updateBrand(state.currentClientId, {
                brand_name: document.getElementById('brand-name').value,
                brand_description: document.getElementById('brand-description').value,
            });
            showToast('Brand kit saved');
        } catch (e) {
            showToast('Error: ' + e.message, true);
        }
    });

    // Reset brand
    document.getElementById('btn-reset-brand').addEventListener('click', async () => {
        if (!state.currentClientId) return;
        if (!confirm('Reset all brand data?')) return;
        try {
            await api.resetBrand(state.currentClientId);
            await loadBrandSetup();
            showToast('Brand reset');
        } catch (e) {
            showToast('Error: ' + e.message, true);
        }
    });

    // Upload logo
    document.getElementById('upload-logo').addEventListener('change', async (e) => {
        if (!state.currentClientId || !e.target.files.length) return;
        try {
            const result = await api.uploadLogo(state.currentClientId, e.target.files[0]);
            renderLogoPreview(result.path);
            showToast('Logo uploaded');
        } catch (err) {
            showToast('Error: ' + err.message, true);
        }
        e.target.value = '';
    });

    // Upload product assets
    document.getElementById('upload-asset-input').addEventListener('change', async (e) => {
        if (!state.currentClientId || !e.target.files.length) return;
        try {
            for (const file of e.target.files) {
                await api.uploadAsset(state.currentClientId, file);
            }
            await loadAssets();
            showToast(`${e.target.files.length} asset(s) uploaded`);
        } catch (err) {
            showToast('Error: ' + err.message, true);
        }
        e.target.value = '';
    });
}

export async function loadBrandSetup() {
    if (!state.currentClientId) return;

    // Load brand kit
    try {
        const brand = await api.getBrand(state.currentClientId);
        document.getElementById('brand-name').value = brand.brand_name || '';
        document.getElementById('brand-description').value = brand.brand_description || '';
        renderLogoPreview(brand.logo_path);
    } catch (e) {
        console.error('Failed to load brand:', e);
    }

    // Load assets
    await loadAssets();
}

function renderLogoPreview(path) {
    const el = document.getElementById('logo-preview');
    if (path) {
        el.innerHTML = `<img src="${path}" alt="Logo">`;
    } else {
        el.innerHTML = '';
    }
}

async function loadAssets() {
    if (!state.currentClientId) return;
    try {
        const assets = await api.getAssets(state.currentClientId);
        const grid = document.getElementById('assets-grid');

        if (assets.length === 0) {
            grid.innerHTML = '<p style="color: var(--text-muted); font-size: 0.8rem;">No product assets yet. Upload some above.</p>';
            return;
        }

        grid.innerHTML = assets.map(a => `
            <div class="asset-card">
                <img src="${a.image_path}" alt="${a.name}" loading="lazy">
                <div class="card-footer">
                    <span class="card-name">${a.name}</span>
                    <button class="card-delete" data-id="${a.id}" title="Delete">&times;</button>
                </div>
            </div>
        `).join('');

        // Delete handlers
        grid.querySelectorAll('.card-delete').forEach(btn => {
            btn.addEventListener('click', async () => {
                if (!confirm('Delete this asset?')) return;
                try {
                    await api.deleteAsset(state.currentClientId, parseInt(btn.dataset.id));
                    await loadAssets();
                    showToast('Asset deleted');
                } catch (e) {
                    showToast('Error: ' + e.message, true);
                }
            });
        });
    } catch (e) {
        console.error('Failed to load assets:', e);
    }
}
