"""M-API-01: логин, выход, текущий пользователь, публичная сводка для экрана входа."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response

from app.api import deps
from app.api.schemas import LoginIn, MeOut
from app.runtime import Runtime
from app.storage.registry import list_managements

router = APIRouter(prefix='/auth', tags=['auth'])


@router.get('/preview')
async def preview(runtime: Runtime = Depends(deps.get_runtime)):
    total = 0
    for m in list_managements():
        try:
            total += len(await runtime.task_repo().get_all(m.table_name))
        except Exception:
            pass
    return {'tasks_total': total, 'managements': len(list_managements()), 'users': len(runtime.users.list_all())}


@router.post('/login')
def login(body: LoginIn, response: Response, runtime: Runtime = Depends(deps.get_runtime)):
    rec = runtime.auth.authenticate(body.username, body.password)
    if rec is None:
        return {'ok': False, 'message': 'Неверный логин или пароль'}
    token = deps.start_session(runtime, body.username.strip().lower(), bool(rec.get('is_admin', False)), body.remember)
    response.set_cookie(deps.COOKIE, token, httponly=True, samesite='lax',
                        max_age=int((deps.REMEMBER_TTL if body.remember else deps.SESSION_TTL).total_seconds()))
    return {'ok': True, 'message': 'Добро пожаловать!'}


@router.post('/logout')
def logout(request: Request, response: Response, runtime: Runtime = Depends(deps.get_runtime)):
    deps.end_session(runtime, request)
    response.delete_cookie(deps.COOKIE)
    return {'ok': True, 'message': 'Выход выполнен'}


@router.get('/me', response_model=MeOut)
def me(session: dict = Depends(deps.require_user), runtime: Runtime = Depends(deps.get_runtime)):
    mgmt = deps.current_management(session)
    rec = runtime.users.get_by_username(session['username']) or {}
    return MeOut(username=session['username'], is_admin=session['is_admin'],
                 full_name=rec.get('full_name', ''),
                 management_code=mgmt.code, management_name=mgmt.name)