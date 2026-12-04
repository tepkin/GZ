"""M-API-06: журнал удалённых задач (полная строка + table_name + deleted_by + trans)."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api import deps
from app.runtime import Runtime

router = APIRouter(prefix='/journal', tags=['journal'])


@router.get('/deleted')
def deleted(q: str = '', session: dict = Depends(deps.require_admin),
            runtime: Runtime = Depends(deps.get_runtime)):
    return runtime.deleted.list(q)