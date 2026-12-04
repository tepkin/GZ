"""M-CO-11: операторы встроенных фильтров шапки таблицы (поведение 1:1)."""
from __future__ import annotations

FILTER_OPS = [
    ('eq',            'Равно'),
    ('ne',            'Не равно'),
    ('contains',      'Содержит'),
    ('startswith',    'Начинается с'),
    ('endswith',      'Заканчивается на'),
    ('notcontains',   'Не содержит'),
    ('notstartswith', 'Не начинается с'),
    ('notendswith',   'Не заканчивается на'),
]


def apply_filter_op(cell_value, op: str, filter_value: str) -> bool:
    """Проверка значения ячейки по оператору (регистронезависимо); пустой фильтр пропускает все."""
    cv = str(cell_value or '').lower().strip()
    fv = str(filter_value or '').lower().strip()
    if not fv:
        return True
    if op == 'eq':            return cv == fv
    if op == 'ne':            return cv != fv
    if op == 'contains':      return fv in cv
    if op == 'startswith':    return cv.startswith(fv)
    if op == 'endswith':      return cv.endswith(fv)
    if op == 'notcontains':   return fv not in cv
    if op == 'notstartswith': return not cv.startswith(fv)
    if op == 'notendswith':   return not cv.endswith(fv)
    return True