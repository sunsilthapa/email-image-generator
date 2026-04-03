/**
 * Centralized API client for the Email Image Generator.
 */

const API = '/api';

async function request(url, options = {}) {
    const res = await fetch(url, {
        headers: { 'Content-Type': 'application/json', ...options.headers },
        ...options
    });
    if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || `HTTP ${res.status}`);
    }
    return res.json();
}

async function upload(url, file, extraFields = {}) {
    const form = new FormData();
    form.append('file', file);
    for (const [k, v] of Object.entries(extraFields)) {
        form.append(k, v);
    }
    const res = await fetch(url, { method: 'POST', body: form });
    if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || `HTTP ${res.status}`);
    }
    return res.json();
}

// -- Clients --
export const getClients = () => request(`${API}/clients`);
export const createClient = (name) => request(`${API}/clients`, {
    method: 'POST', body: JSON.stringify({ name })
});
export const renameClient = (id, name) => request(`${API}/clients/${id}`, {
    method: 'PUT', body: JSON.stringify({ name })
});
export const deleteClient = (id) => request(`${API}/clients/${id}`, { method: 'DELETE' });

// -- Brand Kit --
export const getBrand = (clientId) => request(`${API}/clients/${clientId}/brand`);
export const updateBrand = (clientId, data) => request(`${API}/clients/${clientId}/brand`, {
    method: 'PUT', body: JSON.stringify(data)
});
export const resetBrand = (clientId) => request(`${API}/clients/${clientId}/brand`, { method: 'DELETE' });
export const uploadLogo = (clientId, file) => upload(`${API}/clients/${clientId}/brand/logo`, file);

// -- Assets --
export const getAssets = (clientId) => request(`${API}/clients/${clientId}/assets`);
export const uploadAsset = (clientId, file, name = '') =>
    upload(`${API}/clients/${clientId}/assets/upload`, file, { name });
export const deleteAsset = (clientId, assetId) => request(`${API}/clients/${clientId}/assets/${assetId}`, {
    method: 'DELETE'
});

// -- Templates --
export const getTemplates = (clientId) => request(`${API}/clients/${clientId}/templates`);
export const uploadTemplate = (clientId, file, name = '') =>
    upload(`${API}/clients/${clientId}/templates`, file, { name });
export const deleteTemplate = (clientId, templateId) => request(`${API}/clients/${clientId}/templates/${templateId}`, {
    method: 'DELETE'
});

// -- Generations --
export const startGeneration = (clientId, data) => request(`${API}/clients/${clientId}/generate`, {
    method: 'POST', body: JSON.stringify(data)
});
export const getGenerationStatus = (generationId) => request(`${API}/generations/${generationId}/status`);
export const getGeneration = (generationId) => request(`${API}/generations/${generationId}`);
export const getGenerations = (clientId) => request(`${API}/clients/${clientId}/generations`);
export const toggleFavorite = (imageId) => request(`${API}/generated-images/${imageId}/favorite`, { method: 'PUT' });
export const deleteGeneration = (generationId) => request(`${API}/generations/${generationId}`, { method: 'DELETE' });
