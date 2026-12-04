import { $, $$, esc, ic, fmtTrans } from '../util.js';
import * as store from '../store.js';
import { api } from '../api.js';
import { toast, confirmDlg, openModal } from '../ui.js';

let admTab = 'users', admState = null;
export function resetState() { admState = null; admTab = 'users'; }

export async function render(root) {
  if (!admState) admState = { q: '', sort: { key: 'username', dir: 'asc' }, page: 1, perPage: 8, delQ: '' };
  const tabs = [['users', 'Пользователи', 'users'], ['deleted', 'Журнал удалённых', 'journal'], ['plans', 'Планы показателей', 'flag'], ['db', 'Подключение БД', 'db']];
  root.innerHTML = '<div class="page-head"><div><h2>Администрирование</h2><p>Пользователи и роли · журнал удалённых задач · планы техкарты · подключение к БД</p></div></div>' +
    '<div class="adm-tabs">' + tabs.map(([k, l, i]) => '<button class="adm-tab' + (admTab === k ? ' on' : '') + '" data-adm="' + k + '">' + ic(i) + ' ' + l + '</button>').join('') + '</div><div id="admBody"></div>';
  $$('#view [data-adm]').forEach(b => b.onclick = () => { admTab = b.dataset.adm; render(root); });
  const body = $('#admBody');
  if (admTab === 'users') { await store.loadUsers(); admUsers(body); }
  else if (admTab === 'deleted') { await store.loadDeleted(admState.delQ); admDeleted(body); }
  else if (admTab === 'plans') { await store.loadPlans(); admPlans(body); }
  else { await store.loadDbPath(); admDb(body); }
}

function admUsers(body) {
  let rows = store.S.users.filter(u => ((u.username || '') + ' ' + (u.full_name || '')).toLowerCase().includes(admState.q.toLowerCase()));
  const s = admState.sort;
  rows.sort((a, b) => { const av = s.key === 'is_admin' ? (a.is_admin ? 1 : 0) : String(a[s.key] ?? ''); const bv = s.key === 'is_admin' ? (b.is_admin ? 1 : 0) : String(b[s.key] ?? ''); const r = typeof av === 'number' ? av - bv : av.localeCompare(bv, 'ru'); return s.dir === 'asc' ? r : -r; });
  const pages = Math.max(1, Math.ceil(rows.length / admState.perPage));
  if (admState.page > pages) admState.page = pages;
  const pr = rows.slice((admState.page - 1) * admState.perPage, admState.page * admState.perPage);
  body.innerHTML = '<div class="card"><div class="tbl-toolbar">' +
    '<div class="date-inp" style="width:280px"><input class="inp" id="uQ" placeholder="Поиск по логину или ФИО…" value="' + esc(admState.q) + '" style="padding-right:13px"></div>' +
    '<span class="tbl-count">Всего: <b>' + store.S.users.length + '</b></span><span class="grow"></span>' +
    '<button class="btn btn-p btn-sm" data-u-add>' + ic('plus') + ' Добавить пользователя</button></div>' +
    '<div style="overflow-x:auto"><table class="mini-tbl"><thead><tr>' +
    [['full_name', 'ФИО'], ['username', 'Логин'], ['is_admin', 'Роль']].map(([k, l]) => '<th data-usort="' + k + '">' + l + ' ' + (s.key === k ? (s.dir === 'asc' ? '↑' : '↓') : '') + '</th>').join('') +
    '<th class="nosort" style="text-align:right">Действия</th></tr></thead><tbody>' +
    pr.map(u => '<tr><td><div style="display:flex;align-items:center;gap:10px"><div class="avatar" style="width:30px;height:30px;font-size:11px">' + esc((u.username || '??').slice(0, 2).toUpperCase()) + '</div><b>' + esc(u.full_name || '—') + '</b></div></td>' +
      '<td class="mono">@' + esc(u.username) + '</td><td>' + (u.is_admin ? '<span class="chip chip-p1">' + ic('shield') + ' admin</span>' : '<span class="chip chip-mut">user</span>') + '</td>' +
      '<td style="text-align:right;white-space:nowrap"><button class="btn-icon" style="width:30px;height:30px" data-uedit="' + esc(u.username) + '" title="Редактировать">' + ic('pen') + '</button> ' +
      '<button class="btn-icon" style="width:30px;height:30px;color:var(--danger)" data-udel="' + esc(u.username) + '" title="Удалить">' + ic('trash') + '</button></td></tr>').join('') +
    '</tbody></table></div><div class="pager"><span class="tbl-count">Страница ' + admState.page + ' из ' + pages + '</span><span style="flex:1"></span>' +
    '<button class="pg-btn" data-upg="prev"' + (admState.page === 1 ? ' disabled' : '') + '>' + ic('chev-l') + '</button><button class="pg-btn" data-upg="next"' + (admState.page === pages ? ' disabled' : '') + '>' + ic('chev-r') + '</button></div></div>';
  $('#uQ', body).oninput = e => { admState.q = e.target.value; admState.page = 1; admUsers(body); const i = $('#uQ', body); i.focus(); i.setSelectionRange(i.value.length, i.value.length); };
  $$('[data-usort]', body).forEach(th => th.onclick = () => { const k = th.dataset.usort; admState.sort = s.key === k && s.dir === 'asc' ? { key: k, dir: 'desc' } : { key: k, dir: 'asc' }; admUsers(body); });
  $$('[data-upg]', body).forEach(b => b.onclick = () => { admState.page += b.dataset.upg === 'next' ? 1 : -1; admUsers(body); });
  $$('[data-uedit]', body).forEach(b => b.onclick = () => userDialog(b.dataset.uedit));
  $$('[data-udel]', body).forEach(b => b.onclick = () => {
    const u = b.dataset.udel;
    if (u === 'tep') { toast('err', 'Нельзя удалить главного администратора'); return; }
    if (u === store.S.me.username) { toast('err', 'Нельзя удалить самого себя'); return; }
    confirmDlg('Удалить пользователя @' + u + '?', 'Учётная запись будет удалена.', async () => {
      try { const r = await api.del('/admin/users/' + encodeURIComponent(u)); if (!r.ok) { toast('err', 'Не удалено', r.message); return; } }
      catch (e) { toast('err', 'Не удалено', e.message); return; }
      await store.loadUsers(); admUsers(body); toast('ok', 'Пользователь удалён', '@' + u);
    });
  });
  body.querySelector('[data-u-add]').onclick = () => userDialog(null);
}

function userDialog(username) {
  const u = username ? store.S.users.find(x => x.username === username) : null;
  openModal('<h3>' + (u ? 'Редактирование @' + esc(u.username) : 'Новый пользователь') + '</h3><p class="m-sub">' + (u ? 'Пустой пароль — оставить текущий. При смене пароля подтверждение обязательно.' : 'Логин уникален. Пароль хранится в виде хеша.') + '</p>' +
    '<div class="form-grid">' +
    '<div class="field full"><label>ФИО <span class="req">*</span></label><input class="inp" data-u="fn" value="' + esc(u ? (u.full_name || '') : '') + '"></div>' +
    '<div class="field"><label>Логин <span class="req">*</span></label><input class="inp mono" data-u="un" value="' + esc(u ? u.username : '') + '"' + (u ? ' disabled' : '') + '></div>' +
    '<div class="field"><label>Роль</label><select class="inp" data-u="role"><option value="user"' + (u && !u.is_admin ? ' selected' : '') + '>user — сотрудник</option><option value="admin"' + (u && u.is_admin ? ' selected' : '') + '>admin — администратор</option></select></div>' +
    '<div class="field"><label>Пароль ' + (u ? '' : '<span class="req">*</span>') + '</label><input class="inp" type="password" data-u="pw"></div>' +
    '<div class="field"><label>Подтверждение</label><input class="inp" type="password" data-u="pw2"></div>' +
    '</div><div class="m-actions"><button class="btn btn-g" data-close>Отмена</button><button class="btn btn-p" data-u-ok>' + ic('save') + ' Сохранить</button></div>',
    { mount(box, close) {
      const g = k => box.querySelector('[data-u="' + k + '"]');
      box.querySelector('[data-u-ok]').onclick = async () => {
        const fn = g('fn').value.trim(), un = (u ? u.username : g('un').value.trim().toLowerCase()), role = g('role').value === 'admin';
        const pw = g('pw').value, pw2 = g('pw2').value;
        if (!fn || !un) { toast('err', 'Заполните ФИО и логин'); return; }
        if (!u && store.S.users.some(x => x.username === un)) { toast('err', 'Логин уже занят'); return; }
        if (!u && !pw) { toast('err', 'Пароль обязателен для нового пользователя'); return; }
        if (pw && pw !== pw2) { toast('err', 'Пароли не совпадают', 'Заполните подтверждение пароля'); return; }
        if (u && u.username === store.S.me.username && !role) { toast('err', 'Нельзя понизить самого себя в роли'); return; }
        const btn = box.querySelector('[data-u-ok]'); btn.disabled = true;
        let r;
        try {
          r = u ? await api.put('/admin/users/' + encodeURIComponent(un), { full_name: fn, is_admin: role, password: pw || null })
                : await api.post('/admin/users', { username: un, full_name: fn, password: pw, is_admin: role });
        } catch (e) { r = { ok: false, message: e.message }; }
        btn.disabled = false;
        if (!r.ok) { toast('err', 'Не сохранено', r.message); return; }
        close(); await store.loadUsers(); admUsers($('#admBody'));
        toast('ok', u ? 'Пользователь обновлён' : 'Пользователь создан', '@' + un);
      };
    } });
}

function admDeleted(body) {
  const rows = store.S.deleted;
  body.innerHTML = '<div class="card"><div class="tbl-toolbar">' +
    '<div class="date-inp" style="width:320px"><input class="inp" id="delQ" placeholder="Поиск: номер задачи или пользователь…" value="' + esc(admState.delQ) + '" style="padding-right:13px"></div>' +
    '<span class="grow"></span><span class="tbl-count">Записей: <b>' + rows.length + '</b></span></div>' +
    '<div style="overflow:auto;max-height:560px"><table class="mini-tbl"><thead><tr>' +
    '<th class="nosort">Номер задачи</th><th class="nosort">Управление</th><th class="nosort">Кто удалил</th><th class="nosort">Дата и время удаления</th></tr></thead><tbody>' +
    (rows.length ? rows.map(d => '<tr><td class="mono" style="color:var(--primary);font-weight:600">' + esc(d.number) + '</td>' +
      '<td><span class="chip chip-mut">' + ic('layers') + ' ' + esc(store.mgmtNameByTable(d.table_name)) + '</span></td>' +
      '<td class="mono">@' + esc(d.deleted_by || '—') + '</td>' +
      '<td class="mono muted" style="white-space:nowrap">' + fmtTrans(d.trans) + '</td></tr>').join('')
      : '<tr><td colspan="4"><div class="empty">' + ic('journal') + '<b>Записей не найдено</b>Журнал пополняется при удалении задач из реестра</div></td></tr>') +
    '</tbody></table></div>' +
    '<div class="pager"><span class="hint">Хранится полная строка удалённой задачи (все поля исходной таблицы) + table_name, deleted_by, trans. Столбцы журнала расширяются по мере необходимости.</span></div></div>';
  $('#delQ', body).oninput = async e => {
    admState.delQ = e.target.value;
    await store.loadDeleted(admState.delQ);
    admDeleted(body);
    const i = $('#delQ', body); i.focus(); i.setSelectionRange(i.value.length, i.value.length);
  };
}

function admPlans(body) {
  body.innerHTML = '<div class="card card-p"><p class="m-sub" style="margin-bottom:18px">' + ic('info', 'style="width:15px;height:15px;vertical-align:-3px"') + ' Планы хранятся и редактируются в файле <span class="mono">dashboard_plans.json</span>. Здесь — информационное отображение: годовой план и расчётный план квартала (annual / 4) с учётом точечных корректировок.</p>' +
    '<div class="plan-grid">' + store.S.mgmts.map(m => '<div class="card card-p" style="background:var(--surface-2)"><h3 style="font-size:15px;font-weight:800;margin-bottom:14px">' + ic('layers') + ' Управление ' + esc(m.name) + '</h3>' +
      ['Показатель 1', 'Показатель 2'].map(p => { const n = (store.S.plans[m.name] || {})[p] || {}; const annual = +n.annual || 0; const ov = Object.entries(n.quarters || {});
        return '<div style="padding:12px 0;border-bottom:1px dashed var(--line)"><div style="display:flex;justify-content:space-between;align-items:baseline;gap:10px"><b style="font-size:13px">' + p + '</b><span class="plan-num">' + annual.toLocaleString('ru-RU') + '</span></div>' +
          '<div class="hint" style="margin-top:4px">План квартала ≈ <span class="mono">' + (annual / 4).toLocaleString('ru-RU') + '</span>' +
          (ov.length ? ' · корректировки: ' + ov.map(([k, v]) => '<span class="chip chip-warn" style="margin-left:4px">' + esc(k) + ': ' + esc(v) + '</span>').join('') : '') + '</div></div>'; }).join('') +
      '</div>').join('') + '</div>' +
    '<div class="form-sec">Содержимое dashboard_plans.json</div><div class="json-view">' + esc(JSON.stringify(store.S.plans, null, 2)) + '</div></div>';
}

function admDb(body) {
  body.innerHTML = '<div class="card card-p" style="max-width:760px"><h3 style="font-size:16px;font-weight:800;margin-bottom:6px">' + ic('db') + ' Подключение к базе данных</h3>' +
    '<p class="m-sub" style="margin-bottom:18px">Конфигурация сохраняется только после успешной проверки: файл существует, расширение .db, структура таблиц управлений валидна.</p>' +
    '<div class="field"><label>Путь к файлу БД</label><input class="inp mono" id="dbP" value="' + esc(store.S.dbPath) + '"></div>' +
    '<div class="m-actions" style="justify-content:flex-start"><button class="btn btn-p" data-db-check>' + ic('check') + ' Проверить и сохранить</button></div>' +
    '<div id="dbRes"></div>' +
    '<div class="form-sec">Структура таблиц управлений</div>' +
    store.S.mgmts.map(m => '<div class="dr-row"><span class="mono">' + esc(m.table) + '</span><b><span class="chip chip-ok">' + ic('check') + ' обязательные поля ✓</span></b></div>').join('') +
    '<p class="hint" style="margin-top:14px">Слой STORAGE работает с SQLite через репозитории; путь резолвится от APP_ROOT. Журнал удалённых и планы пока в файлах рядом с БД.</p></div>';
  body.querySelector('[data-db-check]').onclick = async () => {
    const p = $('#dbP', body).value.trim(); const res = $('#dbRes', body);
    const btn = body.querySelector('[data-db-check]'); btn.disabled = true;
    let r;
    try { r = await api.post('/admin/db-path', { path: p }); } catch (e) { r = { ok: false, message: e.message }; }
    btn.disabled = false;
    if (!r.ok) { res.innerHTML = '<div class="db-ok db-bad">' + ic('alert') + '<span>' + esc(r.message) + ' Конфигурация <b>не сохранена</b>.</span></div>'; toast('err', 'Проверка не пройдена', 'Конфиг не сохранён'); return; }
    store.S.dbPath = p;
    res.innerHTML = '<div class="db-ok">' + ic('check') + '<span>' + esc(r.message) + ' Конфиг сохранён.</span></div>';
    toast('ok', 'Подключение успешно', 'Путь БД сохранён после валидации');
  };
}