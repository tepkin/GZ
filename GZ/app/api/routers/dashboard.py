"""M-API-04: данные дашборда (оформление — на фронте)."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api import deps
from app.runtime import Runtime

router = APIRouter(prefix='/dashboard', tags=['dashboard'])


@router.get('/stats')
async def stats(date_from: str, date_to: str, mode: str = 'auto',
                session: dict = Depends(deps.require_user),
                runtime: Runtime = Depends(deps.get_runtime)):
    mgmt = deps.current_management(session)
    return await runtime.dashboard_service().stats(deps.current_table(session),
                                                   mgmt.name, date_from, date_to, mode)