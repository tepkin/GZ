"""Точка входа нового бэкенда: FastAPI + раздача статики фронта.

Запуск: python -m app.server   (порт 8000; монолит NiceGUI живёт на 50000 до переключения).
Отладка связи бек<->фронт: Swagger UI на http://localhost:8000/docs
"""
from __future__ import annotations

import sys

if sys.platform == 'win32':
    import asyncio
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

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