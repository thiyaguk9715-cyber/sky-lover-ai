const BASE = '';

async function req(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: options.body instanceof FormData ? undefined : { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {}
    throw new Error(detail);
  }
  return res.json();
}

export const api = {
  getOptions: () => req('/api/options'),
  listProjects: () => req('/api/projects'),
  getProject: (id) => req(`/api/projects/${id}`),
  generatePoetry: (payload) => req('/api/poetry/generate', { method: 'POST', body: JSON.stringify(payload) }),
  previewVoice: (payload) => req('/api/voice/preview', { method: 'POST', body: JSON.stringify(payload) }),
  createProject: (payload) => req('/api/projects', { method: 'POST', body: JSON.stringify(payload) }),
  updateProject: (id, payload) => req(`/api/projects/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  renderProject: (id) => req(`/api/projects/${id}/render`, { method: 'POST' }),
  regenerateScene: (id, idx, payload) =>
    req(`/api/projects/${id}/scenes/${idx}/regenerate`, { method: 'POST', body: JSON.stringify(payload) }),
  uploadMusic: (file) => {
    const fd = new FormData();
    fd.append('file', file);
    return req('/api/music/upload', { method: 'POST', body: fd });
  },
};
