"""Pydantic-контракты запросов/ответов /api/v1."""
from __future__ import annotations

from pydantic import BaseModel


class LoginIn(BaseModel):
    username: str
    password: str
    remember: bool = True


class MeOut(BaseModel):
    username: str
    is_admin: bool
    full_name: str = ''
    management_code: str
    management_name: str


class ManagementOut(BaseModel):
    code: str
    name: str
    table: str
    sort_order: int


class ManagementSwitchIn(BaseModel):
    code: str


class TaskIn(BaseModel):
    number: str
    name: str
    description: str
    pokazatel: str
    work_type: str
    date: str
    task_type: str | None = None
    status: str | None = None
    creation_date: str | None = None
    deadline: str | None = None
    component: str | None = None


class MessageOut(BaseModel):
    ok: bool
    message: str


class UserCreateIn(BaseModel):
    username: str
    password: str
    is_admin: bool = False
    full_name: str = ''


class UserUpdateIn(BaseModel):
    password: str | None = None
    is_admin: bool | None = None
    full_name: str | None = None


class DbPathIn(BaseModel):
    path: str