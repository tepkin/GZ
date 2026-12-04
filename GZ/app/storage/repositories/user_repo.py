"""M-ST-04: адаптер users.json (Этап A). Атомарная запись; расширения совместимы с legacy."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path


class UserRepository:
    def __init__(self, users_file: Path):
        self.path = users_file

    def _load(self) -> dict:
        if not self.path.is_file():
            return {}
        return json.loads(self.path.read_text(encoding='utf-8')).get('users', {})

    def _save(self, users: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump({'users': users}, f, ensure_ascii=False, indent=4)
            os.replace(tmp, self.path)
        except Exception:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def list_all(self) -> dict:
        return self._load()

    def get_by_username(self, username: str) -> dict | None:
        return self._load().get(username.lower())

    def create(self, username: str, password_hash: str, is_admin: bool, full_name: str = '') -> None:
        users = self._load()
        users[username.lower()] = {
            'password': password_hash,
            'is_admin': bool(is_admin),
            'full_name': full_name,
            'created_at': datetime.now().strftime('%d.%m.%Y %H:%M:%S'),
            'last_login': '',
        }
        self._save(users)

    def update(self, username: str, *, password_hash: str | None = None,
               is_admin: bool | None = None, full_name: str | None = None) -> None:
        users = self._load()
        rec = users.get(username.lower())
        if rec is None:
            return
        if password_hash is not None:
            rec['password'] = password_hash
        if is_admin is not None:
            rec['is_admin'] = bool(is_admin)
        if full_name is not None:
            rec['full_name'] = full_name
        self._save(users)

    def touch_last_login(self, username: str) -> None:
        users = self._load()
        rec = users.get(username.lower())
        if rec is None:
            return
        rec['last_login'] = datetime.now().strftime('%d.%m.%Y %H:%M:%S')
        self._save(users)

    def delete(self, username: str) -> None:
        users = self._load()
        users.pop(username.lower(), None)
        self._save(users)