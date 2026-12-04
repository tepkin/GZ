"""M-ST-01: единая фабрика подключений SQLite (WAL, busy_timeout, row_factory)."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

BUSY_TIMEOUT_MS = 5000


@asynccontextmanager
async def connect(db_path: Path):
    """Подключение с боевыми pragma; соединение закрывается всегда."""
    db = await aiosqlite.connect(db_path)
    try:
        db.row_factory = aiosqlite.Row
        await db.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA foreign_keys=ON")
        yield db
    finally:
        await db.close()


@asynccontextmanager
async def transaction(db_path: Path):
    """Транзакция: commit на успехе, rollback при любом исключении."""
    async with connect(db_path) as db:
        try:
            yield db
            await db.commit()
        except Exception:
            await db.rollback()
            raise