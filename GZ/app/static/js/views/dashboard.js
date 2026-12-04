import { $, $$, esc, ic, iso, fmt, pad, today, addDays, qOf, qBounds, curQBounds, quartersInRange, clock, POKS } from '../util.js';
import * as store from '../store.js';
import { toast, dateFieldHTML, bindDateField, overlayStack, calOpen } from '../ui.js';

let dashState = null, charts = {}, dashTimer = null;
export function resetState() { dashState = null; }
export function destroy() { clearInterval(dashTimer); dashTimer = null; Object.values(charts).forEach(c => { try { c.dispose(); } catch (e) {} }); charts = {}; }
export function resizeCharts() { Object.values(charts).forEach(c => c.resize()); }

function planAnnual(pok) { const n = (store.S.plans[store.mgmtName()] || {})[pok] || {}; return typeof n === 'object' ? (+n.annual || 0) : (+n || 0); }
function planQuarter(pok, y, q) { const n = (store.S.plans[store.mgmtName()] || {})[pok] || {}; const ov = ((n.quarters || {})[y + '-Q' + q]); return ov != null ? +ov : planAnnual(pok) / 4; }
function pal() {
  const d = store.prefs.theme === 'dark';
  return d ? { text: '#94a1bb', axis: '#334263', split: '#26334f', tip: 'rgba(13,20,40,.95)', tipB: '#334263', tipT: '#e9edf7', plan: '#3b4a6e', planT: '#e9edf7', p1: '#6d7cff', p1p: '#a5b4fc', p2: '#e879f9', p2p: '#f0abfc', ok: '#34d399', warn: '#fbbf24', bad: '#fb7185', tot: '#2dd4bf' }
    : { text: '#5a6780', axis: '#c6cfe3', split: '#dde3f0', tip: 'rgba(255,255,255,.97)', tipB: '#c6cfe3', tipT: '#171f33', plan: '#b9c3da', planT: '#171f33', p1: '#4f5ff0', p1p: '#818cf8', p2: '#c026d3', p2p: '#e879f9', ok: '#059669', warn: '#b45309', bad: '#e11d48', tot: '#0d9488' };
}
function ringSVG(pct, color, size = 96) {
  const r = 38, C = 2 * Math.PI * r, p = Math.max(0, Math.min(pct, 100)), off = C * (1 - p / 100);
  return '<svg class="ring-svg" width="' + size + '" height="' + size + '" viewBox="0 0 90 90"><circle cx="45" cy="45" r="' + r + '" fill="none" stroke="var(--surface-3)" stroke-width="8"/>' +
    '<circle class="val" cx="45" cy="45" r="' + r + '" fill="none" stroke="' + color + '" stroke-width="8" stroke-linecap="round" stroke-dasharray="' + C.toFixed(1) + '" stroke-dashoffset="' + C.toFixed(1) + '" data-off="' + off.toFixed(1) + '" transform="rotate(-90 45 45)" style="filter:drop-shadow(0 0 6px ' + color + ')"/>' +
    '<text x="45" y="51" text-anchor="middle" fill="' + color + '" font-size="17" font-weight="800" font-family="var(--mono)">' + Math.round(pct) + '%</text></svg>';
}

export function render(root) {
  if (!dashState) { const [qs] = curQBounds(); dashState = { from: iso(qs), to: iso(today()), mode: 'quarter', auto: true }; }
  root.innerHTML =
    '<div class="page-head"><div><h2>Дашборд управления ' + esc(store.mgmtName()) + '</h2><p>План/факт по показателям техкарты · период и режим сравнения влияют на все виджеты</p></div>' +
    '<div class="head-actions"><span class="auto-chip"><span class="live-dot" id="liveDot"></span>Автообновление · 30 с · <span id="dUpd" class="mono"></span></span></div></div>' +
    '<div class="card dash-controls">' +
    '<div class="field"><label>Период с</label>' + dateFieldHTML('dFrom', dashState.from) + '</div>' +
    '<div class="field"><label>Период по</label>' + dateFieldHTML('dTo', dashState.to) + '</div>' +
    '<div class="field" style="min-width:250px"><label>Сравнение</label><select class="inp" id="dMode"><option value="quarter">По отношению к кварталу</option><option value="year">По отношению к году</option></select></div>' +
    '<button class="btn btn-g btn-sm" data-dash-q style="margin-bottom:1px">' + ic('cal') + ' Текущий квартал</button>' +
    '<span class="hint" id="dHint" style="margin-left:auto;margin-bottom:6px"></span>' +
    '</div>' +
    '<div class="stat-row" id="dCards"></div>' +
    '<div class="chart-2col"><div class="card chart-card"><h3>' + ic('chart') + ' План / Факт по показателям</h3><div class="ch-sub">План — сплошной столбец, внесено — с цветовой индикацией выполнения</div><div class="chart-box" id="chPlan"></div></div>' +
    '<div class="card chart-card"><h3>' + ic('users') + ' Нагрузка по пользователям</h3><div class="ch-sub">Столбец — всего за период · наведение — разбивка по показателям</div><div class="chart-box" id="chUsers"></div></div></div>' +
    '<div class="card chart-card"><h3>' + ic('chart') + ' Накопительная динамика выполнения и темп плана</h3><div class="ch-sub">Факт — сплошные линии с областью, план — пунктир · легенда переключает серии и сохраняется при автообновлении</div><div class="chart-box" id="chPace" style="height:330px"></div></div>';
  $('#dMode').value = dashState.mode;
  bindDateField(root, 'dFrom', v => { dashState.from = v; dashState.auto = true; refreshDash(); });
  bindDateField(root, 'dTo', v => { dashState.to = v; dashState.auto = true; refreshDash(); });
  $('#dMode').onchange = e => { dashState.mode = e.target.value; dashState.auto = false; refreshDash(); };
  root.querySelector('[data-dash-q]').onclick = () => {
    const [qs] = curQBounds(); dashState.from = iso(qs); dashState.to = iso(today()); dashState.auto = true;
    const f = root.querySelector('[data-df="dFrom"]'), t = root.querySelector('[data-df="dTo"]');
    if (f) f.value = fmt(dashState.from); if (t) t.value = fmt(dashState.to);
    refreshDash();
  };
  refreshDash();
  dashTimer = setInterval(async () => {
    const ae = document.activeElement;
    if (overlayStack.length || calOpen() || (ae && ae.matches && ae.matches('[data-df]'))) return;
    try { await Promise.all([store.loadTasks(), store.loadPlans()]); } catch (e) { return; }
    refreshDash(true);
  }, 30000);
}

function dashCalc() {
  const a = new Date(dashState.from + 'T00:00:00'), b = new Date(dashState.to + 'T00:00:00');
  if (b < a) return null;
  const qs = quartersInRange(a, b);
  if (dashState.auto) dashState.mode = qs.length <= 1 ? 'quarter' : 'year';
  const years = [...new Set(qs.map(q => q[0]))];
  const list = store.tasks().filter(t => { const d = new Date(String(t.date).slice(0, 10) + 'T00:00:00'); return d >= a && d <= b; });
  const stats = {};
  POKS.forEach(p => {
    const entered = list.filter(t => (t.pokazatel || '').trim() === p).length;
    const plan = dashState.mode === 'quarter' ? qs.reduce((s, [y, q]) => s + planQuarter(p, y, q), 0) : years.reduce((s, y) => s + planAnnual(p), 0);
    stats[p] = { entered, plan, rest: Math.max(plan - entered, 0), over: Math.max(entered - plan, 0) };
  });
  return { a, b, qs, years, list, stats };
}

export function refreshDash(autoTick) {
  const c = dashCalc();
  if (!c) { if (!autoTick) toast('err', 'Некорректный период', 'Дата «по» раньше даты «с»'); return; }
  const P = pal(), word = dashState.mode === 'quarter' ? 'квартал' : 'год';
  const modeSel = $('#dMode'); if (modeSel && modeSel.value !== dashState.mode) modeSel.value = dashState.mode;
  const hint = $('#dHint'); if (hint) hint.textContent = 'Период: ' + fmt(dashState.from) + ' 00:00:00 — ' + fmt(dashState.to) + ' 23:59:59 · записей: ' + c.list.length;
  const upd = $('#dUpd'); if (upd) upd.textContent = clock();
  const colFor = pct => pct >= 100 ? P.ok : pct >= 50 ? P.warn : P.bad;
  let cards = '<div class="card kpi" style="--kc:linear-gradient(90deg,' + P.tot + ',' + P.p1 + ')"><div class="k-top"><b>Всего задач за период</b>' + ic('inbox', 'style="color:' + P.tot + '"') + '</div><div class="k-num">' + c.list.length + '</div><div class="k-sub">' + POKS.map(p => p + ': внесено <b class="mono">' + c.stats[p].entered + '</b>').join(' · ') + '</div></div>';
  POKS.forEach((p, i) => {
    const st = c.stats[p], pct = st.plan > 0 ? st.entered / st.plan * 100 : (st.entered > 0 ? 100 : 0), col = colFor(pct);
    cards += '<div class="card kpi" style="--kc:linear-gradient(90deg,' + (i ? P.p2 : P.p1) + ',' + col + ')"><div class="k-top"><b>' + p + '</b><span class="chip ' + (i ? 'chip-p2' : 'chip-p1') + '">' + ic('flag') + ' техкарта</span></div>' +
      '<div class="k-ring">' + ringSVG(pct, col) + '<div class="ring-txt"><span>План на ' + word + ': <b>' + st.plan.toLocaleString('ru-RU') + '</b></span><span>Внесено: <b>' + st.entered + '</b></span>' +
      (st.plan <= 0 ? '<span style="color:var(--warn)">План не задан</span>' : st.rest > 0 ? '<span style="color:' + P.warn + '">До плана: <b>' + st.rest.toLocaleString('ru-RU') + '</b></span>' : '<span style="color:' + P.ok + '">Перевыполнено: +' + st.over.toLocaleString('ru-RU') + '</span>') +
      '</div></div></div>';
  });
  const cardsEl = $('#dCards'); if (cardsEl) cardsEl.innerHTML = cards;
  requestAnimationFrame(() => requestAnimationFrame(() => $$('#dCards .val').forEach(el => el.style.strokeDashoffset = el.dataset.off)));
  drawCharts(c, P);
  if (autoTick) { const d = $('#liveDot'); if (d) { d.classList.remove('flash'); void d.offsetWidth; d.classList.add('flash'); } }
}

function mkChart(id, opt) {
  const el = $('#' + id); if (!el) return;
  if (!window.echarts) { fallbackChart(el); return; }
  if (charts[id]) { charts[id].setOption(opt, true); return; }
  charts[id] = echarts.init(el); charts[id].setOption(opt);
}
function fallbackChart(el) {
  const c = dashCalc(); if (!c) return;
  el.innerHTML = '<div class="fallback-bars"><div class="hint">Интерактивные графики недоступны (offline). Сводка:</div>' +
    POKS.map(p => { const st = c.stats[p]; const w = st.plan > 0 ? Math.min(100, st.entered / st.plan * 100) : 100;
      return '<div class="fb-row"><span>' + p + '</span><div class="fb-track"><div class="fb-fill" style="width:' + w + '%"></div></div><b class="mono">' + st.entered + '/' + st.plan + '</b></div>'; }).join('') + '</div>';
}
function drawCharts(c, P) {
  const base = { backgroundColor: 'transparent', textStyle: { color: P.text, fontFamily: 'Manrope Variable' },
    grid: { left: '3%', right: '4%', bottom: '4%', top: 44, containLabel: true },
    tooltip: { backgroundColor: P.tip, borderColor: P.tipB, textStyle: { color: P.tipT }, confine: true } };
  const dataPlan = [], dataFact = [], marks = [];
  POKS.forEach(p => {
    const st = c.stats[p], pct = st.plan > 0 ? st.entered / st.plan * 100 : (st.entered > 0 ? 100 : 0);
    const fc = pct >= 100 ? P.ok : pct >= 50 ? P.warn : P.bad;
    dataPlan.push({ value: st.plan, label: { show: st.plan > 0, position: 'inside', color: P.planT, fontWeight: 'bold', lineHeight: 16, formatter: 'План\n' + st.plan } });
    dataFact.push({ value: st.entered, itemStyle: { color: fc, borderRadius: [7, 7, 0, 0], shadowColor: fc, shadowBlur: 12 }, label: { show: st.entered > 0, position: 'inside', color: '#0a0f1e', fontWeight: 'bold', lineHeight: 16, formatter: 'Внесено\n' + st.entered } });
    if (st.plan > 0) marks.push({ coord: [p, st.entered], value: (st.entered - st.plan >= 0 ? '+' : '') + (st.entered - st.plan), label: { show: true, position: 'top', color: fc, fontWeight: 'bold', fontSize: 12, formatter: '{c}' } });
  });
  mkChart('chPlan', { ...base, tooltip: { ...base.tooltip, trigger: 'axis', axisPointer: { type: 'shadow' } },
    xAxis: { type: 'category', data: POKS, axisLine: { lineStyle: { color: P.axis } }, axisLabel: { color: P.text, fontWeight: 700 } },
    yAxis: { type: 'value', splitLine: { lineStyle: { color: P.split } }, axisLabel: { color: P.text } },
    series: [{ name: 'План', type: 'bar', data: dataPlan, barWidth: '28%', itemStyle: { color: P.plan, borderRadius: [7, 7, 0, 0] } },
      { name: 'Внесено', type: 'bar', data: dataFact, barWidth: '28%', markPoint: { symbol: 'circle', symbolSize: 1, itemStyle: { opacity: 0 }, data: marks } }] });
  const br = {};
  c.list.forEach(t => { const u = t.user || '—'; br[u] = br[u] || { p1: 0, p2: 0, total: 0 }; br[u].total++; if ((t.pokazatel || '').trim() === POKS[0]) br[u].p1++; else br[u].p2++; });
  const us = Object.entries(br).sort((a, b) => a[1].total - b[1].total);
  const uEl = $('#chUsers'); if (uEl) uEl.style.height = Math.max(290, us.length * 34 + 80) + 'px';
  mkChart('chUsers', { ...base,
    tooltip: { ...base.tooltip, trigger: 'axis', axisPointer: { type: 'shadow' },
      formatter: ps => { const p = ps[0]; const b = br[p.name] || { p1: 0, p2: 0, total: 0 };
        return '<b>@' + esc(p.name) + '</b><br/>Всего за период: <b>' + b.total + '</b><br/>' + POKS[0] + ': ' + b.p1 + '<br/>' + POKS[1] + ': ' + b.p2; } },
    xAxis: { type: 'value', splitLine: { lineStyle: { color: P.split } }, axisLabel: { color: P.text } },
    yAxis: { type: 'category', data: us.map(x => x[0]), axisLine: { lineStyle: { color: P.axis } }, axisLabel: { color: P.text, fontSize: 11.5, fontWeight: 600 } },
    series: [{ name: 'Задач', type: 'bar', data: us.map(x => x[1].total), barWidth: '55%',
      itemStyle: { borderRadius: [0, 7, 7, 0], color: { type: 'linear', x: 0, y: 0, x2: 1, y2: 0, colorStops: [{ offset: 0, color: P.tot }, { offset: 1, color: P.p1 }] } },
      label: { show: true, position: 'right', color: P.text, fontWeight: 700 } }] });
  if (charts.chUsers) charts.chUsers.resize();
  const pts = [c.a]; let d = addDays(c.a, (7 - c.a.getDay() + 1) % 7 || 7);
  while (d < c.b) { pts.push(new Date(d)); d = addDays(d, 7); }
  if (pts[pts.length - 1].getTime() !== c.b.getTime()) pts.push(c.b);
  const ramp = (p, pok) => {
    let acc = 0;
    if (dashState.mode === 'quarter') { const yq = [p.getFullYear(), qOf(p)];
      c.qs.forEach(([y, q]) => { if (y < yq[0] || (y === yq[0] && q < yq[1])) acc += planQuarter(pok, y, q);
        else if (y === yq[0] && q === yq[1]) { const [qs, qe] = qBounds(y, q); acc += planQuarter(pok, y, q) * ((p - qs + 864e5) / (qe - qs + 864e5)); } });
    } else { c.years.forEach(y => { if (y < p.getFullYear()) acc += planAnnual(pok);
      else if (y === p.getFullYear()) { const y0 = new Date(y, 0, 1), y1 = new Date(y, 11, 31); acc += planAnnual(pok) * ((p - y0 + 864e5) / (y1 - y0 + 864e5)); } }); }
    return Math.round(acc * 10) / 10;
  };
  const series = [];
  [[POKS[0], P.p1, P.p1p], [POKS[1], P.p2, P.p2p]].forEach(([pok, fc, pc]) => {
    const tl = c.list.filter(t => (t.pokazatel || '').trim() === pok).map(t => new Date(String(t.date).slice(0, 10) + 'T00:00:00').getTime());
    series.push({ name: pok + ' — факт', type: 'line', smooth: true, symbol: 'circle', symbolSize: 6,
      lineStyle: { width: 3, color: fc, shadowColor: fc, shadowBlur: 8 }, itemStyle: { color: fc },
      areaStyle: { color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: fc + '44' }, { offset: 1, color: fc + '00' }] } },
      data: pts.map(p => tl.filter(t => t <= p.getTime()).length) });
    series.push({ name: pok + ' — план', type: 'line', smooth: false, symbol: 'none', lineStyle: { width: 2, type: 'dashed', color: pc }, itemStyle: { color: pc }, data: pts.map(p => ramp(p, pok)) });
  });
  let legendSel = null;
  if (charts.chPace) { try { legendSel = charts.chPace.getOption().legend[0].selected || null; } catch (e) {} }
  mkChart('chPace', { ...base, grid: { left: '3%', right: '4%', top: 40, bottom: 60, containLabel: true },
    tooltip: { ...base.tooltip, trigger: 'axis' },
    legend: { bottom: 0, itemWidth: 24, itemGap: 16, textStyle: { color: P.text, fontWeight: 600 }, selected: legendSel || {} },
    xAxis: { type: 'category', boundaryGap: false, data: pts.map(p => pad(p.getDate()) + '.' + pad(p.getMonth() + 1)), axisLine: { lineStyle: { color: P.axis } }, axisLabel: { color: P.text } },
    yAxis: { type: 'value', splitLine: { lineStyle: { color: P.split } }, axisLabel: { color: P.text } }, series });
}