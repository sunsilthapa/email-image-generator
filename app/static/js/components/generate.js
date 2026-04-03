/**
 * Generate component — main workspace with generation form + results grid.
 * Supports multi-reference image selection. One image per reference (no variations).
 */

import * as api from '../api.js';
import { state, showToast } from '../app.js';

let selectedRefIds = new Set();
let currentGenerationId = null;
let pollTimer = null;
let templates = [];
let assets = [];
let generations = [];

export function initGenerate() {
    // Product select change
    document.getElementById('select-product').addEventListener('change', (e) => {
        const id = parseInt(e.target.value);
        const asset = assets.find(a => a.id === id);
        const preview = document.getElementById('product-preview');
        if (asset) {
            preview.innerHTML = `<img src="${asset.image_path}" alt="${asset.name}">`;
            preview.classList.remove('hidden');
        } else {
            preview.innerHTML = '';
            preview.classList.add('hidden');
        }
        updateGenerateButton();
    });

    // Generate button
    document.getElementById('btn-generate').addEventListener('click', startGeneration);

    // Image preview modal — close on click/escape
    const modal = document.getElementById('image-preview-modal');
    if (modal) {
        modal.addEventListener('click', (e) => {
            if (e.target === modal || e.target.classList.contains('modal-close')) {
                modal.classList.add('hidden');
            }
        });
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && !modal.classList.contains('hidden')) {
                modal.classList.add('hidden');
            }
        });
    }
}

function updateGenerateButton() {
    const hasRefs = selectedRefIds.size > 0;
    const prodId = document.getElementById('select-product').value;
    const prompt = document.getElementById('input-prompt').value.trim();
    const btn = document.getElementById('btn-generate');
    btn.disabled = !hasRefs || !prodId || !prompt;

    const total = selectedRefIds.size;
    btn.textContent = total > 0 ? `Generate ${total} Image${total > 1 ? 's' : ''}` : 'Generate Images';
}

function updateTotalCount() {
    const el = document.getElementById('total-count');
    const refs = selectedRefIds.size;
    if (refs > 0) {
        el.textContent = `${refs} image${refs > 1 ? 's' : ''} will be generated`;
        el.classList.remove('hidden');
    } else {
        el.classList.add('hidden');
    }
}

function renderReferenceGrid() {
    const grid = document.getElementById('reference-grid');
    const badge = document.getElementById('ref-count-badge');

    if (templates.length === 0) {
        grid.innerHTML = '<p class="empty-hint">No templates uploaded yet. Go to Templates tab to upload.</p>';
        badge.classList.add('hidden');
        return;
    }

    grid.innerHTML = templates.map(t => `
        <div class="ref-card ${selectedRefIds.has(t.id) ? 'selected' : ''}" data-ref-id="${t.id}">
            <img src="${t.image_path}" alt="${t.name}" loading="lazy">
            <div class="ref-card-check">${selectedRefIds.has(t.id) ? '&#10003;' : ''}</div>
            <div class="ref-card-name">${t.name}</div>
        </div>
    `).join('');

    // Click handlers
    grid.querySelectorAll('.ref-card').forEach(card => {
        card.addEventListener('click', () => {
            const id = parseInt(card.dataset.refId);
            if (selectedRefIds.has(id)) {
                selectedRefIds.delete(id);
            } else {
                selectedRefIds.add(id);
            }
            renderReferenceGrid();
            updateTotalCount();
            updateGenerateButton();
        });
    });

    // Update badge
    if (selectedRefIds.size > 0) {
        badge.textContent = `${selectedRefIds.size} selected`;
        badge.classList.remove('hidden');
    } else {
        badge.classList.add('hidden');
    }
}

export async function loadGenerate() {
    if (!state.currentClientId) {
        console.warn('[generate] No client ID, skipping load');
        return;
    }

    try {
        [templates, assets, generations] = await Promise.all([
            api.getTemplates(state.currentClientId),
            api.getAssets(state.currentClientId),
            api.getGenerations(state.currentClientId),
        ]);
    } catch (e) {
        console.error('Failed to load generate data:', e);
        return;
    }

    // Render reference grid (multi-select)
    renderReferenceGrid();

    // Populate product dropdown
    const prodSelect = document.getElementById('select-product');
    const currentProd = prodSelect.value;
    prodSelect.innerHTML = '<option value="">Select a product image...</option>' +
        assets.map(a => `<option value="${a.id}">${a.name}</option>`).join('');
    if (currentProd && assets.find(a => a.id === parseInt(currentProd))) {
        prodSelect.value = currentProd;
    }

    updateTotalCount();
    updateGenerateButton();
    renderHistory();

    // Show latest completed generation results
    const latest = generations.find(g => g.status === 'completed' && g.images.length > 0);
    if (latest) {
        renderResults(latest);
    } else {
        renderEmptyResults();
    }
}

async function startGeneration() {
    const refIds = Array.from(selectedRefIds);
    const prodId = parseInt(document.getElementById('select-product').value);
    const prompt = document.getElementById('input-prompt').value.trim();

    if (!refIds.length || !prodId || !prompt) return;

    const btn = document.getElementById('btn-generate');
    btn.disabled = true;
    btn.textContent = 'Starting...';

    try {
        const result = await api.startGeneration(state.currentClientId, {
            reference_template_ids: refIds,
            product_asset_id: prodId,
            prompt: prompt,
            num_variations: 1,
        });

        currentGenerationId = result.id;
        showProgress(true);
        pollStatus();
        showToast(`Generation started: ${refIds.length} image${refIds.length > 1 ? 's' : ''}`);
    } catch (e) {
        showToast('Error: ' + e.message, true);
        btn.disabled = false;
        updateGenerateButton();
    }
}

function showProgress(show) {
    const progress = document.getElementById('generation-progress');
    if (show) {
        progress.classList.remove('hidden');
        document.getElementById('progress-fill').style.width = '0%';
        document.getElementById('progress-text').textContent = 'Generating...';
    } else {
        progress.classList.add('hidden');
    }
}

function pollStatus() {
    if (pollTimer) clearInterval(pollTimer);

    pollTimer = setInterval(async () => {
        if (!currentGenerationId) {
            clearInterval(pollTimer);
            return;
        }

        try {
            const status = await api.getGenerationStatus(currentGenerationId);
            const pct = status.total > 0 ? (status.completed / status.total) * 100 : 0;
            document.getElementById('progress-fill').style.width = `${pct}%`;
            document.getElementById('progress-text').textContent =
                `Generated ${status.completed} of ${status.total} images...`;

            if (status.status === 'completed') {
                clearInterval(pollTimer);
                pollTimer = null;
                showProgress(false);
                updateGenerateButton();

                const gen = await api.getGeneration(currentGenerationId);
                renderResults(gen);
                generations = await api.getGenerations(state.currentClientId);
                renderHistory();
                showToast(`${status.completed} image(s) generated`);

            } else if (status.status === 'failed') {
                clearInterval(pollTimer);
                pollTimer = null;
                showProgress(false);
                updateGenerateButton();

                showToast('Generation failed: ' + (status.error || 'Unknown error'), true);
                generations = await api.getGenerations(state.currentClientId);
                renderHistory();
            }
        } catch (e) {
            console.error('Poll error:', e);
        }
    }, 2000);
}

function renderResults(generation) {
    const grid = document.getElementById('results-grid');
    const subtitle = document.getElementById('workspace-subtitle');

    if (!generation || !generation.images || generation.images.length === 0) {
        renderEmptyResults();
        return;
    }

    const count = generation.images.length;
    subtitle.textContent = `${count} image${count > 1 ? 's' : ''} generated`;

    // Adjust grid layout
    grid.className = 'results-grid';
    if (count === 1) grid.classList.add('single');
    else if (count === 3) grid.classList.add('triple');

    grid.innerHTML = generation.images.map(img => {
        const direction = img.creative_direction || 'Generated';
        const refName = img.reference_name || '';
        let promptData = null;
        try { promptData = img.prompt_json ? JSON.parse(img.prompt_json) : null; } catch(e) {}
        const settings = promptData?.settings || {};
        const settingsTags = [
            settings.lighting, settings.lens_feel, settings.color_grading, settings.mood
        ].filter(Boolean).map(s => s.replace(/-/g, ' ')).join(' &middot; ');

        return `
        <div class="result-card">
            <img src="${img.image_path}" alt="${escapeHtml(direction)}" loading="lazy" class="result-card-img" data-full-src="${img.image_path}">
            <div class="result-card-meta">
                ${refName ? `<span class="ref-label">${escapeHtml(refName)}</span>` : ''}
                <span class="creative-direction">${escapeHtml(direction)}</span>
                ${settingsTags ? `<span class="settings-tags">${settingsTags}</span>` : ''}
            </div>
            <div class="result-card-actions">
                <div class="left">
                    <button class="action-btn ${img.is_favorite ? 'favorited' : ''}" data-action="favorite" data-id="${img.id}" title="Favorite">
                        ${img.is_favorite ? '&#9829;' : '&#9825;'}
                    </button>
                    <a class="action-btn" href="${img.image_path}" download title="Download">&#8595;</a>
                    ${promptData ? `<button class="action-btn" data-action="view-prompt" data-prompt="${encodeURIComponent(promptData.prompt || '')}" title="View prompt">&#128196;</button>` : ''}
                </div>
                <span class="ref-label">${escapeHtml(refName)}</span>
            </div>
        </div>
    `}).join('');

    // Favorite handlers
    grid.querySelectorAll('[data-action="favorite"]').forEach(btn => {
        btn.addEventListener('click', async () => {
            try {
                const result = await api.toggleFavorite(parseInt(btn.dataset.id));
                btn.classList.toggle('favorited', result.is_favorite);
                btn.innerHTML = result.is_favorite ? '&#9829;' : '&#9825;';
            } catch (e) {
                showToast('Error: ' + e.message, true);
            }
        });
    });

    // View prompt handlers
    grid.querySelectorAll('[data-action="view-prompt"]').forEach(btn => {
        btn.addEventListener('click', () => {
            const promptText = decodeURIComponent(btn.dataset.prompt);
            alert(promptText);
        });
    });

    // Image preview click handler
    grid.querySelectorAll('.result-card-img').forEach(img => {
        img.addEventListener('click', () => {
            openImagePreview(img.dataset.fullSrc);
        });
    });
}

function renderEmptyResults() {
    const grid = document.getElementById('results-grid');
    const subtitle = document.getElementById('workspace-subtitle');
    subtitle.textContent = 'Generate images to see results here.';
    grid.className = 'results-grid';
    grid.innerHTML = `
        <div class="empty-state" style="grid-column: 1 / -1;">
            <div class="empty-state-icon">&#127912;</div>
            <h3>No results yet</h3>
            <p>Select reference images and a product, then hit Generate.</p>
        </div>
    `;
}

function renderHistory() {
    const section = document.getElementById('history-section');
    const list = document.getElementById('history-list');

    if (generations.length === 0) {
        section.classList.add('hidden');
        return;
    }

    section.classList.remove('hidden');

    list.innerHTML = generations.map(g => {
        const thumbs = (g.images || []).slice(0, 3).map(img =>
            `<img src="${img.image_path}" alt="thumb" loading="lazy">`
        ).join('');

        const date = new Date(g.created_at).toLocaleDateString('en-US', {
            month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'
        });

        const imgCount = (g.images || []).length;
        const totalLabel = g.total_images
            ? `${imgCount}/${g.total_images} images`
            : `${imgCount} image${imgCount !== 1 ? 's' : ''}`;

        return `
            <div class="history-card ${g.id === currentGenerationId ? 'active' : ''}" data-gen-id="${g.id}">
                <div class="history-thumbs">${thumbs || '<div style="width:40px;height:40px;background:var(--pill-bg);border-radius:4px;"></div>'}</div>
                <div class="history-info">
                    <div class="history-prompt">${escapeHtml(g.prompt)}</div>
                    <div class="history-meta">
                        <span>${totalLabel}</span>
                        <span>${date}</span>
                    </div>
                </div>
                <span class="history-status ${g.status}">${g.status}</span>
                <button class="history-delete" data-del-id="${g.id}" title="Delete">&times;</button>
            </div>
        `;
    }).join('');

    // Click to view results
    list.querySelectorAll('.history-card').forEach(card => {
        card.addEventListener('click', async (e) => {
            if (e.target.classList.contains('history-delete')) return;
            const genId = parseInt(card.dataset.genId);
            try {
                const gen = await api.getGeneration(genId);
                currentGenerationId = genId;
                renderResults(gen);
                renderHistory();
            } catch (err) {
                showToast('Error loading generation', true);
            }
        });
    });

    // Delete handlers
    list.querySelectorAll('.history-delete').forEach(btn => {
        btn.addEventListener('click', async (e) => {
            e.stopPropagation();
            if (!confirm('Delete this generation?')) return;
            try {
                await api.deleteGeneration(parseInt(btn.dataset.delId));
                generations = await api.getGenerations(state.currentClientId);
                renderHistory();

                if (parseInt(btn.dataset.delId) === currentGenerationId) {
                    currentGenerationId = null;
                    const latest = generations.find(g => g.status === 'completed' && g.images.length > 0);
                    if (latest) {
                        currentGenerationId = latest.id;
                        renderResults(latest);
                    } else {
                        renderEmptyResults();
                    }
                }
                showToast('Generation deleted');
            } catch (err) {
                showToast('Error: ' + err.message, true);
            }
        });
    });
}

function openImagePreview(src) {
    const modal = document.getElementById('image-preview-modal');
    const modalImg = document.getElementById('modal-preview-img');
    if (modal && modalImg) {
        modalImg.src = src;
        modal.classList.remove('hidden');
    }
}

function escapeHtml(str) {
    const div = document.createElement('div');
    div.textContent = str || '';
    return div.innerHTML;
}
