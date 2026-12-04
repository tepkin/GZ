"""M-ST-06: адаптер dashboard_plans.json (поведение 1:1, включая шаблон и {} при ошибке)."""
from __future__ import annotations

import json
from pathlib import Path


class PlanRepository:
    def __init__(self, plans_file: Path, managements: tuple[str, ...], pokazatels: tuple[str, ...]):
        self.path = plans_file
        self.managements = managements
        self.pokazatels = pokazatels

    def get_plans(self) -> dict:
        if not self.path.is_file():
            tpl = {m: {p: {'annual': 0} for p in self.pokazatels} for m in self.managements}
            try:
                self.path.write_text(json.dumps(tpl, ensure_ascii=False, indent=2), encoding='utf-8')
            except Exception:
                pass
            return tpl
        try:
            return json.loads(self.path.read_text(encoding='utf-8'))
        except Exception:
            return {}