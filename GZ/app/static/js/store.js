import { api } from './api.js';
import { JIRA } from './util.js';

export const prefs = { theme: localStorage.getItem('gz_theme') || 'dark' };
export function setTheme(t) { prefs.theme = t; localStorage.setItem('gz_theme', t); document.documentElement.dataset.theme = t; }

export const S = { me: null, mgmts: [], tasks: [], plans: {}, users: [], deleted: [], preview: null, dbPath: '' };
let WT = {};

export const session = () => S.me;
export const isAdmin = () => !!(S.me && S.me.is_admin);
export const mgmt = () => S.mgmts.find(m => m.code === (S.me && S.me.management_code)) || S.mgmts[0] || { code: 'ur', name: 'Развития', table: 'tasks_ur' };
export const mgmtName = () => mgmt().name;
export const mgmtNameByTable = t => (S.mgmts.find(m => m.table === t) || {}).name || t;
export const tasks = () => S.tasks;
export const canEdit = t => isAdmin() || (t.user === (S.me || {}).username);

export async function loadPreview() { try { S.preview = await api.get('/auth/preview'); } catch (e) { S.preview = null; } }
export async function login(u, p, remember) {
  const r = await api.post('/auth/login', { username: u, password: p, remember });
  if (r.ok) await afterAuth();
  return r;
}
export async function afterAuth() {
  S.me = await api.get('/auth/me');
  S.mgmts = await api.get('/managements');
  await Promise.all([loadTasks(), loadPlans()]);
}
export async function logout() {
  try { await api.post('/auth/logout'); } catch (e) {}
  S.me = null; S.tasks = []; S.plans = {}; S.users = []; S.deleted = []; WT = {};
}
export async function loadTasks() { S.tasks = await api.get('/tasks'); }
export async function loadPlans() { S.plans = await api.get('/plans'); }
export async function loadUsers() { S.users = await api.get('/admin/users'); }
export async function loadDeleted(q = '') { S.deleted = await api.get('/journal/deleted' + (q ? '?q=' + encodeURIComponent(q) : '')); }
export async function loadDbPath() { const r = await api.get('/admin/db-path'); S.dbPath = r.path; return r.path; }
export async function switchMgmt(code) {
  const r = await api.post('/session/management', { code });
  if (r.ok) { S.me = await api.get('/auth/me'); WT = {}; await Promise.all([loadTasks(), loadPlans()]); }
  return r;
}
export async function workTypes(pok) {
  const key = mgmt().code + '|' + pok;
  if (WT[key]) return WT[key];
  const list = await api.get('/work-types?pokazatel=' + encodeURIComponent(pok));
  WT[key] = list;
  return list;
}
export async function createTask(data) {
  const r = await api.post('/tasks', data);
  if (r.ok) await loadTasks();
  return r;
}
export async function updateTask(id, data) {
  const i = S.tasks.findIndex(t => t.id === id);
  const snap = i > -1 ? { ...S.tasks[i] } : null;
  if (i > -1) Object.assign(S.tasks[i], data, { link: JIRA + data.number });
  let r;
  try { r = await api.put('/tasks/' + id, data); }
  catch (e) { if (snap && i > -1) S.tasks[i] = snap; throw e; }
  if (!r.ok) { if (snap && i > -1) S.tasks[i] = snap; }
  else await loadTasks();
  return r;
}
export async function deleteTasks(ids) {
  const removed = S.tasks.filter(t => ids.includes(t.id));
  S.tasks = S.tasks.filter(t => !ids.includes(t.id));
  const failed = [];
  for (const id of ids) {
    try { const r = await api.del('/tasks/' + id); if (!r.ok) failed.push(id); }
    catch (e) { failed.push(id); }
  }
  if (failed.length) {
    S.tasks = S.tasks.concat(removed.filter(t => failed.includes(t.id)));
    S.tasks.sort((a, b) => String(b.date).localeCompare(String(a.date)));
  }
  return { removed: removed.length - failed.length, failed };
}
export function isDuplicate(data, excludeId) {
  return S.tasks.find(t => t.id !== excludeId && ['number', 'name', 'description', 'work_type', 'date', 'pokazatel'].every(k => (t[k] ?? null) === (data[k] ?? null)));
}