"""M-API-07: планы показателей (информационное отображение; редактирование — в файле)."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api import deps
from app.runtime import Runtime

router = APIRouter(prefix='/plans', tags=['plans'])


@router.get('')
def plans(session: dict = Depends(deps.require_user),
          runtime: Runtime = Depends(deps.get_runtime)):
    return runtime.plans.get_plans()