import { $, $$, esc, ic, fmt, parseRu, clock, POKS } from '../util.js';
import * as store from '../store.js';
import { toast, confirmDlg, openPop, closePop, openCalendar, maskDate, overlayStack, calOpen } from '../ui.js';
import { openTaskModal } from './taskform.js';
import { openReport } from './reports.js';

const TEXT_OPS = [['eq', 'Равно', 'eq'], ['ne', 'Не равно', 'ne'], ['contains', 'Содержит', 'contains'], ['startswith', 'Начинается с', 'starts'], ['endswith', 'Заканчивается на', 'ends'], ['notcontains', 'Не содержит', 'ncontains'], ['notstartswith', 'Не начинается с', 'nstarts'], ['notendswith', 'Не заканчивается на', 'nends']];
const DATE_OPS = [['eq', 'Равно', '='], ['ne', 'Не равно', '≠'], ['gt', 'Позже (больше)', '>'], ['lt', 'Раньше (меньше)', '<'], ['gte', 'Не раньше (≥)', '≥'], ['lte', 'Не позже (≤)', '≤']];
const COLS = [['number', 'Номер', 120], ['name', 'Название', 220], ['description', 'Описание', 360], ['pokazatel', 'Показатель', 122], ['work_type', 'Тип работы', 300], ['date', 'Дата', 152], ['user', 'Пользователь', 132]];

let regState = null, regTimer = null;
export function resetState() { regState = null; }
export function destroy() { clearInterval(regTimer); regTimer = null; }
function newRegState() {
  const filters = {};
  COLS.forEach(([k]) => { filters[k] = { op: k === 'date' ? 'eq' : 'contains', value: '' }; });
  return { filters, sort: { key: null, dir: null }, page: 1, perPage: 10, sel: new Set(), widths: Object.fromEntries(COLS.map(c => [c[0], c[2]])) };
}
function applyTextOp(cv, op, fv) {
  cv = String(cv ?? '').toLowerCase().trim(); fv = String(fv ?? '').toLowerCase().trim();
  if (!fv) return true;
  switch (op) { case 'eq': return cv === fv; case 'ne': return cv !== fv; case 'contains': return cv.includes(fv);
    case 'startswith': return cv.startsWith(fv); case 'endswith': return cv.endsWith(fv);
    case 'notcontains': return !cv.includes(fv); case 'notstartswith': return !cv.startsWith(fv); case 'notendswith': return !cv.endsWith(fv); default: return true; }
}
function applyDateOp(cvIso, op, fvIso) {
  if (!fvIso) return true;
  const a = String(cvIso || '').slice(0, 10);
  switch (op) { case 'eq': return a === fvIso; case 'ne': return a !== fvIso; case 'gt': return a > fvIso; case 'lt': return a < fvIso; case 'gte': return a >= fvIso; case 'lte': return a <= fvIso; default: return true; }
}
function regRows() {
  const f = regState.filters;
  let rows = store.tasks().filter(t => COLS.every(([k]) => {
    const fl = f[k];
    if (k === 'date') { const fv = parseRu(fl.value); return applyDateOp(t.date, fl.op, fv); }
    if (k === 'pokazatel') return !fl.value || applyTextOp(t.pokazatel || '', fl.op, fl.value);
    const vals = { number: t.number, name: t.name, description: t.description, work_type: t.work_type, user: t.user };
    const active = fl.value.length >= 3 || fl.value.length === 0;
    return !active || applyTextOp(vals[k] || '', fl.op, fl.value);
  }));
  const s = regState.sort;
  const cmp = (a, b) => {
    let r;
    if (s.key === 'date') r = String(a.date).localeCompare(String(b.date));
    else if (s.key === 'number') r = String(a.number).localeCompare(String(b.number), 'ru', { numeric: true });
    else r = String(a[s.key] ?? '').localeCompare(String(b[s.key] ?? ''), 'ru');
    return s.dir === 'asc' ? r : -r;
  };
  rows.sort(s.key ? cmp : (a, b) => String(b.date).localeCompare(String(a.date)));
  return rows;
}
function firstDir(k) { return k === 'date' ? 'desc' : 'asc'; }
function pageRows() {
  const rows = regRows();
  if (!regState.perPage) return rows;
  const st = (regState.page - 1) * regState.perPage;
  return rows.slice(st, st + regState.perPage);
}

export function render(root) {
  if (!regState) regState = newRegState();
  root.innerHTML =
    '<div class="page-head"><div><h2>Реестр задач · ' + esc(store.mgmtName()) + '</h2><p>Клик по строке — карточка задачи · текстовые фильтры от 3 символов · дата — маска и операторы сравнения · ширина колонок тянется за край</p></div>' +
    '<div class="head-actions">' +
    '<button class="btn btn-g btn-sm" data-reg-reset>' + ic('undo') + ' Сбросить фильтры</button>' +
    '<button class="btn btn-g btn-sm" data-report>' + ic('download') + ' Отчёт за период</button>' +
    '<button class="btn btn-p btn-sm" data-nav="newtask">' + ic('plus') + ' Добавить</button>' +
    '</div></div>' +
    '<div class="card"><div class="tbl-toolbar"><span class="tbl-count" id="regCount"></span><span class="grow"></span>' +
    '<span class="hint">автообновление · <span id="regUpd" class="mono"></span></span></div>' +
    '<div class="bulkbar" id="bulkbar"></div>' +
    '<div class="tbl-wrap"><table class="reg"><thead><tr>' +
    '<th style="width:44px"><input type="checkbox" class="ck" id="ckAll" title="Выбрать страницу"></th>' +
    COLS.map(([k, l]) => '<th data-col="' + k + '" style="width:' + regState.widths[k] + 'px;position:relative"><div class="th-top" data-sort="' + k + '"><span class="sort-ind" data-si="' + k + '"></span>' + l + '</div><div class="th-filter">' +
      '<button class="op-btn" data-op="' + k + '" title="Оператор фильтра"></button>' +
      (k === 'pokazatel'
        ? '<span class="f-wrap"><select data-fcol="pokazatel"><option value="">Все</option>' + POKS.map(p => '<option>' + p + '</option>').join('') + '</select></span>'
        : '<span class="f-wrap' + (regState.filters[k].value ? ' has' : '') + '"><input data-fcol="' + k + '" placeholder="' + (k === 'date' ? 'дд.мм.гггг' : 'Фильтр…') + '"' + (k === 'date' ? ' inputmode="numeric"' : '') + '><button class="f-x" data-fx="' + k + '" title="Очистить">' + ic('x') + '</button></span>' +
          (k === 'date' ? '<button class="f-cal" data-fcal="date" title="Календарь">' + ic('cal') + '</button>' : '')) +
      '</div><span class="grip" data-grip="' + k + '"></span></th>').join('') +
    '</tr></thead><tbody id="regBody"></tbody></table></div>' +
    '<div class="pager" id="regPager"></div></div>';
  COLS.forEach(([k]) => {
    const fl = regState.filters[k];
    const inp = root.querySelector('[data-fcol="' + k + '"]'); if (inp) inp.value = fl.value;
    const ob = root.querySelector('[data-op="' + k + '"]');
    if (ob) ob.innerHTML = k === 'date' ? (DATE_OPS.find(o => o[0] === fl.op) || DATE_OPS[0])[2] : ic((TEXT_OPS.find(o => o[0] === fl.op) || TEXT_OPS[2])[2]);
  });
  root.querySelector('#ckAll').onchange = e => { pageRows().forEach(t => { if (store.canEdit(t)) { e.target.checked ? regState.sel.add(t.id) : regState.sel.delete(t.id); } }); updateRegistry(); };
  $$('[data-fcol]', root).forEach(inp => {
    const k = inp.dataset.fcol;
    const h = e => {
      if (k === 'date') maskDate(inp, e);
      regState.filters[k].value = inp.value.trim();
      const w = inp.closest('.f-wrap'); if (w) w.classList.toggle('has', !!inp.value);
      regState.page = 1; updateRegistry();
    };
    inp.addEventListener('input', h); inp.addEventListener('change', h);
  });
  $$('[data-fx]', root).forEach(b => b.onclick = () => {
    const k = b.dataset.fx; regState.filters[k].value = '';
    const inp = root.querySelector('[data-fcol="' + k + '"]'); if (inp) { inp.value = ''; inp.classList.remove('err'); inp.closest('.f-wrap').classList.remove('has'); }
    regState.page = 1; updateRegistry();
  });
  const fcal = root.querySelector('[data-fcal="date"]');
  if (fcal) fcal.onclick = () => openCalendar(parseRu(regState.filters.date.value), v => {
    regState.filters.date.value = fmt(v);
    const inp = root.querySelector('[data-fcol="date"]'); if (inp) { inp.value = fmt(v); inp.classList.remove('err'); inp.closest('.f-wrap').classList.add('has'); }
    regState.page = 1; updateRegistry();
  });
  $$('[data-sort]', root).forEach(el => el.onclick = () => {
    const k = el.dataset.sort, s = regState.sort, fd = firstDir(k);
    if (s.key !== k) regState.sort = { key: k, dir: fd };
    else if (s.dir === fd) regState.sort = { key: k, dir: fd === 'asc' ? 'desc' : 'asc' };
    else regState.sort = { key: null, dir: null };
    updateRegistry();
  });
  $$('[data-op]', root).forEach(b => b.onclick = e => {
    e.stopPropagation(); const k = b.dataset.op;
    const ops = k === 'date' ? DATE_OPS : TEXT_OPS;
    openPop(b, '<div class="p-title">Оператор · ' + COLS.find(c => c[0] === k)[1] + '</div>' + ops.map(([v, l, i]) => '<button data-opv="' + v + '" class="' + (regState.filters[k].op === v ? 'on' : '') + '">' + (k === 'date' ? '<span class="mono" style="width:15px;text-align:center">' + i + '</span>' : ic(i)) + ' ' + l + '</button>').join(''),
      pop => { $$('button', pop).forEach(x => x.onclick = () => { regState.filters[k].op = x.dataset.opv;
        b.innerHTML = k === 'date' ? DATE_OPS.find(o => o[0] === x.dataset.opv)[2] : ic(TEXT_OPS.find(o => o[0] === x.dataset.opv)[2]);
        regState.page = 1; closePop(); updateRegistry(); }); });
  });
  $$('[data-grip]', root).forEach(g => {
    g.addEventListener('mousedown', e => {
      e.preventDefault(); e.stopPropagation();
      const th = g.closest('th'), k = g.dataset.grip, sx = e.clientX, sw = th.offsetWidth;
      g.classList.add('act');
      const mv = ev => { const w = Math.max(90, sw + ev.clientX - sx); th.style.width = w + 'px'; regState.widths[k] = w; };
      const up = () => { g.classList.remove('act'); document.removeEventListener('mousemove', mv); document.removeEventListener('mouseup', up); };
      document.addEventListener('mousemove', mv); document.addEventListener('mouseup', up);
    });
  });
  root.querySelector('[data-reg-reset]').onclick = () => { regState = newRegState(); render(root); toast('info', 'Фильтры сброшены'); };
  root.querySelector('[data-report]').onclick = () => openReport();
  updateRegistry();
  regTimer = setInterval(async () => {
    const ae = document.activeElement;
    if (overlayStack.length || calOpen() || (ae && ae.closest && ae.closest('thead'))) return;
    try { await store.loadTasks(); } catch (e) { return; }
    updateRegistry();
  }, 5000);
}

export function updateRegistry() {
  const rows = regRows(), total = rows.length;
  const pages = regState.perPage ? Math.max(1, Math.ceil(total / regState.perPage)) : 1;
  if (regState.page > pages) regState.page = pages;
  const pr = pageRows();
  const body = $('#regBody'); if (!body) return;
  if (!total) { body.innerHTML = '<tr><td colspan="8"><div class="empty">' + ic('inbox') + '<b>Записей не найдено</b>Измените фильтры или добавьте первую задачу управления</div></td></tr>'; }
  else body.innerHTML = pr.map(t => {
    const sel = regState.sel.has(t.id);
    return '<tr data-row="' + t.id + '" class="' + (sel ? 'sel' : '') + '">' +
      '<td><input type="checkbox" class="ck" data-ck="' + t.id + '"' + (sel ? ' checked' : '') + (store.canEdit(t) ? '' : ' disabled title="Чужая запись"') + '></td>' +
      '<td class="td-num">' + esc(t.number) + '</td><td class="td-name">' + esc(t.name) + '</td>' +
      '<td class="td-desc">' + esc(t.description || '') + '</td>' +
      '<td><span class="chip ' + (t.pokazatel === POKS[1] ? 'chip-p2' : 'chip-p1') + '">' + esc(t.pokazatel || '—') + '</span></td>' +
      '<td class="td-desc">' + esc(t.work_type || '—') + '</td>' +
      '<td class="td-date">' + fmt(t.date) + '</td><td><span class="chip chip-mut">' + ic('user') + ' ' + esc(t.user || '—') + '</span></td></tr>';
  }).join('');
  $$('#regBody [data-ck]').forEach(c => c.onclick = e => { e.stopPropagation(); const id = +c.dataset.ck; c.checked ? regState.sel.add(id) : regState.sel.delete(id); updateRegistry(); });
  $$('#regBody [data-row]').forEach(tr => tr.onclick = () => openTaskModal(+tr.dataset.row));
  COLS.forEach(([k]) => {
    const si = document.querySelector('#view [data-si="' + k + '"]'); if (!si) return;
    const s = regState.sort;
    si.textContent = s.key === k ? (s.dir === 'asc' ? '↑' : '↓') : (!s.key && k === 'date' ? '↓' : '');
  });
  const ck = $('#ckAll'); if (ck) ck.checked = !!(pr.length && pr.every(t => !store.canEdit(t) || regState.sel.has(t.id)));
  $('#regCount').innerHTML = 'Показано <b>' + pr.length + '</b> из <b>' + total + '</b> · всего в управлении <b>' + store.tasks().length + '</b>';
  $('#regUpd').textContent = clock();
  const bb = $('#bulkbar');
  if (regState.sel.size) { bb.classList.add('on'); bb.innerHTML = ic('check') + ' Выбрано: <b class="mono">' + regState.sel.size + '</b><span style="flex:1"></span><button class="btn btn-d btn-sm" data-bulk-del>' + ic('trash') + ' Удалить выбранные</button><button class="btn btn-g btn-sm" data-bulk-clear>Снять выделение</button>';
    bb.querySelector('[data-bulk-clear]').onclick = () => { regState.sel.clear(); updateRegistry(); };
    bb.querySelector('[data-bulk-del]').onclick = () => { const ids = [...regState.sel]; confirmDlg('Удалить выбранные записи (' + ids.length + ')?', 'Записи будут удалены из реестра управления «' + store.mgmtName() + '» и перенесены в журнал удалённых.', () => performDelete(ids)); };
  }
  else bb.classList.remove('on');
  let pg = '<span class="tbl-count">Строк на странице:</span><select class="inp" id="perPage" style="width:86px;padding:6px 26px 6px 10px">' + [10, 25, 50].map(n => '<option value="' + n + '"' + (n === regState.perPage ? ' selected' : '') + '>' + n + '</option>').join('') + '<option value="0"' + (!regState.perPage ? ' selected' : '') + '>Все</option></select><span style="flex:1"></span>';
  if (regState.perPage) {
    pg += '<button class="pg-btn" data-pg="prev"' + (regState.page === 1 ? ' disabled' : '') + '>' + ic('chev-l') + '</button>';
    const win = []; for (let p = 1; p <= pages; p++) { if (p === 1 || p === pages || Math.abs(p - regState.page) <= 1) win.push(p); else if (win[win.length - 1] !== '…') win.push('…'); }
    win.forEach(p => { pg += p === '…' ? '<span class="faint">…</span>' : '<button class="pg-btn' + (p === regState.page ? ' on' : '') + '" data-pg="' + p + '">' + p + '</button>'; });
    pg += '<button class="pg-btn" data-pg="next"' + (regState.page === pages ? ' disabled' : '') + '>' + ic('chev-r') + '</button>';
  } else pg += '<span class="tbl-count">все записи на одной странице</span>';
  $('#regPager').innerHTML = pg;
  $('#perPage').onchange = e => { regState.perPage = +e.target.value; regState.page = 1; updateRegistry(); };
  $$('#regPager [data-pg]').forEach(b => b.onclick = () => { const v = b.dataset.pg;
    if (v === 'prev') regState.page--; else if (v === 'next') regState.page++; else regState.page = +v; updateRegistry(); });
}

async function performDelete(ids) {
  const res = await store.deleteTasks(ids);
  ids.forEach(id => regState && regState.sel.delete(id));
  if ($('#regBody')) updateRegistry();
  if (res.failed.length) toast('err', 'Удалено не всё', 'Не удалось удалить записей: ' + res.failed.length);
  else toast('ok', 'Удалено записей: ' + res.removed, 'Записи перенесены в журнал удалённых (Администрирование)');
}