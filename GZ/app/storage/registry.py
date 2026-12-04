"""M-ST-02: реестр управлений.

Этап A: источник - константы (официальные названия, решение D2).
Этап B: внутренность заменяется таблицей managements, контракт НЕ меняется.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Management:
    code: str
    name: str
    table_name: str
    sort_order: int


_REGISTRY: tuple[Management, ...] = (
    Management(code='ur', name='Развития', table_name='tasks_ur', sort_order=1),
    Management(code='ucpr', name='Цифровизации', table_name='tasks_ucpr', sort_order=2),
)

_BY_CODE = {m.code: m for m in _REGISTRY}
_BY_TABLE = {m.table_name: m for m in _REGISTRY}
_BY_NAME = {m.name: m for m in _REGISTRY}
DEFAULT_CODE = 'ur'


def list_managements() -> list[Management]:
    return list(_REGISTRY)


def get(code: str) -> Management:
    return _BY_CODE[code]


def by_table(table_name: str) -> Management | None:
    return _BY_TABLE.get(table_name)


def by_name(name: str) -> Management | None:
    return _BY_NAME.get(name)


def default() -> Management:
    return _BY_CODE[DEFAULT_CODE]


def table_for(code: str) -> str:
    return _BY_CODE[code].table_name


def is_known_table(table_name: str) -> bool:
    """Whitelist-проверка имени таблицы (защита от инъекций в идентификаторах)."""
    return table_name in _BY_TABLE