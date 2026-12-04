"""M-API-05: отчёт за период (xlsx)."""
from __future__ import annotations

import io
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.api import deps
from app.core.domain.validation import parse_display_date
from app.runtime import Runtime

router = APIRouter(prefix='/export', tags=['export'])


@router.get('/report')
async def report(date_from: str, date_to: str, session: dict = Depends(deps.require_user),
                 runtime: Runtime = Depends(deps.get_runtime)):
    fi = parse_display_date(date_from)
    ti = parse_display_date(date_to)
    if fi is None or ti is None:
        raise HTTPException(status_code=400, detail='Неверный формат даты')
    tasks = await runtime.task_service().list_tasks(deps.current_table(session))
    data = runtime.export_service.build_report(tasks, fi, ti)
    if data is None:
        raise HTTPException(status_code=404, detail='Нет данных')
    name = f"report_{datetime.now():%Y-%m-%d}.xlsx"
    return StreamingResponse(
        io.BytesIO(data),
        media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        headers={'Content-Disposition': f'attachment; filename="{name}"'})