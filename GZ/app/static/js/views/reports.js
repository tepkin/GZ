import { esc, ic, iso, fmt, parseRu, today } from '../util.js';
import { api, ApiError } from '../api.js';
import { toast, openModal, dateFieldHTML, bindDateField } from '../ui.js';

export function openReport() {
  const mStart = new Date(today().getFullYear(), today().getMonth(), 1);
  let from = iso(mStart), to = iso(today());
  openModal('<h3>Отчёт за период</h3><p class="m-sub">Excel-книга: лист на каждый показатель, строка «Итого», гиперссылки на задачи. Доступно всем пользователям.</p>' +
    '<div class="form-grid"><div class="field"><label>С даты</label>' + dateFieldHTML('rFrom', from) + '</div>' +
    '<div class="field"><label>По дату</label>' + dateFieldHTML('rTo', to) + '</div></div>' +
    '<div class="m-actions"><button class="btn btn-g" data-close>Отмена</button><button class="btn btn-p" data-r-go>' + ic('download') + ' Сформировать</button></div>',
    { mount(box, close) {
      bindDateField(box, 'rFrom', v => { from = v; });
      bindDateField(box, 'rTo', v => { to = v; });
      box.querySelector('[data-r-go]').onclick = async () => {
        const fi = parseRu(box.querySelector('[data-df="rFrom"]').value), ti = parseRu(box.querySelector('[data-df="rTo"]').value);
        if (!fi || !ti) { toast('err', 'Неверный формат даты', 'Укажите период в формате дд.мм.гггг'); return; }
        if (ti < fi) { toast('err', 'Некорректный период', 'Дата «по» раньше даты «с»'); return; }
        const btn = box.querySelector('[data-r-go]'); btn.disabled = true;
        try {
          const blob = await api.blob('/export/report?date_from=' + encodeURIComponent(fmt(fi)) + '&date_to=' + encodeURIComponent(fmt(ti)));
          const a = document.createElement('a');
          a.href = URL.createObjectURL(blob); a.download = 'report_' + iso(today()) + '.xlsx'; a.click();
          setTimeout(() => URL.revokeObjectURL(a.href), 4000);
          close(); toast('ok', 'Отчёт сформирован', 'Период: ' + fmt(fi) + ' — ' + fmt(ti));
        } catch (e) {
          if (e instanceof ApiError && e.status === 404) toast('warn', 'Нет данных', 'За выбранный период записей нет');
          else toast('err', 'Ошибка отчёта', e.message);
        }
        btn.disabled = false;
      };
    } });
}