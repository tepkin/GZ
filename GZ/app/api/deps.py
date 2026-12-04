"""Зависимости: сессия (cookie), роли, текущее управление пользователя."""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta

from fastapi import HTTPException, Request

from app.runtime import Runtime
from app.storage.registry import by_table, default, get

COOKIE = 'gz_sid'
SESSION_TTL = timedelta(hours=8)
REMEMBER_TTL = timedelta(days=30)


def get_runtime(request: Request) -> Runtime:
    return request.app.state.runtime


def get_session(request: Request) -> dict | None:
    runtime: Runtime = request.app.state.runtime
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    session = runtime.sessions.get(token)
    if session is None:
        return None
    if datetime.now() > session['expires']:
        runtime.sessions.pop(token, None)
        return None
    return session


def require_user(request: Request) -> dict:
    session = get_session(request)
    if session is None:
        raise HTTPException(status_code=401, detail='Не авторизован')
    return session


def require_admin(request: Request) -> dict:
    session = require_user(request)
    if not session['is_admin']:
        raise HTTPException(status_code=403, detail='Только для администраторов')
    return session


def start_session(runtime: Runtime, username: str, is_admin: bool, remember: bool = True) -> str:
    token = secrets.token_urlsafe(32)
    ttl = REMEMBER_TTL if remember else SESSION_TTL
    runtime.sessions[token] = {'username': username, 'is_admin': is_admin,
                               'table_name': default().table_name,
                               'expires': datetime.now() + ttl}
    return token


def end_session(runtime: Runtime, request: Request) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        runtime.sessions.pop(token, None)


def current_table(session: dict) -> str:
    return session.get('table_name') or default().table_name


def current_management(session: dict):
    return by_table(current_table(session)) or get(default().code)