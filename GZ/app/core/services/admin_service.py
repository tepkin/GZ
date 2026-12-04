"""M-CO-09: пользователи и настройка БД (конфиг сохраняется ТОЛЬКО после валидации)."""
from __future__ import annotations

import json
from pathlib import Path

from app.core.services.auth_service import hash_password
from app.storage.repositories.user_repo import UserRepository
from app.storage.schema import check_database_structure


class AdminService:
    def __init__(self, users: UserRepository, config_file: Path):
        self.users = users
        self.config_file = config_file

    def list_users(self) -> list[dict]:
        return [{'username': u,
                 'full_name': d.get('full_name', ''),
                 'is_admin': bool(d.get('is_admin', False)),
                 'created_at': d.get('created_at', ''),
                 'last_login': d.get('last_login', '')}
                for u, d in self.users.list_all().items()]

    def create_user(self, username: str, password: str, is_admin: bool, full_name: str = '') -> tuple[bool, str]:
        u = username.strip().lower()
        if not u:
            return False, 'Логин не может быть пустым'
        if self.users.get_by_username(u) is not None:
            return False, 'Пользователь уже существует'
        self.users.create(u, hash_password(password), is_admin, full_name.strip())
        return True, 'Пользователь добавлен'

    def update_user(self, username: str, *, password: str | None, is_admin: bool | None,
                    full_name: str | None, current_user: str) -> tuple[bool, str]:
        u = username.strip().lower()
        if self.users.get_by_username(u) is None:
            return False, 'Пользователь не найден'
        if u == current_user and is_admin is False:
            return False, 'Нельзя понизить себя в роли'
        self.users.update(u, password_hash=hash_password(password) if password else None,
                          is_admin=is_admin, full_name=full_name)
        return True, 'Изменения сохранены'

    def delete_user(self, username: str, current_user: str) -> tuple[bool, str]:
        u = username.strip().lower()
        if u == 'tep':
            return False, 'Нельзя удалить главного администратора'
        if u == current_user:
            return False, 'Нельзя удалить самого себя'
        if self.users.get_by_username(u) is None:
            return False, 'Пользователь не найден'
        self.users.delete(u)
        return True, 'Пользователь удалён'

    async def set_db_path(self, raw_path: str, validate) -> tuple[bool, str]:
        """validate — async-функция проверки структуры всех таблиц (schema.check_database_structure)."""
        p = Path(raw_path.strip())
        if not p.is_file() or p.suffix.lower() != '.db':
            return False, 'Файл не существует или расширение не .db'
        valid, msg = await validate(p)
        if not valid:
            return False, msg
        self.config_file.write_text(json.dumps({'db_path': str(p)}, ensure_ascii=False), encoding='utf-8')
        return True, f'Подключение успешно. {msg}'