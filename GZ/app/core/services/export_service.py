"""M-CO-07: отчёт за период (xlsx, 1:1 с legacy; импорт XLSX не переносится, D1)."""
from __future__ import annotations

import io
from datetime import datetime

import pandas as pd

from app.core.domain.models import JIRA_BASE_URL, POKAZATELS
from app.core.utils.dates import format_date


class ExportService:
    def build_report(self, tasks: list[dict], date_from_iso: str, date_to_iso: str) -> bytes | None:
        df = pd.DataFrame(tasks)
        if df.empty:
            return None
        df['date_dt'] = pd.to_datetime(df['date'], errors='coerce')
        df = df[(df['date_dt'] >= date_from_iso) & (df['date_dt'] <= date_to_iso)].copy()
        df.drop(columns=['date_dt'], inplace=True)
        if df.empty:
            return None
        df['date'] = df['date'].apply(format_date)
        out = io.BytesIO()
        with pd.ExcelWriter(out, engine='openpyxl') as writer:
            for pok in POKAZATELS:
                sub = df[df['pokazatel'] == pok][['number', 'name', 'description', 'work_type', 'date', 'user']]
                if sub.empty:
                    continue
                sub = sub.rename(columns={'number': 'Номер задачи', 'name': 'Название',
                                          'description': 'Описание', 'work_type': 'Тип работы',
                                          'date': 'Дата', 'user': 'Пользователь'}).reset_index(drop=True)
                sub.index += 1
                sub.index.name = 'Порядковый номер'
                sub.loc['Итого'] = [len(sub), '', '', '', '', '']
                sub.to_excel(writer, sheet_name=pok, index=True)
                ws = writer.sheets[pok]
                for r in range(2, len(sub) + 2):
                    val = ws.cell(row=r, column=2).value
                    if val and isinstance(val, str) and '-' in val:
                        ws.cell(row=r, column=2).hyperlink = f"{JIRA_BASE_URL}{val}"
        out.seek(0)
        return out.getvalue()