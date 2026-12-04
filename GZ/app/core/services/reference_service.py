"""M-CO-05: выдача видов работ по управлению и показателю."""
from __future__ import annotations

from app.storage.repositories.reference_repo import ReferenceRepository


class ReferenceService:
    def __init__(self, repo: ReferenceRepository):
        self.repo = repo

    def work_types_for(self, pokazatel: str, management_name: str) -> list[str]:
        return self.repo.get_work_types(pokazatel, management_name)