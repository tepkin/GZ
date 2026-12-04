"""M-ST-03: репозиторий задач. Имя таблицы — только из реестра (whitelist)."""
from __future__ import annotations

from pathlib import Path

from app.storage.connection import connect
from app.storage.registry import is_known_table

_INSERT = '''INSERT INTO "{t}" (link, number, task_type, pokazatel, status, creation_date,
name, work_type, description, date, deadline, component, user)
VALUES (:link, :number, :task_type, :pokazatel, :status, :creation_date,
:name, :work_type, :description, :date, :deadline, :component, :user)'''

_UPDATE = '''UPDATE "{t}" SET link=:link, number=:number, task_type=:task_type, pokazatel=:pokazatel,
status=:status, creation_date=:creation_date, name=:name, work_type=:work_type,
description=:description, date=:date, deadline=:deadline, component=:component,
user=:user WHERE id=:id'''


class TaskRepository:
    def __init__(self, db_path: Path):
        self.db_path = db_path

    async def get_all(self, table: str) -> list[dict]:
        assert is_known_table(table)
        async with connect(self.db_path) as db:
            cursor = await db.execute(f'SELECT * FROM "{table}" ORDER BY date DESC')
            return [dict(row) for row in await cursor.fetchall()]

    async def get_by_id(self, table: str, task_id: int) -> dict | None:
        assert is_known_table(table)
        async with connect(self.db_path) as db:
            cursor = await db.execute(f'SELECT * FROM "{table}" WHERE id = ?', (task_id,))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def insert(self, table: str, data: dict) -> int:
        assert is_known_table(table)
        async with connect(self.db_path) as db:
            cursor = await db.execute(_INSERT.format(t=table), data)
            await db.commit()
            return cursor.lastrowid

    async def update(self, table: str, data: dict) -> None:
        assert is_known_table(table)
        async with connect(self.db_path) as db:
            await db.execute(_UPDATE.format(t=table), data)
            await db.commit()

    async def delete(self, table: str, task_id: int) -> None:
        assert is_known_table(table)
        async with connect(self.db_path) as db:
            await db.execute(f'DELETE FROM "{table}" WHERE id = ?', (task_id,))
            await db.commit()

    async def find_duplicate(self, table: str, data: dict, exclude_id: int | None = None) -> tuple[bool, str | None]:
        """Строгая проверка по 6 полям; NULL-поля сравниваются как NULL."""
        assert is_known_table(table)
        fields = ('number', 'name', 'description', 'work_type', 'date', 'pokazatel')
        conditions, params = [], []
        for field in fields:
            value = data.get(field)
            conditions.append(f"{field} IS NULL" if value is None else f"{field} = ?")
            if value is not None:
                params.append(value)
        query = f'SELECT pokazatel FROM "{table}" WHERE {" AND ".join(conditions)}'
        if exclude_id is not None:
            query += ' AND id != ?'
            params.append(exclude_id)
        async with connect(self.db_path) as db:
            cursor = await db.execute(query, params)
            row = await cursor.fetchone()
            return (True, row[0]) if row else (False, None)