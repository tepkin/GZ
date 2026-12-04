"""Конфигурация приложения (M-APP).

Пути резолвятся от APP_ROOT (каталог исполняемого файла при сборке exe/sh
или каталог репозитория при запуске из исходников). Молчаливых откатов нет:
любая проблема конфига пишется в лог явным предупреждением.
legacy config.json мог сохраняться в cp1251 - читаем обе кодировки.
"""
from __future__ import annotations

import json
import logging
import sys
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)


def app_root() -> Path:
    """Каталог размещения приложения (exe-бандл или исходники)."""
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def static_dir(root: Path | None = None) -> Path:
    """Каталог статики фронта: рядом с exe в бандле, внутри пакета в исходниках."""
    root = root or app_root()
    if getattr(sys, 'frozen', False):
        return root / 'static'
    return Path(__file__).resolve().parent / 'static'


@dataclass(frozen=True)
class Settings:
    root: Path
    db_path: Path

    @property
    def backups_dir(self) -> Path:
        return self.root / 'backups'


def _read_config_dict(cfg: Path) -> dict:
    """JSON из файла в utf-8 или cp1251 (legacy); иначе исключение."""
    raw = cfg.read_bytes()
    last: Exception | None = None
    for enc in ('utf-8', 'cp1251'):
        try:
            return json.loads(raw.decode(enc))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            last = exc
    raise ValueError(f'config.json: нечитаемый формат ({last})')


def load_settings(root: Path | None = None) -> Settings:
    """Читает config.json рядом с APP_ROOT; при любой проблеме - явный warning в лог."""
    root = root or app_root()
    db = root / 'tasks.db'
    cfg = root / 'config.json'
    if cfg.is_file():
        try:
            data = _read_config_dict(cfg)
            p = Path(data.get('db_path') or '')
            if p.is_file():
                db = p
            else:
                log.warning("config.json: db_path недоступен (%s), использую %s", p, db)
        except Exception as exc:
            log.warning("config.json нечитаем (%s), использую %s", exc, db)
    else:
        log.info("config.json отсутствует, db_path по умолчанию: %s", db)
    return Settings(root=root, db_path=db)