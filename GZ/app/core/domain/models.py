"""M-CO-01: константы домена и носители данных (словари совместимы с legacy-схемой БД)."""
from __future__ import annotations

JIRA_BASE_URL = "https://itpm.mos.ru/browse/"

POKAZATELS: tuple[str, ...] = ('Показатель 1', 'Показатель 2')

MODE_QUARTER = 'По отношению к кварталу'
MODE_YEAR = 'По отношению к году'
MODE_AUTO = 'auto'

TASK_COLUMNS = ('link', 'number', 'task_type', 'pokazatel', 'status', 'creation_date',
                'name', 'work_type', 'description', 'date', 'deadline', 'component', 'user')