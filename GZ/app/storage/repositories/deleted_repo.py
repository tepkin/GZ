"""M-ST-07b: журнал удалённых задач (полная строка + table_name + deleted_by + trans с мс)."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path


class DeletedRepository:
    def __init__(self, path: Path):
        self.path = path

    def _load(self) -> list:
        if not self.path.is_file():
            return []
        try:
            return json.loads(self.path.read_text(encoding='utf-8'))
        except Exception:
            return []

    def _save(self, rows: list) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(rows, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        except Exception:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def append(self, row: dict, table_name: str, deleted_by: str) -> None:
        rows = self._load()
        rec = dict(row)
        rec['table_name'] = table_name
        rec['deleted_by'] = deleted_by
        rec['trans'] = datetime.now().isoformat(timespec='milliseconds')
        rows.insert(0, rec)
        self._save(rows)

    def list(self, q: str = '') -> list:
        rows = self._load()
        if q:
            ql = q.lower()
            rows = [r for r in rows
                    if ql in str(r.get('number', '')).lower() or ql in str(r.get('deleted_by', '')).lower()]
        return rows