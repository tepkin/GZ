const BASE = '/api/v1';
let on401 = null;
export function setUnauthorizedHandler(fn) { on401 = fn; }
export class ApiError extends Error { constructor(m, s) { super(m); this.status = s; } }
async function req(method, path, body) {
  const opt = { method, headers: {}, credentials: 'same-origin' };
  if (body !== undefined) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
  const r = await fetch(BASE + path, opt);
  if (r.status === 401) { if (on401) on401(); throw new ApiError('Не авторизован', 401); }
  if (!r.ok) {
    let msg = 'Ошибка сервера';
    try { const j = await r.json(); msg = j.detail || j.message || msg; } catch (e) {}
    throw new ApiError(msg, r.status);
  }
  const ct = r.headers.get('content-type') || '';
  if (ct.includes('application/json')) return r.json();
  return r;
}
export const api = {
  get: p => req('GET', p),
  post: (p, b) => req('POST', p, b ?? {}),
  put: (p, b) => req('PUT', p, b ?? {}),
  del: p => req('DELETE', p),
  blob: async p => {
    const r = await fetch(BASE + p, { credentials: 'same-origin' });
    if (r.status === 401) { if (on401) on401(); throw new ApiError('Не авторизован', 401); }
    if (!r.ok) { let msg = 'Нет данных'; try { const j = await r.json(); msg = j.detail || msg; } catch (e) {} throw new ApiError(msg, r.status); }
    return r.blob();
  },
};