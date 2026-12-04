"""M-API-03: админка (пользователи, путь БД)."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends

from app.api import deps
from app.api.schemas import DbPathIn, MessageOut, UserCreateIn, UserUpdateIn
from app.runtime import Runtime
from app.storage.schema import check_database_structure

router = APIRouter(prefix='/admin', tags=['admin'])


@router.get('/users')
def list_users(session: dict = Depends(deps.require_admin),
               runtime: Runtime = Depends(deps.get_runtime)):
    return runtime.admin.list_users()


@router.post('/users', response_model=MessageOut)
def create_user(body: UserCreateIn, session: dict = Depends(deps.require_admin),
                runtime: Runtime = Depends(deps.get_runtime)):
    ok, msg = runtime.admin.create_user(body.username, body.password, body.is_admin, body.full_name)
    runtime.audit.record_action('admin_create_user', session['username'], body.username.lower())
    return MessageOut(ok=ok, message=msg)


@router.put('/users/{username}', response_model=MessageOut)
def update_user(username: str, body: UserUpdateIn, session: dict = Depends(deps.require_admin),
                runtime: Runtime = Depends(deps.get_runtime)):
    ok, msg = runtime.admin.update_user(username, password=body.password, is_admin=body.is_admin,
                                        full_name=body.full_name, current_user=session['username'])
    runtime.audit.record_action('admin_update_user', session['username'], username.lower())
    return MessageOut(ok=ok, message=msg)


@router.delete('/users/{username}', response_model=MessageOut)
def delete_user(username: str, session: dict = Depends(deps.require_admin),
                runtime: Runtime = Depends(deps.get_runtime)):
    ok, msg = runtime.admin.delete_user(username, session['username'])
    runtime.audit.record_action('admin_delete_user', session['username'], username.lower())
    return MessageOut(ok=ok, message=msg)


@router.get('/db-path')
def get_db_path(session: dict = Depends(deps.require_admin),
                runtime: Runtime = Depends(deps.get_runtime)):
    return {'path': str(runtime.db_path)}


@router.post('/db-path', response_model=MessageOut)
async def set_db_path(body: DbPathIn, session: dict = Depends(deps.require_admin),
                      runtime: Runtime = Depends(deps.get_runtime)):
    ok, msg = await runtime.admin.set_db_path(body.path, check_database_structure)
    if ok:
        runtime.set_db_path(Path(body.path.strip()))
        runtime.audit.record_action('admin_set_db_path', session['username'], body.path)
    return MessageOut(ok=ok, message=msg)