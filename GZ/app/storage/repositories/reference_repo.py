"""M-ST-05: адаптер pokazatel_types.json. Костыли (strip, fallback) живут ТОЛЬКО здесь."""
from __future__ import annotations

import json
from pathlib import Path

FALLBACK = {
    'Развития': {'Показатель 1': [], 'Показатель 2': []},
    'Цифровизации': {'Показатель 1': [], 'Показатель 2': []},
}


def _strip_keys(obj):
    if isinstance(obj, dict):
        return {str(k).strip(): _strip_keys(v) for k, v in obj.items()}
    return obj


class ReferenceRepository:
    def __init__(self, types_file: Path):
        self.path = types_file
        self._cache: dict | None = None

    def _load(self) -> dict:
        if self._cache is not None:
            return self._cache
        if not self.path.is_file():
            self._cache = FALLBACK
            return self._cache
        try:
            data = _strip_keys(json.loads(self.path.read_text(encoding='utf-8')))
            if 'Развития' in data or 'Цифровизации' in data:
                self._cache = data
            else:
                self._cache = {'Развития': data, 'Цифровизации': data}
        except Exception:
            self._cache = FALLBACK
        return self._cache

    def get_work_types(self, pokazatel: str, management: str) -> list[str]:
        return self._load().get(str(management).strip(), {}).get(str(pokazatel).strip(), [])

    def reload(self) -> None:
        self._cache = None