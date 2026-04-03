/**
 * Main application entry point.
 * Manages global state, tab routing, and client selection.
 */

import * as api from './api.js';
import { initBrandSetup, loadBrandSetup } from './components/brandSetup.js';
import { initTemplates, loadTemplates } from './components/templates.js';
import { initGenerate, loadGenerate } from './components/generate.js';

// -- Global State --
export const state = {
    currentClientId: null,
    currentTab: 'generate',
    clients: [],
};

// -- Toast --
let toastTimer = null;
export function showToast(message, isError = false) {
    const toast = document.getElementById('toast');
    toast.textContent = message;
    toast.className = 'toast show' + (isError ? ' error' : '');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toast.className = 'toast hidden'; }, 3000);
}

// -- Client Selector --
const clientSelect = document.getElementById('client-select');

async function loadClients() {
    try {
        state.clients = await api.getClients();
        renderClientSelect();
        if (state.clients.length > 0) {
            // Ensure we have a valid client ID
            if (!state.currentClientId || !state.clients.find(c => c.id === state.currentClientId)) {
                state.currentClientId = state.clients[0].id;
            }
            clientSelect.value = String(state.currentClientId);
            await onClientChange();
        }
    } catch (e) {
        console.error('Failed to load clients:', e);
    }
}

function renderClientSelect() {
    clientSelect.innerHTML = state.clients.map(c =>
        `<option value="${c.id}">${c.name}</option>`
    ).join('');
}

clientSelect.addEventListener('change', () => {
    state.currentClientId = parseInt(clientSelect.value);
    onClientChange();
});

async function onClientChange() {
    if (!state.currentClientId) return;
    await loadTabData();
}

// -- Tab Navigation --
const tabButtons = document.querySelectorAll('.tab-btn');
const tabContents = document.querySelectorAll('.tab-content');

tabButtons.forEach(btn => {
    btn.addEventListener('click', () => {
        const tab = btn.dataset.tab;
        state.currentTab = tab;

        tabButtons.forEach(b => b.classList.remove('active'));
        btn.classList.add('active');

        tabContents.forEach(tc => tc.classList.remove('active'));
        document.getElementById(`tab-${tab}`).classList.add('active');

        loadTabData();
    });
});

async function loadTabData() {
    if (!state.currentClientId) {
        console.warn('[app] loadTabData skipped — no client ID');
        return;
    }
    console.log(`[app] Loading tab: ${state.currentTab} for client ${state.currentClientId}`);
    try {
        switch (state.currentTab) {
            case 'generate':
                await loadGenerate();
                break;
            case 'templates':
                await loadTemplates();
                break;
            case 'brand-setup':
                await loadBrandSetup();
                break;
        }
        console.log(`[app] Tab ${state.currentTab} loaded OK`);
    } catch (e) {
        console.error('[app] Failed to load tab data:', e);
    }
}

// -- Client Management Buttons --
document.getElementById('btn-new-client').addEventListener('click', async () => {
    const name = prompt('Enter new client name:');
    if (!name) return;
    try {
        const client = await api.createClient(name.trim());
        state.currentClientId = client.id;
        await loadClients();
        showToast(`Client "${name.trim()}" created`);
    } catch (e) {
        showToast('Error: ' + e.message, true);
    }
});

document.getElementById('btn-rename-client').addEventListener('click', async () => {
    if (!state.currentClientId) return;
    const current = state.clients.find(c => c.id === state.currentClientId);
    const name = prompt('Rename client:', current?.name || '');
    if (!name) return;
    try {
        await api.renameClient(state.currentClientId, name.trim());
        await loadClients();
        showToast('Client renamed');
    } catch (e) {
        showToast('Error: ' + e.message, true);
    }
});

document.getElementById('btn-delete-client').addEventListener('click', async () => {
    if (!state.currentClientId) return;
    const current = state.clients.find(c => c.id === state.currentClientId);
    if (!confirm(`Delete client "${current?.name}"? This will delete all data.`)) return;
    try {
        await api.deleteClient(state.currentClientId);
        state.currentClientId = null;
        await loadClients();
        showToast('Client deleted');
    } catch (e) {
        showToast('Error: ' + e.message, true);
    }
});

// -- Initialize --
// type="module" scripts are deferred — DOM is already ready when this runs.
(async function init() {
    try {
        initBrandSetup();
    } catch (e) {
        console.error('[init] initBrandSetup failed:', e);
    }
    try {
        initTemplates();
    } catch (e) {
        console.error('[init] initTemplates failed:', e);
    }
    try {
        initGenerate();
    } catch (e) {
        console.error('[init] initGenerate failed:', e);
    }
    try {
        await loadClients();
    } catch (e) {
        console.error('[init] loadClients failed:', e);
    }
})();
