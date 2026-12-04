"""Проверка структуры БД (M-ST-03, часть контракта репозитория задач).

Улучшения относительно монолита (зафиксированы в матрице):
- имя таблицы проходит whitelist реестра управлений (защита от SQL-инъекции);
- регистронезависимое сравнение имён колонок;
- check_database_structure проверяет ВСЕ таблицы управлений, не только дефолтную.
Контракт прежний: (bool, str) без исключений наружу.
"""
from __future__ import annotations

from pathlib import Path

import aiosqlite

from app.storage.registry import is_known_table, list_managements

REQUIRED_COLUMNS = {'id', 'name', 'number', 'pokazatel', 'work_type', 'description', 'date', 'user'}


async def validate_table(db_path: Path, table_name: str) -> tuple[bool, str]:
    """Проверка одной таблицы: существование файла, таблицы и обязательных колонок."""
    if not is_known_table(table_name):
        return False, f"Неизвестное имя таблицы: {table_name}"
    if not db_path.is_file():
        return False, f"Файл базы данных не найден: {db_path.absolute()}"
    try:
        async with aiosqlite.connect(db_path) as db:
            cursor = await db.execute(f'PRAGMA table_info("{table_name}")')
            existing = {str(r[1]).lower() for r in await cursor.fetchall()}
        if not existing:
            return False, f"Таблица '{table_name}' не найдена в базе данных"
        missing = {c for c in REQUIRED_COLUMNS if c.lower() not in existing}
        if missing:
            return False, f"В таблице '{table_name}' отсутствуют обязательные поля: {', '.join(sorted(missing))}"
        return True, f"OK (таблица: {table_name})"
    except Exception as e:
        return False, f"Ошибка проверки структуры базы: {str(e)}"


async def check_database_structure(db_path: Path) -> tuple[bool, str]:
    """Проверка всех таблиц управлений из реестра (а не только дефолтной)."""
    checked = []
    for m in list_managements():
        ok, msg = await validate_table(db_path, m.table_name)
        if not ok:
            return False, msg
        checked.append(m.table_name)
    return True, f"OK (таблицы: {', '.join(checked)})"