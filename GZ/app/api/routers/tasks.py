"""M-API-02: задачи + переключение управления + справочник видов работ."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.api import deps
from app.api.schemas import ManagementOut, ManagementSwitchIn, MessageOut, TaskIn
from app.runtime import Runtime
from app.storage.registry import get, list_managements
from app.storage.schema import validate_table

router = APIRouter(tags=['tasks'])


@router.get('/managements', response_model=list[ManagementOut])
def managements():
    return [ManagementOut(code=m.code, name=m.name, table=m.table_name,
                          sort_order=m.sort_order)
            for m in list_managements()]


@router.post('/session/management', response_model=MessageOut)
async def switch_management(body: ManagementSwitchIn, session: dict = Depends(deps.require_user),
                            runtime: Runtime = Depends(deps.get_runtime)):
    mgmt = get(body.code) if body.code in [m.code for m in list_managements()] else None
    if mgmt is None:
        raise HTTPException(status_code=400, detail='Неизвестное управление')
    valid, msg = await validate_table(runtime.db_path, mgmt.table_name)
    if not valid:
        return MessageOut(ok=False, message=msg)
    session['table_name'] = mgmt.table_name
    return MessageOut(ok=True, message=f'Переключено на: {mgmt.name}')


@router.get('/tasks')
async def list_tasks(session: dict = Depends(deps.require_user),
                     runtime: Runtime = Depends(deps.get_runtime)):
    return await runtime.task_service().list_tasks(deps.current_table(session))


@router.post('/tasks')
async def create_task(body: TaskIn, session: dict = Depends(deps.require_user),
                      runtime: Runtime = Depends(deps.get_runtime)):
    ok, msg, new_id = await runtime.task_service().create(deps.current_table(session),
                                                          body.model_dump(), session['username'])
    if not ok:
        return {'ok': False, 'message': msg}
    return {'ok': True, 'message': msg, 'id': new_id}


@router.put('/tasks/{task_id}', response_model=MessageOut)
async def update_task(task_id: int, body: TaskIn, session: dict = Depends(deps.require_user),
                      runtime: Runtime = Depends(deps.get_runtime)):
    ok, msg = await runtime.task_service().update(deps.current_table(session), task_id,
                                                  body.model_dump(exclude_unset=True), session['username'],
                                                  session['is_admin'])
    if not ok:
        return MessageOut(ok=False, message=msg)
    return MessageOut(ok=True, message=msg)


@router.delete('/tasks/{task_id}', response_model=MessageOut)
async def delete_task(task_id: int, session: dict = Depends(deps.require_user),
                      runtime: Runtime = Depends(deps.get_runtime)):
    ok, msg = await runtime.task_service().delete(deps.current_table(session), task_id,
                                                  session['username'], session['is_admin'])
    if not ok:
        return MessageOut(ok=False, message=msg)
    return MessageOut(ok=True, message=msg)


@router.get('/work-types')
def work_types(pokazatel: str, session: dict = Depends(deps.require_user),
               runtime: Runtime = Depends(deps.get_runtime)):
    mgmt = deps.current_management(session)
    return runtime.reference_service.work_types_for(pokazatel, mgmt.name)