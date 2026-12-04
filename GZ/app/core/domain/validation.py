"""M-CO-02: правила валидации задачи (1:1 с бизнес-правилами матрицы)."""
from __future__ import annotations

from datetime import datetime

from app.core.domain.models import JIRA_BASE_URL, POKAZATELS

DUPLICATE_STRICT = ('number', 'name', 'description', 'work_type', 'date', 'pokazatel')


def parse_display_date(value: str | None) -> str | None:
    """ДД.ММ.ГГГГ -> ГГГГ-ММ-ДД; пустая строка -> None; мусор -> None."""
    v = (value or '').strip()
    if not v:
        return None
    for fmt in ('%d.%m.%Y', '%Y-%m-%d'):
        try:
            return datetime.strptime(v, fmt).strftime('%Y-%m-%d')
        except ValueError:
            continue
    return None


def strip_jira(number: str) -> str:
    """Убирает базу JIRA из номера, если пользователь вставил ссылку целиком."""
    return (number or '').replace(JIRA_BASE_URL, '').strip()


def validate_task_payload(data: dict) -> tuple[bool, str, dict]:
    """Проверка обязательных полей и номера; возвращает (ok, ошибка, нормализованный payload)."""
    number = strip_jira(data.get('number'))
    name = (data.get('name') or '').strip()
    description = (data.get('description') or '').strip()
    pokazatel = (data.get('pokazatel') or '').strip()
    work_type = (data.get('work_type') or '').strip()
    date_iso = parse_display_date(data.get('date'))

    if not all([number, name, description, pokazatel, work_type]) or date_iso is None:
        return False, 'Заполните все обязательные поля', {}
    if '-' not in number:
        return False, 'Номер задачи должен содержать дефис', {}
    if pokazatel not in POKAZATELS:
        return False, 'Неизвестный показатель', {}

    payload = {
        'link': f"{JIRA_BASE_URL}{number}",
        'number': number,
        'task_type': (data.get('task_type') or '').strip() or None,
        'pokazatel': pokazatel,
        'status': (data.get('status') or '').strip() or None,
        'creation_date': parse_display_date(data.get('creation_date')),
        'name': name,
        'work_type': work_type,
        'description': description,
        'date': date_iso,
        'deadline': parse_display_date(data.get('deadline')),
        'component': (data.get('component') or '').strip() or None,
    }
    return True, '', payload