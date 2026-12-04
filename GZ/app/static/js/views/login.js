import { $, esc, ic } from '../util.js';
import * as store from '../store.js';
import { toast } from '../ui.js';

export function renderLogin(onSuccess) {
  $('#shell').classList.remove('on'); $('#login').style.display = 'grid';
  const pv = store.S.preview;
  const total = pv ? pv.tasks_total : '—';
  const nM = pv ? pv.managements : '—';
  const nU = pv ? pv.users : '—';
  $('#login').innerHTML =
    '<div class="lg-left">' +
    [10, 26, 44, 63, 81].map((l, i) => '<span class="lg-orb" style="left:' + l + '%;bottom:-30px;width:' + (4 + i * 2) + 'px;height:' + (4 + i * 2) + 'px;background:' + ['var(--primary)', 'var(--fuchsia)', 'var(--cyan)', 'var(--primary-2)', 'var(--sky)'][i] + ';animation-duration:' + (19 + i * 6) + 's;animation-delay:' + (i * 3) + 's"></span>').join('') +
    '<div class="brand"><div class="brand-mark">' + ic('logo') + '</div><div><b>ГЗ · Трекер</b><small>учёт работ управлений</small></div></div>' +
    '<div class="lg-hero"><span class="chip chip-p1">' + ic('layers') + ' АСУ ЕИРЦ · учёт работ</span>' +
    '<h1>Задачи управления — <em>в одном прозрачном реестре</em></h1>' +
    '<p>Единый учёт работ по показателям техкарты, квартальные отчёты и живая аналитика. Данные каждого управления изолированы, удаления фиксируются в журнале.</p>' +
    '<div class="lg-feats">' +
    '<div class="lg-feat"><span class="ic-wrap">' + ic('table') + '</span>Реестр с фильтрами, сортировкой и отчётом в Excel</div>' +
    '<div class="lg-feat"><span class="ic-wrap">' + ic('chart') + '</span>Дашборд: план/факт, нагрузка сотрудников, динамика</div>' +
    '<div class="lg-feat"><span class="ic-wrap">' + ic('shield') + '</span>Роли и права: сотрудники редактируют только свои записи</div>' +
    '</div></div>' +
    '<div class="lg-stats"><div class="lg-stat"><b>' + total + '</b><span>задач в реестре</span></div><div class="lg-stat"><b>' + nM + '</b><span>управления</span></div><div class="lg-stat"><b>' + nU + '</b><span>сотрудников</span></div></div>' +
    '</div>' +
    '<div class="lg-right"><form class="lg-card" id="lgForm" novalidate>' +
    '<h2>Вход в систему</h2><p class="sub">Введите учётные данные сотрудника. Роль будет определена автоматически.</p>' +
    '<div class="field" style="margin-bottom:14px"><label>Логин</label><input class="inp" id="lgU" autocomplete="username" placeholder="Логин"></div>' +
    '<div class="field" style="margin-bottom:16px"><label>Пароль</label><input class="inp" id="lgP" type="password" autocomplete="current-password" placeholder="Пароль"></div>' +
    '<label class="remember"><span class="switch"><input type="checkbox" id="lgR" checked><i></i></span>Запомнить меня на этом устройстве</label>' +
    '<div class="lg-err" id="lgErr">' + ic('alert') + '<span>Неверный логин или пароль</span></div>' +
    '<button class="btn btn-p" type="submit" style="width:100%;margin-top:20px;padding:13px">' + ic('logout') + ' ВОЙТИ</button>' +
    '</form></div>';
  $('#lgForm').onsubmit = async e => {
    e.preventDefault();
    const u = $('#lgU').value.trim().toLowerCase(), p = $('#lgP').value;
    const btn = e.target.querySelector('button[type=submit]'); btn.disabled = true;
    let r;
    try { r = await store.login(u, p, $('#lgR').checked); }
    catch (err) { r = { ok: false, message: err.message }; }
    btn.disabled = false;
    if (!r.ok) { const er = $('#lgErr'); er.querySelector('span').textContent = r.message || 'Неверный логин или пароль'; er.classList.remove('show'); void er.offsetWidth; er.classList.add('show'); return; }
    onSuccess();
    const me = store.S.me;
    toast('ok', 'Добро пожаловать, ' + ((me.full_name || me.username).split(' ')[0]) + '!', 'Управление: ' + store.mgmtName() + ' · роль: ' + (me.is_admin ? 'администратор' : 'сотрудник'));
  };
}