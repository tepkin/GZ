"""M-CO-03: аутентификация (legacy SHA-256; bcrypt-прогрессия — Этап B)."""
from __future__ import annotations

import hashlib

from app.storage.repositories.user_repo import UserRepository


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


class AuthService:
    def __init__(self, users: UserRepository):
        self.users = users

    def authenticate(self, username: str, password: str) -> dict | None:
        rec = self.users.get_by_username(username.strip().lower())
        if rec is None or hash_password(password) != rec.get('password'):
            return None
        self.users.touch_last_login(username.strip().lower())
        return rec

    @staticmethod
    def is_admin_record(rec: dict) -> bool:
        return bool(rec.get('is_admin', False))