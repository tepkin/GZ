"""M-CO-08: построение аудит-событий; единая точка для всех сервисов."""
from __future__ import annotations

from app.storage.repositories.audit_repo import AuditRepository


class AuditService:
    def __init__(self, repo: AuditRepository):
        self.repo = repo

    def record_delete(self, task: dict, deleter: str) -> bool:
        return self.repo.log_deletion(task.get('number', ''), task.get('user', ''),
                                      task.get('date', ''), deleter)

    def record_action(self, action: str, username: str, entity: str, changes: dict | None = None) -> None:
        self.repo.log_action(action, username, entity, changes)