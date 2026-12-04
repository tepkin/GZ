"""M-CO-10: даты и кварталы.

format_date - поведение 1:1 с монолитом.
q_bounds_yq/quarter_bounds - дополнительно валидируют вход (q 1..4, int offset):
исправление известного дефекта монолита (ValueError наружу при q=0/5).
excel_serial_to_date НЕ переносится (D1: импорт строится с нуля при потребности).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta


def format_date(iso_date: str | None) -> str:
    """ISO -> ДД.ММ.ГГГГ (со временем, если в строке было время); при ошибке - исходная строка."""
    if not iso_date:
        return ''
    try:
        has_time = ' ' in iso_date
        dt = datetime.fromisoformat(iso_date.replace(' ', 'T') if has_time else iso_date)
        return dt.strftime('%d.%m.%Y %H:%M:%S') if has_time else dt.strftime('%d.%m.%Y')
    except ValueError:
        return iso_date


def q_bounds_yq(year: int, q: int) -> tuple[date, date]:
    """Границы календарного квартала (включительно) для года и номера квартала."""
    if isinstance(year, bool) or not isinstance(year, int):
        raise ValueError(f"year must be int, got {year!r}")
    if isinstance(q, bool) or not isinstance(q, int) or not 1 <= q <= 4:
        raise ValueError(f"quarter must be 1..4, got {q!r}")
    m_start = (q - 1) * 3 + 1
    m_end = q * 3
    last = (datetime(year, m_end, 28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return datetime(year, m_start, 1).date(), last.date()


def quarter_bounds(offset: int = 0) -> tuple[str, str]:
    """Границы квартала в ISO; offset=0 - текущий, отрицательный - прошлые."""
    if isinstance(offset, bool) or not isinstance(offset, int):
        raise ValueError(f"offset must be int, got {offset!r}")
    now = datetime.now()
    q = (now.month - 1) // 3 + 1 + offset
    year = now.year
    while q < 1:
        q += 4
        year -= 1
    while q > 4:
        q -= 4
        year += 1
    a, b = q_bounds_yq(year, q)
    return a.isoformat(), b.isoformat()


def quarters_in_range(d1: date, d2: date) -> list[tuple[int, int]]:
    """Список (год, квартал), пересекающих период [d1, d2]."""
    qs: list[tuple[int, int]] = []
    y, q = d1.year, (d1.month - 1) // 3 + 1
    last = (d2.year, (d2.month - 1) // 3 + 1)
    while (y, q) <= last:
        qs.append((y, q))
        q += 1
        if q == 5:
            q, y = 1, y + 1
    return qs


def task_dt(value) -> datetime | None:
    """Дата задачи как datetime на 00:00:00; при любом мусоре - None."""
    try:
        return datetime.fromisoformat(str(value)[:10])
    except Exception:
        return None