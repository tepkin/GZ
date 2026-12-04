import { $, $$, esc, ic } from './util.js';
import { api, setUnauthorizedHandler } from './api.js';
import * as store from './store.js';
import { initUI, toast, overlayStack, calOpen, closePop } from './ui.js';
import { renderLogin } from './views/login.js';
import * as dashboard from './views/dashboard.js';
import * as registry from './views/registry.js';
import * as taskform from './views/taskform.js';
import * as admin from './views/admin.js';

let currentView = 'dashboard';
const VIEWS = {
  dashboard: { t: 'Дашборд', s: 'аналитика по показателям', i: 'dash', mod: dashboard },
  registry: { t: 'Реестр задач', s: 'учёт работ управления', i: 'table', mod: registry },
  newtask: { t: 'Новая задача', s: 'внесение записи в реестр', i: 'plus', mod: taskform },
  admin: { t: 'Администрирование', s: 'пользователи · журнал · планы · БД', i: 'shield', mod: admin },
};

function navBtn(v) { const d = VIEWS[v]; return '<button class="sb-item' + (currentView === v ? ' on' : '') + '" data-nav="' + v + '">' + ic(d.i) + '<span>' + d.t + '</span></button>'; }

function renderShell() {
  const m = store.S.me;
  $('#sidebar').innerHTML =
    '<div class="sb-head"><div class="brand-mark">' + ic('logo') + '</div><div><b style="font-size:16px;font-weight:800">ГЗ · Трекер</b><small style="display:block;font-size:10px;color:var(--muted);font-weight:700;letter-spacing:.12em;text-transform:uppercase">АСУ ЕИРЦ · ГЗ</small></div></div>' +
    '<nav class="sb-nav"><div class="sb-label">Рабочее пространство</div>' +
    navBtn('dashboard') + navBtn('registry') + navBtn('newtask') +
    (store.isAdmin() ? '<div class="sb-label">Управление</div>' + navBtn('admin') : '') +
    '</nav><div class="sb-foot"><div class="sb-user"><div class="avatar">' + esc(m.username.slice(0, 2).toUpperCase()) + '</div><b>@' + esc(m.username) + '</b>' +
    '<button class="btn-icon" style="margin-left:auto;width:32px;height:32px" data-action="logout" title="Выход">' + ic('logout') + '</button></div>' +
    '<div class="proto-tag">учёт работ управлений</div></div>';
  $('#topbar').innerHTML =
    '<button class="btn-icon hamburger" data-action="sb-open">' + ic('menu') + '</button>' +
    '<div class="tb-title"><b id="tbTitle"></b><span id="tbSub"></span></div><div class="tb-spacer"></div>' +
    '<div class="mgmt-sel">' + ic('layers') + '<span class="mgmt-word">Управление</span><select id="mgmtSel" title="Управление">' + store.S.mgmts.map(x => '<option value="' + x.code + '"' + (x.code === store.mgmt().code ? ' selected' : '') + '>' + esc(x.name) + '</option>').join('') + '</select></div>' +
    '<button class="btn-icon" data-action="refresh" title="Обновить данные">' + ic('refresh') + '</button>' +
    '<button class="btn-icon" data-action="theme" title="Сменить тему">' + ic(store.prefs.theme === 'dark' ? 'sun' : 'moon') + '</button>';
  $('#mgmtSel').onchange = async e => {
    const code = e.target.value;
    if (code === store.mgmt().code) return;
    const prev = store.mgmt().code;
    let r;
    try { r = await store.switchMgmt(code); } catch (err) { r = { ok: false, message: err.message }; }
    if (!r.ok) { e.target.value = prev; toast('err', 'Переключение не выполнено', r.message); return; }
    registry.resetState();
    renderShell(); route(currentView, true);
    toast('info', 'Переключено на: ' + store.mgmtName(), 'Записей в управлении: ' + store.tasks().length);
  };
}

function route(v, force) {
  if (!store.S.me) { renderLogin(enterApp); return; }
  if (v === 'admin' && !store.isAdmin()) { toast('err', 'Доступ запрещён', 'Раздел доступен только администраторам'); v = 'dashboard'; }
  const prev = VIEWS[currentView] && VIEWS[currentView].mod;
  if (prev && prev.destroy) prev.destroy();
  currentView = v; location.hash = '#/' + v;
  $$('.sb-item').forEach(b => b.classList.toggle('on', b.dataset.nav === v));
  $('#tbTitle').textContent = VIEWS[v].t; $('#tbSub').textContent = 'Управление ' + store.mgmtName() + ' · ' + VIEWS[v].s;
  closePop();
  const root = $('#view'); root.classList.remove('view'); void root.offsetWidth; root.classList.add('view');
  const mod = VIEWS[v].mod;
  const p = mod.render(root);
  if (p && p.catch) p.catch(e => toast('err', 'Ошибка раздела', e.message));
  $('#sidebar').classList.remove('open'); $('#sbScrim').classList.remove('on');
  window.scrollTo({ top: 0 });
}

function enterApp() {
  $('#login').style.display = 'none'; $('#shell').classList.add('on');
  renderShell();
  const h = (location.hash || '#/dashboard').replace('#/', '');
  route(VIEWS[h] ? h : 'dashboard');
}

function doLogout() {
  store.logout();
  Object.values(VIEWS).forEach(v => { if (v.mod.destroy) v.mod.destroy(); if (v.mod.resetState) v.mod.resetState(); });
  $('#shell').classList.remove('on');
  renderLogin(enterApp);
  toast('info', 'Вы вышли из системы');
}

document.addEventListener('click', async e => {
  const nav = e.target.closest('[data-nav]');
  if (nav) { route(nav.dataset.nav); return; }
  const a = e.target.closest('[data-action]');
  if (!a) return;
  const act = a.dataset.action;
  if (act === 'sb-open') { $('#sidebar').classList.add('open'); $('#sbScrim').classList.add('on'); }
  else if (act === 'sb-close') { $('#sidebar').classList.remove('open'); $('#sbScrim').classList.remove('on'); }
  else if (act === 'theme') {
    store.setTheme(store.prefs.theme === 'dark' ? 'light' : 'dark');
    a.innerHTML = ic(store.prefs.theme === 'dark' ? 'sun' : 'moon');
    if (currentView === 'dashboard') dashboard.refreshDash();
    toast('info', 'Тема: ' + (store.prefs.theme === 'dark' ? 'тёмная' : 'светлая'));
  }
  else if (act === 'refresh') {
    const s = a.querySelector('svg'); if (s) s.classList.add('spin');
    try { await Promise.all([store.loadTasks(), store.loadPlans()]); } catch (err) {}
    setTimeout(() => route(currentView, true), 320);
    toast('info', 'Данные обновлены');
  }
  else if (act === 'logout') doLogout();
});

window.addEventListener('hashchange', () => { const h = (location.hash || '').replace('#/', ''); if (store.S.me && VIEWS[h] && h !== currentView) route(h); });
window.addEventListener('resize', () => dashboard.resizeCharts());

setUnauthorizedHandler(() => { if (store.S.me) { store.S.me = null; doLogout(); } });

initUI();
store.setTheme(store.prefs.theme);
(async () => {
  try { await store.afterAuth(); enterApp(); }
  catch (e) { await store.loadPreview(); renderLogin(enterApp); }
})();