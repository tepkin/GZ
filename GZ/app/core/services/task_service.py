"""M-CO-04: оркестрация CRUD задач + права + аудит + журнал удалённых."""
from __future__ import annotations

from app.core.domain import validation
from app.core.services.audit_service import AuditService
from app.storage.repositories.deleted_repo import DeletedRepository
from app.storage.repositories.task_repo import TaskRepository

OPTIONAL_FIELDS = ('task_type', 'status', 'creation_date', 'deadline', 'component')


class TaskService:
    def __init__(self, repo: TaskRepository, audit: AuditService, deleted: DeletedRepository):
        self.repo = repo
        self.audit = audit
        self.deleted = deleted

    async def list_tasks(self, table: str) -> list[dict]:
        return await self.repo.get_all(table)

    async def create(self, table: str, raw: dict, username: str) -> tuple[bool, str, int | None]:
        ok, err, payload = validation.validate_task_payload(raw)
        if not ok:
            return False, err, None
        payload['user'] = username
        dup, pok = await self.repo.find_duplicate(table, payload)
        if dup:
            return False, f'Дубликат в {pok}', None
        new_id = await self.repo.insert(table, payload)
        self.audit.record_action('create', username, f'{table}:{payload["number"]}')
        return True, 'Задача добавлена', new_id

    async def update(self, table: str, task_id: int, raw: dict, username: str, is_admin: bool) -> tuple[bool, str]:
        row = await self.repo.get_by_id(table, task_id)
        if row is None:
            return False, 'Задача не найдена'
        if not is_admin and (row.get('user') or '').lower() != username.lower():
            return False, 'Только свои задачи'
        ok, err, payload = validation.validate_task_payload(raw)
        if not ok:
            return False, err
        for k in OPTIONAL_FIELDS:
            if k not in raw:
                payload[k] = row.get(k)
        payload['user'] = row.get('user') or username
        payload['id'] = task_id
        dup, pok = await self.repo.find_duplicate(table, payload, exclude_id=task_id)
        if dup:
            return False, f'Дубликат в {pok}'
        await self.repo.update(table, payload)
        self.audit.record_action('update', username, f'{table}:{payload["number"]}')
        return True, 'Сохранено'

    async def delete(self, table: str, task_id: int, username: str, is_admin: bool) -> tuple[bool, str]:
        row = await self.repo.get_by_id(table, task_id)
        if row is None:
            return False, 'Задача не найдена'
        if not is_admin and (row.get('user') or '').lower() != username.lower():
            return False, 'Только свои задачи'
        await self.repo.delete(table, task_id)
        self.deleted.append(row, table, username or 'Неизвестно')
        self.audit.record_delete(row, username or 'Неизвестно')
        self.audit.record_action('delete', username, f'{table}:{row.get("number", "")}')
        return True, 'Удалено'