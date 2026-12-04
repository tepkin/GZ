"""M-ST-07: адаптер deletion_log.csv (1:1) + structured log для прочих действий (до Этапа B)."""
from __future__ import annotations

import csv
import json
import logging
from datetime import datetime
from pathlib import Path

log = logging.getLogger('audit')

HEADER = ['Номер задачи', 'УЗ автора', 'Дата задачи', 'УЗ кто удалил', 'Дата и время удаления']


class AuditRepository:
    def __init__(self, log_file: Path):
        self.path = log_file

    def log_deletion(self, task_number: str, author: str, task_date: str, deleter: str) -> bool:
        """Контракт legacy: пустой номер -> пропускаем; ошибки не пробрасываются."""
        if not task_number:
            return False
        timestamp = datetime.now().strftime('%d.%m.%Y %H:%M:%S')
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            file_exists = self.path.is_file()
            with self.path.open('a', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                if not file_exists:
                    writer.writerow(HEADER)
                writer.writerow([task_number, author or 'Неизвестно', task_date or '',
                                 deleter or 'Неизвестно', timestamp])
            return True
        except Exception as e:
            log.error("deletion_log.csv: %s", e)
            return False

    def log_action(self, action: str, username: str, entity: str, changes: dict | None = None) -> None:
        """До Этапа B (таблица audit_log) прочие действия идут в structured log."""
        log.info(json.dumps({'action': action, 'user': username, 'entity': entity,
                             'changes': changes or {}}, ensure_ascii=False))