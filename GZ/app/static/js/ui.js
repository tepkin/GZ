import { $, $$, esc, ic, iso, fmt, parseRu, today } from './util.js';

export function toast(type, title, msg, act) {
  const colors = { ok: 'var(--ok)', warn: 'var(--warn)', err: 'var(--danger)', info: 'var(--info)' };
  const icons = { ok: 'check', warn: 'alert', err: 'alert', info: 'info' };
  const life = act ? 6000 : 4200;
  const el = document.createElement('div'); el.className = 'toast'; el.style.setProperty('--tc', colors[type] || colors.info);
  el.innerHTML = ic(icons[type] || 'info') + '<div style="min-width:0"><b>' + esc(title) + '</b>' + (msg ? '<p>' + esc(msg) + '</p>' : '') +
    (act ? '<div class="t-act"><button class="btn btn-g btn-sm" data-t-act>' + esc(act.label) + '</button></div>' : '') +
    '</div><button class="t-x" data-t-x>' + ic('x') + '</button><i class="t-bar" style="animation-duration:' + life + 'ms"></i>';
  $('#toasts').appendChild(el);
  const kill = () => { el.classList.add('out'); setTimeout(() => el.remove(), 260); };
  const tm = setTimeout(kill, life);
  el.querySelector('[data-t-x]').onclick = () => { clearTimeout(tm); kill(); };
  if (act) el.querySelector('[data-t-act]').onclick = () => { clearTimeout(tm); kill(); act.fn(); };
}

export const overlayStack = [];
export function closeTop() { const top = overlayStack.pop(); if (top) top.close(); }
export function openModal(html, opts = {}) {
  const scrim = document.createElement('div'); scrim.className = 'scrim';
  const wrap = document.createElement('div'); wrap.className = 'modal';
  wrap.innerHTML = '<div class="modal-box' + (opts.wide ? ' wide' : '') + '" role="dialog" aria-modal="true">' + html + '</div>';
  $('#overlays').append(scrim, wrap);
  const close = () => { scrim.remove(); wrap.remove(); const i = overlayStack.indexOf(rec); if (i > -1) overlayStack.splice(i, 1); if (opts.onClose) opts.onClose(); };
  const rec = { close }; overlayStack.push(rec);
  if (!opts.persistent) scrim.onclick = close;
  wrap.addEventListener('click', e => { if (e.target.closest('[data-close]')) close(); });
  if (opts.mount) opts.mount(wrap.firstElementChild, close);
  return close;
}
export function confirmDlg(title, text, onYes, yesLabel = 'Удалить') {
  openModal('<h3>' + esc(title) + '</h3><p class="m-sub">' + esc(text) + '</p><div class="m-actions"><button class="btn btn-g" data-close>Отмена</button><button class="btn btn-d" data-yes>' + ic('trash') + ' ' + esc(yesLabel) + '</button></div>',
    { mount(box, close) { box.querySelector('[data-yes]').onclick = () => { close(); onYes(); }; } });
}

let popEl = null;
export function closePop() { if (popEl) { popEl.remove(); popEl = null; document.removeEventListener('click', popOut); } }
export function openPop(anchor, html, mount) {
  closePop();
  popEl = document.createElement('div'); popEl.className = 'popover'; popEl.innerHTML = html; document.body.appendChild(popEl);
  const r = anchor.getBoundingClientRect();
  popEl.style.left = Math.max(8, Math.min(r.left, window.innerWidth - popEl.offsetWidth - 10)) + 'px';
  popEl.style.top = (r.bottom + 6 + popEl.offsetHeight > window.innerHeight ? Math.max(8, r.top - popEl.offsetHeight - 6) : r.bottom + 6) + 'px';
  if (mount) mount(popEl);
  setTimeout(() => document.addEventListener('click', popOut), 0);
}
function popOut(e) { if (popEl && !popEl.contains(e.target)) closePop(); }

let calRec = null;
export const calOpen = () => !!calRec;
export function openCalendar(valueIso, onPick) {
  if (calRec) return;
  let view = valueIso ? new Date(valueIso + 'T00:00:00') : today();
  let sel = valueIso || null;
  const M = ['Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь', 'Июль', 'Август', 'Сентябрь', 'Октябрь', 'Ноябрь', 'Декабрь'];
  const close = openModal('<div class="cal"><div class="cal-head"><button class="btn-icon" data-cal-prev style="width:30px;height:30px">' + ic('chev-l') + '</button><b data-cal-title></b><button class="btn-icon" data-cal-next style="width:30px;height:30px">' + ic('chev-r') + '</button></div><div class="cal-grid" data-cal-grid></div><div class="cal-foot"><button class="btn btn-g btn-sm" data-cal-today>' + ic('cal') + ' Сегодня</button><button class="btn btn-g btn-sm" data-close>Отмена</button></div></div>',
    {
      persistent: true, onClose() { calRec = null; },
      mount(box, cl) {
        const grid = box.querySelector('[data-cal-grid]'), title = box.querySelector('[data-cal-title]');
        function draw() {
          title.textContent = M[view.getMonth()] + ' ' + view.getFullYear();
          const first = new Date(view.getFullYear(), view.getMonth(), 1);
          const shift = (first.getDay() + 6) % 7;
          const dim = new Date(view.getFullYear(), view.getMonth() + 1, 0).getDate();
          const prevDim = new Date(view.getFullYear(), view.getMonth(), 0).getDate();
          let h = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'].map(d => '<div class="cal-dow">' + d + '</div>').join('');
          for (let i = shift - 1; i >= 0; i--) h += '<div class="cal-day dim">' + (prevDim - i) + '</div>';
          const tIso = iso(today());
          for (let d = 1; d <= dim; d++) { const di = iso(new Date(view.getFullYear(), view.getMonth(), d));
            h += '<button class="cal-day' + (di === sel ? ' on' : '') + (di === tIso ? ' today' : '') + '" data-day="' + di + '">' + d + '</button>'; }
          for (let d = 1; d <= 42 - shift - dim; d++) h += '<div class="cal-day dim">' + d + '</div>';
          grid.innerHTML = h;
        }
        draw();
        box.querySelector('[data-cal-prev]').onclick = () => { view = new Date(view.getFullYear(), view.getMonth() - 1, 1); draw(); };
        box.querySelector('[data-cal-next]').onclick = () => { view = new Date(view.getFullYear(), view.getMonth() + 1, 1); draw(); };
        box.querySelector('[data-cal-today]').onclick = () => { const v = iso(today()); cl(); toast('info', 'Выбрана дата: ' + fmt(v)); onPick(v); };
        grid.onclick = e => { const b = e.target.closest('[data-day]'); if (b) { const v = b.dataset.day; cl(); toast('info', 'Выбрана дата: ' + fmt(v)); onPick(v); } };
      }
    });
  calRec = { close };
}

export function dateFieldHTML(key, valueIso, ph) {
  return '<div class="date-inp"><input class="inp" data-df="' + key + '" inputmode="numeric" placeholder="' + (ph || 'дд.мм.гггг') + '" value="' + (valueIso ? fmt(valueIso) : '') + '"><button type="button" class="cal-btn" data-dfcal="' + key + '">' + ic('cal') + '</button></div>';
}
export function maskDate(el, e) {
  const del = e && String(e.inputType || '').startsWith('delete');
  const d = el.value.replace(/\D/g, '').slice(0, 8);
  if (!del) {
    let out = d;
    if (d.length > 4) out = d.slice(0, 2) + '.' + d.slice(2, 4) + '.' + d.slice(4);
    else if (d.length > 2) out = d.slice(0, 2) + '.' + d.slice(2);
    el.value = out;
  }
  el.classList.toggle('err', d.length === 8 && !parseRu(el.value));
}
export function bindDateField(scope, key, onValid) {
  const inp = scope.querySelector('[data-df="' + key + '"]');
  const btn = scope.querySelector('[data-dfcal="' + key + '"]');
  if (!inp) return;
  inp.addEventListener('input', e => { maskDate(inp, e); const v = parseRu(inp.value); if (v) onValid(v); });
  inp.addEventListener('change', () => { const v = parseRu(inp.value); inp.classList.toggle('err', !!inp.value && !v); if (v) onValid(v); });
  if (btn) btn.onclick = () => openCalendar(parseRu(inp.value), v => { inp.value = fmt(v); inp.classList.remove('err'); onValid(v); });
}

export function comboHTML(value, placeholder) {
  return '<div class="combo" data-combo="wt" data-value="' + esc(value || '') + '">' +
    '<button type="button" class="combo-btn" data-action="combo-toggle">' + (value ? '<span class="val">' + esc(value) + '</span>' : '<span class="ph">' + esc(placeholder) + '</span>') + ic('chev-d') + '</button>' +
    '<div class="combo-panel"><input type="text" placeholder="Поиск по справочнику…" data-combo-search><div class="combo-list" data-combo-list></div></div></div>';
}
export function comboSetOptions(root, opts) { root._opts = opts || []; comboFill(root); }
export function comboFill(root) {
  const list = root.querySelector('[data-combo-list]');
  const q = (root.querySelector('[data-combo-search]').value || '').toLowerCase();
  const cur = root.dataset.value;
  const f = (root._opts || []).filter(o => o.toLowerCase().includes(q));
  list.innerHTML = f.length ? f.map(o => '<button type="button" class="' + (o === cur ? 'on' : '') + '" data-action="combo-pick" data-value="' + esc(o) + '">' + esc(o) + '</button>').join('') : '<div class="none">Ничего не найдено</div>';
}
export function comboSet(root, val) {
  root.dataset.value = val || '';
  root.querySelector('.combo-btn').innerHTML = (val ? '<span class="val">' + esc(val) + '</span>' : '<span class="ph">Выберите тип работы</span>') + ic('chev-d');
}

export function initUI() {
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') { if (popEl) { closePop(); return; } closeTop(); $('#sidebar').classList.remove('open'); $('#sbScrim').classList.remove('on'); }
  });
  document.addEventListener('click', e => {
    const combo = e.target.closest('.combo');
    $$('.combo.open').forEach(c => { if (c !== combo) c.classList.remove('open'); });
    const a = e.target.closest('[data-action]');
    if (!a) return;
    const act = a.dataset.action;
    if (act === 'combo-toggle') {
      const c = a.closest('.combo'); const open = c.classList.contains('open');
      $$('.combo.open').forEach(x => x.classList.remove('open'));
      if (!open) { c.classList.add('open'); const s = c.querySelector('[data-combo-search]'); s.value = ''; comboFill(c); setTimeout(() => s.focus(), 30); }
    } else if (act === 'combo-pick') {
      const c = a.closest('.combo'); comboSet(c, a.dataset.value); c.classList.remove('open'); c.closest('.field').classList.remove('bad');
    }
  });
  document.addEventListener('input', e => {
    const s = e.target.closest('[data-combo-search]');
    if (s) comboFill(s.closest('.combo'));
  });
}