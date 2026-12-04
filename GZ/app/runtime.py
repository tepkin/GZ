"""DI-контейнер: сборка репозиториев и сервисов; текущий путь БД изменяем (админка)."""
from __future__ import annotations

from pathlib import Path

from app.config import Settings, load_settings
from app.core.domain.models import POKAZATELS
from app.core.services.admin_service import AdminService
from app.core.services.audit_service import AuditService
from app.core.services.auth_service import AuthService
from app.core.services.dashboard_service import DashboardService
from app.core.services.export_service import ExportService
from app.core.services.reference_service import ReferenceService
from app.core.services.task_service import TaskService
from app.storage.repositories.audit_repo import AuditRepository
from app.storage.repositories.deleted_repo import DeletedRepository
from app.storage.repositories.plan_repo import PlanRepository
from app.storage.repositories.reference_repo import ReferenceRepository
from app.storage.repositories.task_repo import TaskRepository
from app.storage.repositories.user_repo import UserRepository
from app.storage.registry import list_managements


class Runtime:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.db_path: Path = settings.db_path
        self.sessions: dict[str, dict] = {}

        self.users = UserRepository(settings.root / 'users.json')
        self.reference = ReferenceRepository(settings.root / 'pokazatel_types.json')
        self.plans = PlanRepository(settings.root / 'dashboard_plans.json',
                                    tuple(m.name for m in list_managements()), POKAZATELS)
        self.audit_repo = AuditRepository(settings.root / 'deletion_log.csv')
        self.deleted = DeletedRepository(settings.root / 'deleted_journal.json')

        self.auth = AuthService(self.users)
        self.audit = AuditService(self.audit_repo)
        self.reference_service = ReferenceService(self.reference)
        self.export_service = ExportService()
        self.admin = AdminService(self.users, settings.root / 'config.json')
        self._task_repo_cache: dict[Path, TaskRepository] = {}

    def task_repo(self) -> TaskRepository:
        repo = self._task_repo_cache.get(self.db_path)
        if repo is None:
            repo = TaskRepository(self.db_path)
            self._task_repo_cache[self.db_path] = repo
        return repo

    def task_service(self) -> TaskService:
        return TaskService(self.task_repo(), self.audit, self.deleted)

    def dashboard_service(self) -> DashboardService:
        return DashboardService(self.task_repo(), self.plans)

    def set_db_path(self, p: Path) -> None:
        self.db_path = p
        self._task_repo_cache.clear()


def build_runtime() -> Runtime:
    return Runtime(load_settings())