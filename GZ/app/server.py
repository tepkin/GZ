"""Точка входа нового бэкенда: FastAPI + раздача статики.

Запуск:
    python -m app.server     # из корня продукта (ROOT)
    python app/server.py     # работает после вставки ROOT в sys.path (ниже)
Порт 8000; Swagger для отладки: /docs.
"""
from __future__ import annotations

import sys
from pathlib import Path

# Прямой запуск файла (python app/server.py, будущий exe): ROOT в sys.path,
# иначе пакет app невидим. Для `python -m app.server` вставка безвредна.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

if sys.platform == 'win32':
    import asyncio
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import mimetypes
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

# Реестр Windows может отдавать .js/.woff2 с неверным MIME:
# модульные скрипты блокируются строгим проверком браузера. Форсируем верные типы.
mimetypes.add_type('text/javascript', '.js')
mimetypes.add_type('text/javascript', '.mjs')
mimetypes.add_type('text/css', '.css')
mimetypes.add_type('font/woff2', '.woff2')

from app.api.routers import admin, auth, dashboard, export, journal, plans, tasks
from app.config import static_dir
from app.runtime import build_runtime


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.runtime = build_runtime()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title='GZ Task Tracker API', version='0.2.0', lifespan=lifespan)
    app.include_router(auth.router, prefix='/api/v1')
    app.include_router(tasks.router, prefix='/api/v1')
    app.include_router(dashboard.router, prefix='/api/v1')
    app.include_router(export.router, prefix='/api/v1')
    app.include_router(admin.router, prefix='/api/v1')
    app.include_router(journal.router, prefix='/api/v1')
    app.include_router(plans.router, prefix='/api/v1')
    static = static_dir()
    if static.is_dir():
        app.mount('/', StaticFiles(directory=str(static), html=True), name='static')
    return app


app = create_app()


if __name__ == '__main__':
    uvicorn.run('app.server:app', host='0.0.0.0', port=8000, reload=False)