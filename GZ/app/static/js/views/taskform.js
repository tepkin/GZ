import { $, $$, esc, ic, iso, fmt, parseRu, today, JIRA, POKS } from '../util.js';
import * as store from '../store.js';
import { toast, confirmDlg, openModal, dateFieldHTML, bindDateField, comboHTML, comboFill, comboSet, comboSetOptions } from '../ui.js';
import { updateRegistry } from './registry.js';

export function taskFormHTML(t) {
  const poks = t ? t.pokazatel : POKS[0];
  return '<div class="form-grid">' +
    '<div class="field"><label>Номер задачи <span class="req">*</span></label><input class="inp mono" data-tf="number" value="' + esc(t ? t.number : '') + '" placeholder="EIRC-12345"><span class="f-err">Номер обязателен и должен содержать дефис</span></div>' +
    '<div class="field"><label>Название ФТ/задачи <span class="req">*</span></label><input class="inp" data-tf="name" value="' + esc(t ? t.name : '') + '"><span class="f-err">Заполните название</span></div>' +
    '<div class="field"><label>Показатель <span class="req">*</span></label><div class="seg" data-tf-pok>' + POKS.map(p => '<button type="button" data-pok="' + p + '" class="' + (p === poks ? 'on' : '') + '">' + p + '</button>').join('') + '</div></div>' +
    '<div class="field"><label>Дата <span class="req">*</span></label>' + dateFieldHTML('tfdate', t ? t.date : iso(today())) + '<span class="f-err">Укажите дату в формате дд.мм.гггг</span></div>' +
    '<div class="field full"><label>Тип работы <span class="req">*</span> <span class="hint" style="text-transform:none;letter-spacing:0">· справочник управления ' + esc(store.mgmtName()) + '</span></label>' + comboHTML(t ? t.work_type : '', 'Выберите тип работы') + '<span class="f-err">Выберите тип работы из справочника</span></div>' +
    '<div class="field full"><label>Описание работы <span class="req">*</span></label><textarea class="inp" data-tf="description">' + esc(t ? t.description : '') + '</textarea><span class="f-err">Заполните описание</span></div>' +
    '</div>';
}

export function bindTaskForm(scope, t) {
  const get = k => scope.querySelector('[data-tf="' + k + '"]');
  const combo = scope.querySelector('[data-combo="wt"]');
  const pokBtns = $$('[data-tf-pok] button', scope);
  const curPok = () => pokBtns.find(b => b.classList.contains('on')).dataset.pok;
  const legacy = t ? (t.work_type || '') : '';
  const legacyPok = t ? (t.pokazatel || POKS[0]) : POKS[0];
  async function loadOpts(pok) {
    let opts = [];
    try { opts = (await store.workTypes(pok)).slice(); } catch (e) { opts = []; }
    if (legacy && legacyPok === pok && !opts.includes(legacy)) opts.push(legacy);
    comboSetOptions(combo, opts);
  }
  loadOpts(curPok());
  pokBtns.forEach(b => b.onclick = () => {
    pokBtns.forEach(x => x.classList.toggle('on', x === b));
    const pok = curPok();
    loadOpts(pok).then(() => {
      const opts = combo._opts || [];
      if (combo.dataset.value && !opts.includes(combo.dataset.value)) comboSet(combo, '');
      comboFill(combo);
    });
  });
  bindDateField(scope, 'tfdate', () => { const f = scope.querySelector('[data-df="tfdate"]').closest('.field'); f.classList.remove('bad'); });
  const dateInp = scope.querySelector('[data-df="tfdate"]');
  return function collect() {
    let ok = true;
    const mark = (el, bad) => { el.closest('.field').classList.toggle('bad', bad); if (bad) ok = false; };
    const num = (get('number').value || '').replace(JIRA, '').trim();
    mark(get('number'), !num || !num.includes('-'));
    mark(get('name'), !(get('name').value || '').trim());
    mark(get('description'), !(get('description').value || '').trim());
    const wt = combo.dataset.value;
    combo.closest('.field').classList.toggle('bad', !wt); if (!wt) ok = false;
    const d = parseRu(dateInp.value);
    dateInp.closest('.field').classList.toggle('bad', !d); if (!d) ok = false;
    if (!ok) return null;
    return { number: num, name: get('name').value.trim(), description: get('description').value.trim(), pokazatel: curPok(), work_type: wt, date: d };
  };
}

export function openTaskModal(id) {
  const t = store.tasks().find(x => x.id === id); if (!t) return;
  const editable = store.canEdit(t);
  const chips = '<span class="chip ' + (t.pokazatel === POKS[1] ? 'chip-p2' : 'chip-p1') + '">' + esc(t.pokazatel || '—') + '</span>' +
    (editable ? '' : '<span class="chip chip-warn">' + ic('eye') + ' только просмотр</span>');
  const jira = '<a href="' + esc(t.link || JIRA + t.number) + '" target="_blank" rel="noopener" class="mono">' + esc(t.number) + ' ' + ic('link', 'style="width:13px;height:13px;vertical-align:-2px"') + '</a>';
  if (editable) {
    openModal('<h3>Задача ' + esc(t.number) + '</h3><div class="chips" style="display:flex;gap:7px;margin:6px 0 14px">' + chips + '</div>' +
      taskFormHTML(t) +
      '<div class="m-actions"><button class="btn btn-d" data-tm-del>' + ic('trash') + ' Удалить</button><span style="flex:1"></span><button class="btn btn-g" data-close>Отмена</button><button class="btn btn-p" data-tm-save>' + ic('save') + ' Сохранить</button></div>',
      { wide: true, mount(box, close) {
        const collect = bindTaskForm(box, t);
        box.querySelector('[data-tm-save]').onclick = async () => {
          const data = collect();
          if (!data) { toast('err', 'Проверьте поля', 'Обязательные поля отмечены красным'); return; }
          const dup = store.isDuplicate(data, t.id);
          if (dup) { toast('warn', 'Дубликат в ' + dup.pokazatel, 'Запись с такими номером, названием, описанием, типом работы, датой и показателем уже существует'); return; }
          const btn = box.querySelector('[data-tm-save]'); btn.disabled = true;
          let r;
          try { r = await store.updateTask(t.id, data); } catch (e) { r = { ok: false, message: e.message }; }
          btn.disabled = false;
          if (!r.ok) { toast('err', 'Не сохранено', r.message); return; }
          close(); if ($('#regBody')) updateRegistry();
          toast('ok', 'Сохранено', 'Изменения задачи ' + data.number + ' записаны');
        };
        box.querySelector('[data-tm-del]').onclick = () => confirmDlg('Удалить задачу ' + t.number + '?', 'Запись будет удалена из реестра управления «' + store.mgmtName() + '» и перенесена в журнал удалённых.', async () => {
          close();
          const res = await store.deleteTasks([t.id]);
          if ($('#regBody')) updateRegistry();
          if (res.failed.length) toast('err', 'Не удалено', 'Запись осталась в реестре');
          else toast('ok', 'Удалено', 'Запись перенесена в журнал удалённых');
        });
      } });
  } else {
    openModal('<h3>Задача ' + esc(t.number) + '</h3><div class="chips" style="display:flex;gap:7px;margin:6px 0 14px">' + chips + '</div>' +
      '<div class="dr-row"><span>Ссылка JIRA</span><b>' + jira + '</b></div>' +
      '<div class="dr-row"><span>Название</span><b>' + esc(t.name) + '</b></div>' +
      '<div class="dr-desc">' + esc(t.description || '—') + '</div>' +
      '<div class="dr-row"><span>Тип работы</span><b style="font-weight:600;font-size:12.5px">' + esc(t.work_type || '—') + '</b></div>' +
      '<div class="dr-row"><span>Дата</span><b class="mono">' + fmt(t.date) + '</b></div>' +
      '<div class="dr-row"><span>Автор записи</span><b class="mono">@' + esc(t.user || '—') + '</b></div>' +
      '<div class="m-actions"><span class="hint" style="margin-right:auto;align-self:center">Сотрудник редактирует только свои записи</span><button class="btn btn-g" data-close>Закрыть</button></div>',
      { wide: true });
  }
}

export function renderNewTask(root) {
  root.innerHTML = '<div class="page-head" style="justify-content:center;text-align:center"><div><h2>Новая задача</h2><p>Управление ' + esc(store.mgmtName()) + ' · обязательные поля отмечены <span style="color:var(--danger)">*</span></p></div></div>' +
    '<div class="card card-p form-card">' + taskFormHTML(null) +
    '<div class="m-actions" style="margin-top:26px"><button class="btn btn-g" data-nt-clear>' + ic('undo') + ' Очистить</button><button class="btn btn-p" data-nt-save>' + ic('plus') + ' Добавить задачу</button></div></div>';
  const collect = bindTaskForm(root, null);
  root.querySelector('[data-nt-save]').onclick = async () => {
    const data = collect();
    if (!data) { toast('err', 'Проверьте поля', 'Номер (с дефисом), название, показатель, тип работы, описание и дата обязательны'); return; }
    const dup = store.isDuplicate(data, null);
    if (dup) { toast('warn', 'Дубликат в ' + dup.pokazatel, 'Такая запись уже есть в реестре'); return; }
    const btn = root.querySelector('[data-nt-save]'); btn.disabled = true;
    let r;
    try { r = await store.createTask(data); } catch (e) { r = { ok: false, message: e.message }; }
    btn.disabled = false;
    if (!r.ok) { toast('err', 'Не сохранено', r.message); return; }
    toast('ok', 'Задача добавлена', data.number + ' · ' + data.pokazatel, { label: 'Открыть реестр', fn() { location.hash = '#/registry'; } });
    renderNewTask(root);
  };
  root.querySelector('[data-nt-clear]').onclick = () => renderNewTask(root);
}