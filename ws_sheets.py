import sys
import json
import socket
import hashlib
import csv
import io
import asyncio
from pathlib import Path
from datetime import datetime, timedelta
import pandas as pd
import aiosqlite
from nicegui import ui, app

#────────────────────────────────────────────────
# Event loop для Windows
#────────────────────────────────────────────────
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

#────────────────────────────────────────────────
# Автоматическое определение IP в локальной сети
#────────────────────────────────────────────────
def get_local_ip() -> str:
    hostname = socket.gethostname()
    try:
        ip_list = socket.gethostbyname_ex(hostname)[2]
        valid_ips = [ip for ip in ip_list if not ip.startswith('127.') and ip.count('.') == 3]
        if valid_ips:
            return valid_ips[0]
    except Exception:
        pass
    return '127.0.0.1'

#────────────────────────────────────────────────
# КОНСТАНТЫ
#────────────────────────────────────────────────
JIRA_BASE_URL = "https://itpm.mos.ru/browse/"
CONFIG_FILE = Path('config.json')
TYPES_FILE  = Path('pokazatel_types.json')
USERS_FILE  = Path('users.json')
LOG_FILE = Path('deletion_log.csv')
PLANS_FILE = Path('dashboard_plans.json')  # НОВОЕ: планы по показателям на кварталы
DB_FILE: Path | None = None
current_refresh_table = None
current_refresh_dashboard = None  # НОВОЕ: хук обновления дашборда (переключение управления)
current_on_theme_change = None  # НОВОЕ: хук смены темы (перекраска дашборда)
current_task_form = None  # Для мгновенного обновления типов работ
REQUIRED_COLUMNS = {'id', 'name', 'number', 'pokazatel', 'work_type', 'description', 'date', 'user'}

#────────────────────────────────────────────────
# ОПЕРАТОРЫ ФИЛЬТРОВ КОЛОНОК (встроенный поиск в шапке таблицы)
#────────────────────────────────────────────────
FILTER_OPS = [
    ('eq',            'Равно'),
    ('ne',            'Не равно'),
    ('contains',      'Содержит'),
    ('startswith',    'Начинается с'),
    ('endswith',      'Заканчивается на'),
    ('notcontains',   'Не содержит'),
    ('notstartswith', 'Не начинается с'),
    ('notendswith',   'Не заканчивается на'),
]

def apply_filter_op(cell_value, op: str, filter_value: str) -> bool:
    """Проверка значения ячейки по оператору фильтра (регистронезависимо)."""
    cv = str(cell_value or '').lower().strip()
    fv = str(filter_value or '').lower().strip()
    if not fv:
        return True
    if op == 'eq':            return cv == fv
    if op == 'ne':            return cv != fv
    if op == 'contains':      return fv in cv
    if op == 'startswith':    return cv.startswith(fv)
    if op == 'endswith':      return cv.endswith(fv)
    if op == 'notcontains':   return fv not in cv
    if op == 'notstartswith': return not cv.startswith(fv)
    if op == 'notendswith':   return not cv.endswith(fv)
    return True

POKAZATEL_TYPES = {}

#────────────────────────────────────────────────
# НАСТРОЙКИ ТАБЛИЦ БД
#────────────────────────────────────────────────
AVAILABLE_TABLES = {
    'Развития': 'tasks_ur',
    'Цифровизации': 'tasks_ucpr',
}
DEFAULT_TABLE_NAME = 'tasks_ur'

#────────────────────────────────────────────────
# Инициализация пользователей
#────────────────────────────────────────────────
def init_users():
    if not USERS_FILE.is_file():
        admin_hash = hashlib.sha256('m2CN86YL'.encode()).hexdigest()
        default_users = {"users": {"tep": {"password": admin_hash, "is_admin": True}}}
        with USERS_FILE.open('w', encoding='utf-8') as f:
            json.dump(default_users, f, ensure_ascii=False, indent=4)

init_users()

#────────────────────────────────────────────────
# Загрузка типов из JSON (поддержка вложенной структуры)
#────────────────────────────────────────────────
def _strip_keys(obj):
    """Рекурсивно убирает пробелы по краям ключей словаря:
    в pokazatel_types.json ключи могут быть с хвостовыми пробелами,
    а код обращается по чистым именам ('Развития', 'Показатель 1')."""
    if isinstance(obj, dict):
        return {str(k).strip(): _strip_keys(v) for k, v in obj.items()}
    return obj

def load_pokazatel_types():
    global POKAZATEL_TYPES
    fallback = {
        "Развития": {"Показатель 1": [], "Показатель 2": []},
        "Цифровизации": {"Показатель 1": [], "Показатель 2": []}
    }
    if not TYPES_FILE.is_file():
        print("❌ Файл pokazatel_types.json не найден!")
        POKAZATEL_TYPES = fallback
        return
    try:
        with TYPES_FILE.open(encoding='utf-8') as f:
            data = _strip_keys(json.load(f))
        # Проверяем новую структуру (по управлениям)
        if "Развития" in data or "Цифровизации" in data:
            POKAZATEL_TYPES = data
            print("✅ Загружены типы работ из JSON (структура по управлениям)")
        else:
            # Старая структура (плоская), дублируем для обоих управлений
            POKAZATEL_TYPES = {"Развития": data, "Цифровизации": data}
            print("✅ Загружены типы работ из JSON (старая структура, продублирована)")
    except json.JSONDecodeError as e:
        print(f"❌ Ошибка формата JSON: {e}")
        POKAZATEL_TYPES = fallback
    except Exception as e:
        print(f"❌ Не удалось прочитать JSON: {e}")
        POKAZATEL_TYPES = fallback

#────────────────────────────────────────────────
# ЛОГИРОВАНИЕ
#────────────────────────────────────────────────
def log_deletion(task_number: str, author: str, task_date: str, deleter: str):
    if not task_number: return
    timestamp = datetime.now().strftime('%d.%m.%Y %H:%M:%S')
    file_exists = LOG_FILE.is_file()
    try:
        with LOG_FILE.open('a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow(['Номер задачи', 'УЗ автора', 'Дата задачи', 'УЗ кто удалил', 'Дата и время удаления'])
            writer.writerow([task_number, author or 'Неизвестно', task_date or '', deleter or 'Неизвестно', timestamp])
        print(f"✅ Удаление logged: {task_number} (удалил {deleter})")
    except Exception as e:
        print(f"❌ Ошибка записи в deletion_log.csv: {e}")

#────────────────────────────────────────────────
# Проверка структуры конкретной таблицы
#────────────────────────────────────────────────
async def validate_table(db_path: Path, table_name: str) -> tuple[bool, str]:
    if not db_path.is_file(): return False, f"Файл базы данных не найден: {db_path.absolute()}"
    try:
        async with aiosqlite.connect(db_path) as db:
            cursor = await db.execute(f'PRAGMA table_info("{table_name}")')
            existing = {r[1] for r in await cursor.fetchall()}
            if not existing: return False, f"Таблица '{table_name}' не найдена в базе данных"
            missing = REQUIRED_COLUMNS - existing
            if missing: return False, f"В таблице '{table_name}' отсутствуют обязательные поля: {', '.join(sorted(missing))}"
            return True, f"OK (таблица: {table_name})"
    except Exception as e:
        return False, f"Ошибка проверки структуры базы: {str(e)}"

#────────────────────────────────────────────────
# Проверка структуры базы (динамическое имя таблицы)
#────────────────────────────────────────────────
async def check_database_structure(db_path: Path) -> tuple[bool, str]:
    return await validate_table(db_path, DEFAULT_TABLE_NAME)

#────────────────────────────────────────────────
# Загрузка конфига БД
#────────────────────────────────────────────────
def load_or_init_config() -> Path:
    if CONFIG_FILE.is_file():
        try:
            with CONFIG_FILE.open(encoding='utf-8') as f:
                data = json.load(f)
            p = Path(data.get('db_path', 'tasks.db'))
            if p.is_file(): return p
        except Exception:
            pass
    return Path('tasks.db')

#────────────────────────────────────────────────
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ДЛЯ ВЫБОРА ТАБЛИЦЫ
#────────────────────────────────────────────────
def get_user_table_name() -> str:
    return app.storage.user.get('table_name', DEFAULT_TABLE_NAME)

def set_user_table_name(table_name: str):
    app.storage.user['table_name'] = table_name

#────────────────────────────────────────────────
# Проверка дубликатов
#────────────────────────────────────────────────
async def is_duplicate_strict(db_path: Path, data: dict, exclude_id: int | None = None) -> tuple[bool, str | None]:
    table_name = get_user_table_name()
    async with aiosqlite.connect(db_path) as db:
        conditions, params = [], []
        for field in ['number', 'name', 'description', 'work_type', 'date', 'pokazatel']:
            value = data.get(field)
            conditions.append(f"{field} IS NULL" if value is None else f"{field} = ?")
            if value is not None: params.append(value)
        query = f'SELECT pokazatel FROM "{table_name}" WHERE {" AND ".join(conditions)}'
        if exclude_id is not None:
            query += ' AND id != ?'
            params.append(exclude_id)
        cursor = await db.execute(query, params)
        row = await cursor.fetchone()
        return (True, row[0]) if row else (False, None)

async def is_duplicate_import(db_path: Path, data: dict, exclude_id: int | None = None) -> tuple[bool, str | None]:
    table_name = get_user_table_name()
    async with aiosqlite.connect(db_path) as db:
        conditions, params = [], []
        for field in ['number', 'name', 'description', 'work_type', 'date']:
            value = data.get(field)
            conditions.append(f"{field} IS NULL" if value is None else f"{field} = ?")
            if value is not None: params.append(value)
        query = f'SELECT pokazatel FROM "{table_name}" WHERE {" AND ".join(conditions)}'
        if exclude_id is not None:
            query += ' AND id != ?'
            params.append(exclude_id)
        cursor = await db.execute(query, params)
        row = await cursor.fetchone()
        return (True, row[0]) if row else (False, None)

#────────────────────────────────────────────────
# БАЗОВЫЕ ОПЕРАЦИИ С БД
#────────────────────────────────────────────────
async def load_all_tasks(db_path: Path) -> list[dict]:
    table_name = get_user_table_name()
    async with aiosqlite.connect(db_path) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(f'SELECT * FROM "{table_name}" ORDER BY date DESC')
        return [dict(row) for row in await cursor.fetchall()]

async def insert_task(db_path: Path, data: dict):
    table_name = get_user_table_name()
    async with aiosqlite.connect(db_path) as db:
        await db.execute(f'''INSERT INTO "{table_name}" (link, number, task_type, pokazatel, status, creation_date, name, work_type, description, date, deadline, component, user)
                             VALUES (:link, :number, :task_type, :pokazatel, :status, :creation_date, :name, :work_type, :description, :date, :deadline, :component, :user)''', data)
        await db.commit()

async def update_task(db_path: Path, data: dict):
    table_name = get_user_table_name()
    async with aiosqlite.connect(db_path) as db:
        await db.execute(f'''UPDATE "{table_name}" SET link=:link, number=:number, task_type=:task_type, pokazatel=:pokazatel, status=:status,
                             creation_date=:creation_date, name=:name, work_type=:work_type, description=:description, date=:date,
                             deadline=:deadline, component=:component, user=:user WHERE id=:id''', data)
        await db.commit()

async def delete_task(db_path: Path, task_id: int):
    table_name = get_user_table_name()
    async with aiosqlite.connect(db_path) as db:
        await db.execute(f'DELETE FROM "{table_name}" WHERE id = ?', (task_id,))
        await db.commit()

#────────────────────────────────────────────────
# ФОРМАТИРОВАНИЕ ДАТ
#────────────────────────────────────────────────
def format_date(iso_date: str | None) -> str:
    if not iso_date: return ''
    try:
        dt = datetime.fromisoformat(iso_date.replace(' ', 'T')) if ' ' in iso_date else datetime.fromisoformat(iso_date)
        return dt.strftime('%d.%m.%Y %H:%M:%S') if ' ' in iso_date else dt.strftime('%d.%m.%Y')
    except ValueError:
        return iso_date

def excel_serial_to_date(value):
    if pd.isna(value) or value is None: return None
    if isinstance(value, (pd.Timestamp, datetime)): return value.strftime('%Y-%m-%d')
    if isinstance(value, str):
        try: return pd.to_datetime(value).strftime('%Y-%m-%d')
        except: pass
    try:
        return (datetime(1899, 12, 30) + timedelta(days=int(float(value)))).strftime('%Y-%m-%d')
    except: return None

#────────────────────────────────────────────────
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
#────────────────────────────────────────────────
def get_work_types(pokazatel: str, management: str = None) -> list[str]:
    if management is None:
        table_to_mgmt = {v: k for k, v in AVAILABLE_TABLES.items()}
        management = table_to_mgmt.get(get_user_table_name(), 'Развития')
    # защитный strip: ключи после _strip_keys чистые, но допускаем любые входные строки
    return POKAZATEL_TYPES.get(str(management).strip(), {}).get(str(pokazatel).strip(), [])

async def show_date_picker(target_input: ui.input, initial_value: str | None = None, on_selected=None):
    """Календарь выбора даты; on_selected — необязательный колбэк (значение дд.мм.гггг)."""
    if initial_value is None:
        initial_value = datetime.now().strftime('%Y-%m-%d')
    else:
        try:
            initial_value = datetime.strptime(initial_value, '%d.%m.%Y').strftime('%Y-%m-%d')
        except ValueError:
            initial_value = datetime.now().strftime('%Y-%m-%d')
    russian_locale = {
        "days": ["Воскресенье", "Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота"],
        "daysShort": ["Вс", "Пн", "Вт", "Ср", "Чт", "Пт", "Сб"],
        "months": ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"],
        "monthsShort": ["Янв", "Фев", "Мар", "Апр", "Май", "Июн", "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек"],
        "firstDayOfWeek": 1,
        "today": "Сегодня"
    }
    with ui.dialog(value=True).props('persistent') as date_dlg, ui.card().classes('w-80'):
        ui.label('Выберите дату').classes('text-lg font-medium mb-3')
        date_pick = ui.date(value=initial_value).props(f'mask="DD.MM.YYYY" :locale={json.dumps(russian_locale, ensure_ascii=False)}')
        def _apply_selected():
            if on_selected:
                on_selected(target_input.value)
        async def handle_date_change():
            if date_pick.value:
                try: target_input.value = datetime.fromisoformat(date_pick.value).strftime('%d.%m.%Y')
                except: target_input.value = date_pick.value
                ui.notify(f'Выбрана дата: {target_input.value}', type='positive', timeout=1200)
                _apply_selected()
                date_dlg.close()
        date_pick.on_value_change(handle_date_change)
        async def set_today():
            target_input.value = datetime.now().strftime('%d.%m.%Y')
            date_pick.set_value(datetime.now().strftime('%Y-%m-%d'))
            _apply_selected()
            date_dlg.close()
        with ui.row().classes('justify-end gap-4 mt-6 w-full'):
            ui.button('Сегодня', on_click=set_today, color='amber-8').props('flat dense')
            ui.button('Отмена', on_click=date_dlg.close, color='grey-8').props('flat')
    date_dlg.open()

#────────────────────────────────────────────────
# АУТЕНТИФИКАЦИЯ
#────────────────────────────────────────────────
def load_users() -> dict:
    return json.load(USERS_FILE.open(encoding='utf-8')).get('users', {}) if USERS_FILE.is_file() else {}

def save_users(users: dict):
    json.dump({"users": users}, USERS_FILE.open('w', encoding='utf-8'), ensure_ascii=False, indent=4)

def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

def is_authenticated() -> bool:
    return bool(app.storage.user.get('username'))

def get_current_user() -> str | None:
    return app.storage.user.get('username')

def is_admin() -> bool:
    return app.storage.user.get('is_admin', False)

#────────────────────────────────────────────────
# СТРАНИЦА ЛОГИНА
#────────────────────────────────────────────────
@ui.page('/')
async def login_page():
    if is_authenticated():
        ui.navigate.to('/main'); return
    with ui.element('div').classes('fixed inset-0 bg-gradient-to-br from-gray-950 via-indigo-950 to-purple-950 overflow-hidden'):
        ui.html('''<style>
body{overflow:hidden;margin:0;height:100vh}
.glow-bg{position:absolute;inset:0;background:radial-gradient(circle at 20% 30%,rgba(99,102,241,0.22) 0%,transparent 60%),radial-gradient(circle at 80% 70%,rgba(168,85,247,0.18) 0%,transparent 60%),radial-gradient(circle at 50% 50%,rgba(236,72,153,0.08) 0%,transparent 70%);animation:pulse 18s infinite alternate ease-in-out;pointer-events:none}
@keyframes pulse{0%{opacity:0.5;transform:scale(1)}100%{opacity:0.9;transform:scale(1.12)}}
.glass-card{background:rgba(30,41,59,0.32);backdrop-filter:blur(20px);-webkit-backdrop-filter:blur(20px);border:1px solid rgba(99,102,241,0.35);box-shadow:0 15px 50px rgba(0,0,0,0.8),inset 0 0 30px rgba(99,102,241,0.12);transition:all 0.5s cubic-bezier(0.34,1.56,0.64,1)}
.glass-card:hover{transform:translateY(-12px) scale(1.015);box-shadow:0 30px 70px rgba(99,102,241,0.4)}
.neon-input input:focus{border-color:#6366f1!important;box-shadow:0 0 0 6px rgba(99,102,241,0.4)!important;animation:neonFocus 1.5s infinite alternate}
@keyframes neonFocus{0%{box-shadow:0 0 0 6px rgba(99,102,241,0.4)}100%{box-shadow:0 0 0 10px rgba(99,102,241,0.6)}}
.neon-btn{background:linear-gradient(90deg,#6366f1,#a855f7,#ec4899);background-size:300% 300%;animation:gradientFlow 8s ease infinite;transition:all 0.4s}
@keyframes gradientFlow{0%{background-position:0% 50%}50%{background-position:100% 50%}100%{background-position:0% 50%}}
.neon-btn:hover{transform:translateY(-4px) scale(1.03);box-shadow:0 20px 50px rgba(99,102,241,0.7)}
.title-glow{text-shadow:0 0 20px #6366f1,0 0 40px #a855f7,0 0 60px #ec4899;animation:glowPulse 4s infinite alternate}
@keyframes glowPulse{0%{text-shadow:0 0 20px #6366f1,0 0 40px #a855f7,0 0 60px #ec4899}100%{text-shadow:0 0 40px #6366f1,0 0 70px #a855f7,0 0 100px #ec4899}}
.particle{position:absolute;border-radius:50%;pointer-events:none;animation:particles 30s linear infinite}
@keyframes particles{0%{transform:translateY(0) rotate(0deg);opacity:1}100%{transform:translateY(-100vh) rotate(360deg);opacity:0}}
</style>
<div class="glow-bg"></div>
<div class="particle" style="left:10%;top:100%;width:4px;height:4px;background:#6366f1;animation-duration:25s"></div>
<div class="particle" style="left:20%;top:100%;width:3px;height:3px;background:#a855f7;animation-duration:35s;animation-delay:5s"></div>
<div class="particle" style="left:30%;top:100%;width:5px;height:5px;background:#ec4899;animation-duration:28s;animation-delay:10s"></div>
<div class="particle" style="left:40%;top:100%;width:4px;height:4px;background:#6366f1;animation-duration:32s;animation-delay:15s"></div>
<div class="particle" style="left:50%;top:100%;width:3px;height:3px;background:#a855f7;animation-duration:30s;animation-delay:20s"></div>
<div class="particle" style="left:60%;top:100%;width:5px;height:5px;background:#ec4899;animation-duration:26s;animation-delay:25s"></div>
<div class="particle" style="left:70%;top:100%;width:4px;height:4px;background:#6366f1;animation-duration:33s;animation-delay:30s"></div>
<div class="particle" style="left:80%;top:100%;width:3px;height:3px;background:#a855f7;animation-duration:29s;animation-delay:35s"></div>
<div class="particle" style="left:90%;top:100%;width:5px;height:5px;background:#ec4899;animation-duration:31s;animation-delay:40s"></div>
''')
        with ui.column().classes('absolute inset-0 flex flex-col items-center justify-center z-10 px-6 gap-10 md:gap-14'):
            ui.label('Авторизация').classes('text-5xl md:text-6xl font-black text-white tracking-widest title-glow text-center')
            with ui.card().classes('glass-card w-full max-w-md p-10 md:p-12 rounded-3xl flex flex-col items-center'):
                ui.label('Вход в систему').classes('text-3xl font-bold text-center text-white mb-10 tracking-wide')
                with ui.column().classes('w-full flex items-center'):
                    login_input = ui.input('Логин').classes('neon-input mb-8 text-xl w-full max-w-sm').props('outlined dense clearable')
                    password_input = ui.input('Пароль', password=True).classes('neon-input mb-12 text-xl w-full max-w-sm').props('outlined dense clearable')
                async def attempt_login():
                    users = load_users()
                    username, password = login_input.value.strip().lower(), password_input.value
                    if username in users and hash_password(password) == users[username]['password']:
                        app.storage.user.update({'username': username, 'is_admin': users[username]['is_admin']})
                        ui.notify('Добро пожаловать!', type='positive', position='top', timeout=2800)
                        ui.navigate.to('/main')
                    else:
                        ui.notify('Неверный логин или пароль', type='negative', position='top')
                ui.button('ВОЙТИ', on_click=attempt_login).classes('neon-btn w-full max-w-sm text-xl font-bold py-5 rounded-2xl text-white shadow-2xl').props('unelevated push')

#────────────────────────────────────────────────
# СТРАНИЦА АДМИНИСТРАТОРА
#────────────────────────────────────────────────
@ui.page('/admin')
async def admin_page():
    if not is_authenticated() or not is_admin():
        ui.navigate.to('/'); return
    ui.label('Панель администратора').classes('text-3xl font-bold text-center mt-8 mb-6')
    with ui.row().classes('absolute top-4 right-4 gap-3 items-center'):
        ui.button('Вернуться в задачи', on_click=lambda: ui.navigate.to('/main'), color='blue-7', icon='arrow_back').props('flat')
        async def logout():
            app.storage.user.clear(); ui.notify('Вы вышли из системы', type='info'); ui.navigate.to('/')
        ui.button('Выход', on_click=logout, color='red-7', icon='logout').props('flat')
    with ui.tabs().classes('text-lg mb-6') as admin_tabs:
        tab_db, tab_users = ui.tab('Настройка БД'), ui.tab('Управление пользователями')
    with ui.tab_panels(admin_tabs, value='Управление пользователями').classes('w-full max-w-4xl mx-auto'):
        with ui.tab_panel(tab_db):
            ui.label('Настройка подключения к базе данных').classes('text-xl mb-4')
            db_path_input = ui.input(label='Путь к файлу БД', value=str(DB_FILE.absolute()) if DB_FILE else '').classes('flex-grow w-full max-w-full mb-6')
            async def save_config_and_connect():
                global DB_FILE
                p = Path(db_path_input.value.strip())
                if not p.is_file() or p.suffix.lower() != '.db':
                    ui.notify('Файл не существует или расширение не .db', type='negative'); return
                DB_FILE = p
                valid, msg = await validate_table(DB_FILE, DEFAULT_TABLE_NAME)
                if not valid:
                    ui.notify(f'Ошибка:\n{msg}', type='negative', timeout=12000); return
                CONFIG_FILE.write_text(json.dumps({'db_path': str(DB_FILE)}, ensure_ascii=False))
                ui.notify(f'Подключение успешно.\n{msg}', type='positive')
            ui.button('Сохранить и проверить', on_click=save_config_and_connect, color='green-7').props('push unelevated').classes('mt-4')
        with ui.tab_panel(tab_users):
            ui.label('Управление пользователями').classes('text-xl mb-4')
            users_table = ui.table(columns=[{'name':'username','label':'Логин','field':'username','align':'left'},
                                            {'name':'is_admin','label':'Админ','field':'is_admin','align':'center'},
                                            {'name':'actions','label':'Действия','align':'center'}],
                                   rows=[], row_key='username', pagination={'rowsPerPage':10}).classes('w-full')
            def refresh_users_table():
                users_table.rows = [{'username': u, 'is_admin': 'Да' if d['is_admin'] else 'Нет'} for u, d in load_users().items()]
                users_table.update()
            refresh_users_table()
            users_table.add_slot('body-cell-actions', '''
                <q-td key="actions" :props="props">
                    <q-btn flat round dense icon="edit" @click="$parent.$emit('edit', props.row)" color="primary"/>
                    <q-btn flat round dense icon="delete" @click="$parent.$emit('delete', props.row)" color="negative"/>
                </q-td>''')
            async def on_row_edit(e): await edit_user_dialog(e.args['username'])
            async def on_row_delete(e): await delete_user_dialog(e.args['username'])
            users_table.on('edit', on_row_edit); users_table.on('delete', on_row_delete)
            async def add_user_dialog():
                with ui.dialog(value=True).props('persistent') as dlg, ui.card().classes('w-[300px] p-8'):
                    ui.label('Добавление пользователя').classes('text-lg font-bold mb-4')
                    new_username = ui.input('Логин').classes('w-full max-w-md mb-4')
                    new_password = ui.input('Пароль', value='123', password=True).classes('w-full max-w-md mb-4')
                    is_admin_check = ui.checkbox('Администратор').classes('mb-4')
                    async def add_user():
                        u = new_username.value.strip().lower()
                        if not u: ui.notify('Логин не может быть пустым', type='negative'); return
                        if u in load_users(): ui.notify('Пользователь уже существует', type='negative'); return
                        users = load_users(); users[u] = {'password': hash_password(new_password.value or '123'), 'is_admin': is_admin_check.value}
                        save_users(users); ui.notify('Пользователь добавлен', type='positive'); dlg.close(); refresh_users_table()
                    with ui.row().classes('justify-end gap-4 mt-4'):
                        ui.button('Отмена', on_click=dlg.close); ui.button('Добавить', on_click=add_user, color='green-7')
            async def edit_user_dialog(username):
                users = load_users()
                user_data = users.get(username.lower())
                if not user_data: return
                with ui.dialog(value=True).props('persistent') as dlg, ui.card().classes('w-96 p-6'):
                    ui.label(f'Редактирование {username}').classes('text-lg font-bold mb-4')
                    new_pass = ui.input('Новый пароль', password=True).classes('w-full mb-6').props('outlined')
                    is_admin_check = ui.checkbox('Администратор', value=user_data['is_admin']).classes('mb-6')
                    async def save_edit():
                        if not new_pass.value.strip(): ui.notify('Поле "Новый пароль" обязательно', type='negative'); return
                        users[username.lower()] = {'password': hash_password(new_pass.value), 'is_admin': is_admin_check.value}
                        save_users(users); ui.notify('Изменения сохранены', type='positive'); dlg.close(); refresh_users_table()
                    with ui.row().classes('justify-end gap-4 mt-6'):
                        ui.button('Отмена', on_click=dlg.close, color='grey-7').props('outline flat'); ui.button('Сохранить', on_click=save_edit, color='green-7').props('push')
            async def delete_user_dialog(username):
                if username.lower() == 'tep': ui.notify('Нельзя удалить главного администратора', type='negative'); return
                with ui.dialog(value=True).props('persistent') as dlg, ui.card().classes('w-96 p-6'):
                    ui.label('Удаление пользователя').classes('text-lg font-bold mb-4')
                    ui.label(f'Удалить {username}?').classes('mb-4')
                    async def confirm_delete():
                        users = load_users(); del users[username.lower()]; save_users(users)
                        ui.notify('Пользователь удалён', type='positive'); dlg.close(); refresh_users_table()
                    with ui.row().classes('justify-end gap-4 mt-4'):
                        ui.button('Отмена', on_click=dlg.close); ui.button('Удалить', on_click=confirm_delete, color='red-7')
            ui.button('Добавить пользователя', on_click=add_user_dialog, color='green-7').classes('mt-4 mb-2')

#────────────────────────────────────────────────
# ФОРМА СОЗДАНИЯ НОВОЙ ЗАДАЧИ
#────────────────────────────────────────────────
async def render_new_task_form():
    with ui.card().classes('w-full max-w-5xl mx-auto p-6 shadow-md'):
        ui.label('Новая задача').classes('text-xl font-semibold mb-4')
        number = ui.input('Номер задачи', placeholder='EIRC-12345').classes('w-full mb-3')
        name = ui.input('Название ФТ/Задачи').classes('w-full mb-3')
        pok = ui.radio(['Показатель 1', 'Показатель 2'], value='Показатель 1').props('inline dense').classes('mb-3')
        work_type = ui.select(options=[], label='Тип работы', with_input=True, clearable=True).classes('w-full mb-3')
        def update_work_type_opts():
            table_to_mgmt = {v: k for k, v in AVAILABLE_TABLES.items()}
            current_mgmt = table_to_mgmt.get(get_user_table_name(), 'Развития')
            work_type.options = get_work_types(pok.value, current_mgmt)
            if work_type.value not in work_type.options: work_type.value = None
            work_type.update()
        pok.on_value_change(update_work_type_opts)
        update_work_type_opts()
        description = ui.textarea('Описание работы').classes('w-full h-48 resize-y overflow-auto mb-6')
        date_str = datetime.now().strftime('%d.%m.%Y')
        date_in = ui.input('Дата', value=date_str).classes('w-44 mb-3').props('readonly').on('click', lambda: show_date_picker(date_in, date_in.value))
        with ui.expansion('Дополнительные поля').classes('w-full mb-3'):
            task_type = ui.input('Тип задачи').classes('w-full mb-3')
            status = ui.input('Статус').classes('w-full mb-3')
            creation_date_in = ui.input('Создано').classes('w-44 mb-3').props('readonly').on('click', lambda: show_date_picker(creation_date_in))
            deadline_in = ui.input('Срок').classes('w-44 mb-3').props('readonly').on('click', lambda: show_date_picker(deadline_in))
            component = ui.input('Компоненты').classes('w-full mb-3')
        async def save_new_task():
            if not date_in.value.strip(): ui.notify('Поле "Дата" обязательно', type='negative'); return
            try:
                d = datetime.strptime(date_in.value.strip(), '%d.%m.%Y').strftime('%Y-%m-%d')
                creation_d = datetime.strptime(creation_date_in.value.strip(), '%d.%m.%Y').strftime('%Y-%m-%d') if creation_date_in.value.strip() else None
                deadline_d = datetime.strptime(deadline_in.value.strip(), '%d.%m.%Y').strftime('%Y-%m-%d') if deadline_in.value.strip() else None
            except ValueError:
                ui.notify('Неверный формат даты', type='negative'); return
            short_number = (number.value or '').replace(JIRA_BASE_URL, '').strip()
            if '-' not in short_number or not all([short_number, (name.value or '').strip(), (description.value or '').strip(), pok.value, work_type.value]):
                ui.notify('Заполните все обязательные поля', type='negative'); return
            data = {
                'link': f"{JIRA_BASE_URL}{short_number}",
                'number': short_number,
                'task_type': (task_type.value or '').strip() or None,
                'pokazatel': pok.value,
                'status': (status.value or '').strip() or None,
                'creation_date': creation_d,
                'name': (name.value or '').strip(),
                'work_type': work_type.value,
                'description': (description.value or '').strip(),
                'date': d,
                'deadline': deadline_d,
                'component': (component.value or '').strip() or None,
                'user': get_current_user()
            }
            is_dup, existing_pok = await is_duplicate_strict(DB_FILE, data)
            if is_dup: ui.notify(f'Дубликат в {existing_pok}', type='warning'); return
            try:
                await insert_task(DB_FILE, data); ui.notify('Задача добавлена', type='positive')
            except Exception as e:
                ui.notify(f'Ошибка: {e}', type='negative'); return
            for inp in [number, name, description, task_type, status, component]: inp.value = ''
            work_type.value = None; date_in.value, creation_date_in.value, deadline_in.value = date_str, '', ''
        with ui.row().classes('justify-end mt-4'):
            ui.button('Добавить', on_click=save_new_task, color='green-7').props('push unelevated')
    class TaskFormUpdater:
        def __init__(self, wt_el, pok_el):
            self.wt = wt_el
            self.pok = pok_el
        def update(self):
            table_to_mgmt = {v: k for k, v in AVAILABLE_TABLES.items()}
            current_mgmt = table_to_mgmt.get(get_user_table_name(), 'Развития')
            self.wt.options = get_work_types(self.pok.value, current_mgmt)
            self.wt.value = None
            self.wt.update()
    return TaskFormUpdater(work_type, pok)

#────────────────────────────────────────────────
# ТАБЛИЦА И РЕДАКТИРОВАНИЕ (РЕЕСТР ЗАДАЧ)
#────────────────────────────────────────────────
async def render_task_registry():
    ui.label('Реестр задач').classes('text-xl font-semibold mb-4')
    # CSS: фиксированная раскладка колонок + «ручка» изменения ширины
    # (ширины задаём мы, а не содержимое ячеек — иначе шапка «съезжает»)
    ui.add_head_html('''<style>
        .registry-table .q-table { table-layout: fixed !important; }
        .registry-table .q-table th { overflow: hidden; }
        .registry-table .q-table td { white-space: normal; word-break: break-word; }
        .registry-table .col-grip { position: absolute; right: -3px; top: 0; bottom: 0; width: 8px;
                                    cursor: col-resize; user-select: none; z-index: 2; }
        .registry-table .col-grip:hover { background: rgba(99,102,241,.35); }
    </style>''')
    columns = [{'name': n, 'label': l, 'field': f, 'align': a, 'sortable': True} for n, l, f, a in [
        ('number', 'Номер', 'number', 'left'),
        ('name', 'Название', 'name', 'left'),
        ('description_short', 'Описание', 'description_short', 'left'),
        ('pokazatel', 'Показатель', 'pokazatel', 'center'),
        ('work_type', 'Тип работы', 'work_type', 'left'),
        ('date', 'Дата', 'date_sortable', 'center'),
        ('user', 'Пользователь', 'user', 'center')]]
    # Дата сортируется по ISO-полю date_sortable, а отображается как дд.мм.гггг
    for c in columns:
        if c['name'] == 'date':
            c[':format'] = "v => v ? v.split('-').reverse().join('.') : ''"
    # Без sortBy: порядок по умолчанию = date DESC из SQL (load_all_tasks)
    table = ui.table(columns=columns, rows=[], row_key='id',
                     pagination={'rowsPerPage': 10}
                     ).classes('w-full text-sm registry-table')
    #────────────────────────────────────────────
    # ВСТРОЕННЫЕ ФИЛЬТРЫ В ШАПКЕ + ИЗМЕНЕНИЕ ШИРИНЫ КОЛОНОК
    #────────────────────────────────────────────
    BASE_LABELS = {c['name']: c['label'] for c in columns}
    FILTERABLE = ['number', 'name', 'description_short', 'pokazatel', 'work_type', 'date', 'user']
    COL_WIDTHS = {'number': 130, 'name': 220, 'description_short': 380,
                  'pokazatel': 130, 'work_type': 260, 'date': 150, 'user': 140}
    filters = {n: {'op': 'contains', 'value': ''} for n in FILTERABLE}
    header_labels, op_btns = {}, {}
    OP_ICONS = {'eq': 'drag_handle', 'ne': 'remove', 'contains': 'search',
                'startswith': 'format_align_left', 'endswith': 'format_align_right',
                'notcontains': 'search_off', 'notstartswith': 'do_not_disturb_on',
                'notendswith': 'do_not_disturb_on'}
    # Клиентский ресайз колонки перетаскиванием правой границы th (без round-trip на сервер)
    RESIZE_JS = '''(e) => {
        const th = e.target.closest('th');
        if (!th) return;
        e.preventDefault(); e.stopPropagation();
        const startX = e.clientX, startW = th.offsetWidth;
        const move = (ev) => { th.style.width = Math.max(70, startW + ev.clientX - startX) + 'px'; };
        const up = () => { document.removeEventListener('mousemove', move);
                           document.removeEventListener('mouseup', up); };
        document.addEventListener('mousemove', move);
        document.addEventListener('mouseup', up);
    }'''
    def set_filter_op(col, op, label):
        """Выбор оператора фильтра для колонки (меню в шапке)."""
        filters[col]['op'] = op
        op_btns[col].props(f'icon={OP_ICONS.get(op, "tune")}')
        ui.notify(f'Фильтр «{BASE_LABELS[col]}»: {label}', type='info', timeout=1500)
        safe_refresh()
    def update_sort_labels():
        """Стрелки сортировки в заголовках; в состоянии сброса — «Дата ↓» (порядок по умолчанию)."""
        pag = table.pagination or {}
        active = pag.get('sortBy')
        for c in table.columns:
            suffix = ''
            if active == c['name']:
                suffix = ' ↓' if pag.get('descending') else ' ↑'
            elif not active and c['name'] == 'date':
                suffix = ' ↓'  # сортировка по умолчанию: дата по убыванию
            label = BASE_LABELS[c['name']] + suffix
            c['label'] = label
            if c['name'] in header_labels:
                header_labels[c['name']].set_text(label)
    def toggle_sort(col):
        """Цикл сортировки: 1-й клик — ↑, 2-й — ↓, 3-й — сброс к порядку по умолчанию."""
        pag = dict(table.pagination or {'rowsPerPage': 10})
        if pag.get('sortBy') != col:
            pag['sortBy'], pag['descending'] = col, False          # 1-й клик: возрастание
        elif not pag.get('descending', False):
            pag['descending'] = True                               # 2-й клик: убывание
        else:
            pag.pop('sortBy', None); pag.pop('descending', None)   # 3-й клик: сброс (date DESC из SQL)
        table.pagination = pag
        update_sort_labels()
        table.update()
    def on_filter_value(col, value):
        """Обновление значения фильтра колонки."""
        filters[col]['value'] = (value or '').strip()
        safe_refresh()
    def on_date_filter_value(value):
        """Фильтр даты: отбрасываем артефакты маски ('__.__.____'), чтобы пустое поле не фильтровало."""
        v = (value or '').replace('_', '').strip()
        if set(v) <= {'.', ' '}:   # остались только разделители — фильтр пуст
            v = ''
        filters['date']['value'] = v
        safe_refresh()
    # Слот шапки для каждой фильтруемой колонки:
    # строка 1 — заголовок+сортировка, строка 2 — оператор+поле фильтра, у правого края — ручка ресайза
    for col_name in FILTERABLE:
        with table.add_slot(f'header-cell-{col_name}'):
            with ui.element('q-th').style(f'width:{COL_WIDTHS[col_name]}px; position:relative; padding:4px 8px'):
                with ui.column().classes('gap-0 no-wrap w-full'):
                    # Строка 1: заголовок + сортировка (no-wrap — иконка не уезжает над текст)
                    with ui.row().classes('items-center gap-1 no-wrap cursor-pointer'
                                          ).on('click', lambda _, n=col_name: toggle_sort(n)):
                        ui.icon('swap_vert').props('size=xs').classes('shrink-0')
                        header_labels[col_name] = ui.label(BASE_LABELS[col_name]).classes('text-bold')
                    # Строка 2: оператор + поле фильтра (min-w-0 — input не распирает колонку)
                    with ui.row().classes('items-center gap-0 no-wrap w-full'):
                        op_btns[col_name] = ui.button(icon='tune').props('flat dense size=xs').classes('shrink-0')
                        with op_btns[col_name]:
                            with ui.menu():
                                for op_val, op_label in FILTER_OPS:
                                    ui.item(op_label, on_click=lambda _, v=op_val, l=op_label, n=col_name: set_filter_op(n, v, l))
                        if col_name == 'pokazatel':
                            ui.select(options=['Показатель 1', 'Показатель 2'], label='Фильтр'
                                      ).props('dense outlined clearable').classes('w-full min-w-0'
                                      ).on_value_change(lambda e, n=col_name: on_filter_value(n, e.value))
                        elif col_name == 'date':
                            # Фильтр даты: ручной ввод с маской дд.мм.гггг + кнопка календаря.
                            # БЕЗ fill-mask: иначе model-value содержит скелет '__.__.____',
                            # крестик сброса висит постоянно, а сброс «фильтрует» таблицу в ноль.
                            date_filter_in = ui.input(placeholder='дд.мм.гггг'
                                      ).props('dense outlined clearable mask="##.##.####"'
                                      ).classes('w-full min-w-0'
                                      ).on('update:model-value',
                                           lambda e: on_date_filter_value(e.args), throttle=0.4)
                            ui.button(icon='event'
                                      ).props('flat dense size=xs').classes('shrink-0'
                                      ).on('click', lambda i=date_filter_in: show_date_picker(
                                          i, i.value or None,
                                          on_selected=lambda v: on_date_filter_value(v)))
                        else:
                            ui.input(placeholder='Фильтр'
                                     ).props('dense outlined clearable').classes('w-full min-w-0'
                                     ).on('update:model-value',
                                          lambda e, n=col_name: on_filter_value(n, e.args), throttle=0.4)
                # «Ручка» изменения ширины колонки у правой границы th
                ui.element('div').classes('col-grip').on('mousedown', js_handler=RESIZE_JS)
    # Стартовое состояние: сортировка по умолчанию (Дата ↓)
    update_sort_labels()
    #────────────────────────────────────────────
    # ОБНОВЛЕНИЕ ТАБЛИЦЫ С УЧЁТОМ ФИЛЬТРОВ ШАПКИ
    #────────────────────────────────────────────
    async def refresh_table():
        try:
            tasks = await load_all_tasks(DB_FILE)
            rows = []
            for t in tasks:
                disp_date = format_date(t['date'])
                desc = t.get('description') or ''
                short_desc = (desc[:140] + '…') if len(desc) > 140 else desc
                # Применение встроенных фильтров шапки (по отображаемым значениям)
                vals = {'number': t.get('number') or '', 'name': t.get('name') or '',
                        'description_short': desc, 'pokazatel': t.get('pokazatel') or '',
                        'work_type': t.get('work_type') or '', 'date': disp_date,
                        'user': t.get('user') or ''}
                if not all(apply_filter_op(vals[n], filters[n]['op'], filters[n]['value']) for n in FILTERABLE):
                    continue
                rows.append({'id': t['id'], 'link': t.get('link'), 'number': t['number'], 'name': t['name'],
                             'description_short': short_desc, 'pokazatel': t['pokazatel'] or '-',
                             'work_type': t['work_type'], 'date': disp_date, 'date_sortable': t['date'],
                             'user': t['user'], '_raw_description': desc, 'task_type': t.get('task_type', ''),
                             'status': t.get('status', ''), 'creation_date': format_date(t.get('creation_date')),
                             'deadline': format_date(t.get('deadline')), 'component': t.get('component', '')})
            table.rows = rows
            table.update()
        except RuntimeError:
            pass
    global current_refresh_table
    current_refresh_table = refresh_table
    def safe_refresh():
        try: asyncio.create_task(refresh_table())
        except RuntimeError: pass
    ui.timer(3, safe_refresh)  # автообновление реестра (изменения другими пользователями)
    #────────────────────────────────────────────
    # КЛИК ПО СТРОКЕ / РЕДАКТИРОВАНИЕ
    #────────────────────────────────────────────
    async def on_row_click(e):
        if len(e.args) < 2 or not isinstance(e.args[1], dict):
            ui.notify("Ошибка данных строки", type='negative'); return
        row = e.args[1].get('row', e.args[1])
        if not is_admin() and row.get('user', '').lower() != get_current_user().lower():
            ui.notify('Только свои задачи', type='warning'); return
        await show_edit_dialog(row)
    table.on('rowClick', on_row_click, throttle=0.2)
    #────────────────────────────────────────────
    # ИМПОРТ XLSX
    #────────────────────────────────────────────
    async def handle_import(e):
        file = e.file
        if not file.name.lower().endswith(('.xlsx', '.xls')):
            ui.notify('Выберите Excel-файл', type='negative'); return
        try:
            df = pd.read_excel(io.BytesIO(await file.read()), header=0)
            expected = ['№ п/п','Код','Тип задачи','Статус','Создано','Тема','Тип работы','Описание','Обновлено','Срок исполнения','Компоненты','Пользователь']
            if list(df.columns) != expected:
                ui.notify('Неверная структура файла', type='negative', timeout=8000, close_button=True); return
            df = df.rename(columns={'№ п/п':'num_pp','Код':'number','Тип задачи':'task_type','Статус':'status','Создано':'creation_date','Тема':'name','Тип работы':'work_type','Описание':'description','Обновлено':'date','Срок исполнения':'deadline','Компоненты':'component','Пользователь':'user'})
            imported, skipped, log = 0, 0, []
            async with aiosqlite.connect(DB_FILE) as db:
                for idx, row in df.iterrows():
                    if pd.isna(row.get('number')) or not str(row['number']).strip():
                        log.append(f"Строка {idx+2}: пропущена"); skipped += 1; continue
                    num_str = str(row['number']).strip()
                    date_iso = excel_serial_to_date(row.get('date'))
                    if not date_iso:
                        log.append(f"Строка {idx+2}: плохая дата"); skipped += 1; continue
                    name_val = None if pd.isna(row.get('name')) or str(row['name']).strip().lower() == 'nan' else str(row['name']).strip()
                    wt_val = None if pd.isna(row.get('work_type')) or str(row['work_type']).strip().lower() == 'nan' else str(row['work_type']).strip()
                    desc_val = None if pd.isna(row.get('description')) else str(row['description']).strip()
                    data = {'link': f"{JIRA_BASE_URL}{num_str}", 'number': num_str, 'task_type': row.get('task_type'),
                            'pokazatel': None, 'status': row.get('status'), 'creation_date': excel_serial_to_date(row.get('creation_date')),
                            'name': name_val, 'work_type': wt_val, 'description': desc_val, 'date': date_iso,
                            'deadline': excel_serial_to_date(row.get('deadline')), 'component': row.get('component'),
                            'user': row.get('user') or get_current_user()}
                    is_dup, ep = await is_duplicate_import(DB_FILE, data)
                    if is_dup:
                        log.append(f"Строка {idx+2}: дубликат ({ep})"); skipped += 1; continue
                    await insert_task(DB_FILE, data); log.append(f"Строка {idx+2}: импортировано"); imported += 1
                await db.commit()
            try: await refresh_table()
            except RuntimeError: pass
            ui.download("\n".join(log).encode('utf-8'), f"import_log_{datetime.now():%Y-%m-%d_%H-%M-%S}.txt")
            ui.notify(f'Импортировано: {imported}, пропущено: {skipped}', type='positive' if imported else 'warning')
        except Exception as e:
            ui.notify(f'Ошибка импорта: {e}', type='negative', timeout=10000, close_button=True)
    async def download_template():
        df = pd.DataFrame(columns=['№ п/п','Код','Тип задачи','Статус','Создано','Тема','Тип работы','Описание','Обновлено','Срок исполнения','Компоненты','Пользователь'])
        out = io.BytesIO(); df.to_excel(out, index=False, engine='openpyxl'); out.seek(0)
        ui.download(out.getvalue(), "template.xlsx")
    #────────────────────────────────────────────
    # ОТЧЁТ ЗА ПЕРИОД
    #────────────────────────────────────────────
    def show_report_dialog():
        with ui.dialog(value=True).props('persistent') as dlg, ui.card().classes('w-96'):
            ui.label('Отчёт за период').classes('text-lg mb-4')
            d_from = ui.input('С даты', value=datetime.now().replace(day=1).strftime('%d.%m.%Y')).classes('w-full mb-3').props('readonly').on('click', lambda: show_date_picker(d_from))
            d_to = ui.input('По дату', value=datetime.now().strftime('%d.%m.%Y')).classes('w-full mb-4').props('readonly').on('click', lambda: show_date_picker(d_to))
            async def generate_report():
                try:
                    fi, ti = datetime.strptime(d_from.value, '%d.%m.%Y').strftime('%Y-%m-%d'), datetime.strptime(d_to.value, '%d.%m.%Y').strftime('%Y-%m-%d')
                except ValueError:
                    ui.notify('Неверный формат даты', type='negative'); return
                df = pd.DataFrame(await load_all_tasks(DB_FILE))
                df['date_dt'] = pd.to_datetime(df['date'], errors='coerce')
                df = df[(df['date_dt'] >= fi) & (df['date_dt'] <= ti)].copy()
                df.drop(columns=['date_dt'], inplace=True)
                if df.empty:
                    ui.notify('Нет данных', type='warning'); return
                df['date'] = df['date'].apply(format_date)
                out = io.BytesIO()
                with pd.ExcelWriter(out, engine='openpyxl') as writer:
                    for pok in ['Показатель 1', 'Показатель 2']:
                        sub = df[df['pokazatel'] == pok][['number','name','description','work_type','date','user']]
                        if sub.empty: continue
                        sub = sub.rename(columns={'number':'Номер задачи','name':'Название','description':'Описание','work_type':'Тип работы','date':'Дата','user':'Пользователь'}).reset_index(drop=True)
                        sub.index += 1; sub.index.name = 'Порядковый номер'
                        sub.loc['Итого'] = [len(sub), '', '', '', '', '']
                        sub.to_excel(writer, sheet_name=pok, index=True)
                        ws = writer.sheets[pok]
                        for r in range(2, len(sub) + 2):
                            val = ws.cell(row=r, column=2).value
                            if val and isinstance(val, str) and '-' in val:
                                ws.cell(row=r, column=2).hyperlink = f"{JIRA_BASE_URL}{val}"
                out.seek(0); ui.download(out.getvalue(), f"report_{datetime.now():%Y-%m-%d}.xlsx")
                ui.notify("Отчёт скачан", type='positive'); dlg.close()
            with ui.row().classes('justify-end gap-4 mt-6'):
                ui.button('Отмена', on_click=dlg.close); ui.button('Сформировать', on_click=generate_report, color='red-7')
    #────────────────────────────────────────────
    # ПАНЕЛЬ КНОПОК РЕЕСТРА
    #────────────────────────────────────────────
    with ui.row().classes('gap-4 mt-6'):
        ui.button('Обновить', on_click=lambda: safe_refresh(), color='grey-8')
        ui.button('Отчёт', on_click=show_report_dialog, color='red-7')
        ui.button('Шаблон', on_click=download_template, color='purple-7')
        ui.upload(label='Импорт XLSX', on_upload=handle_import, auto_upload=True, max_files=1).props('accept=.xlsx,.xls')

#────────────────────────────────────────────────
# НОВОЕ: ДАШБОРД (аналитическая панель)
#────────────────────────────────────────────────
POKAZATELS = ('Показатель 1', 'Показатель 2')
MODE_QUARTER = 'По отношению к кварталу'
MODE_YEAR = 'По отношению к году'
DASH_MODES = [MODE_QUARTER, MODE_YEAR]
# Палитры серий: базовая (тёмная тема) и светлая — меняются местами при переключении темы
DASH_COLORS = {
    'total':     '#818cf8',
    'completed': '#66bb6a',
    'progress':  '#ffa726',
    'overdue':   '#ef5350',
    'p1':        '#6366f1',
    'p2':        '#a855f7',
}
DASH_COLORS_LIGHT = {
    'total':     '#4f46e5',
    'completed': '#16a34a',
    'progress':  '#d97706',
    'overdue':   '#dc2626',
    'p1':        '#4f46e5',
    'p2':        '#9333ea',
}
# Читаемый текст внутри бара в зависимости от цвета заливки
_BAR_TEXT = {'#66bb6a': '#0b1220', '#ffa726': '#0b1220',
             '#16a34a': '#ffffff', '#d97706': '#ffffff',
             '#ef5350': '#ffffff', '#dc2626': '#ffffff'}

#────────────────────────────────────────────────
# ПЛАНЫ ПО ПОКАЗАТЕЛЯМ (dashboard_plans.json)
# Формат файла:
# {
#   "Развития": {
#     "Показатель 1": {"annual": 800, "quarters": {"2026-Q3": 250}},
#     "Показатель 2": {"annual": 400}
#   },
#   "Цифровизации": {
#     "Показатель 1": {"annual": 0},
#     "Показатель 2": {"annual": 0}
#   }
# }
# annual — годовая статичная сумма; план квартала = annual / 4.
# "quarters" — необязательные точечные корректировки (ключ "ГГГГ-QN").
#────────────────────────────────────────────────
def load_dash_plans() -> dict:
    """Читает планы; при отсутствии файла создаёт шаблон с нулями."""
    if not PLANS_FILE.is_file():
        tpl = {mgmt: {p: {'annual': 0} for p in POKAZATELS} for mgmt in AVAILABLE_TABLES}
        try:
            PLANS_FILE.write_text(json.dumps(tpl, ensure_ascii=False, indent=2), encoding='utf-8')
        except Exception:
            pass
        return tpl
    try:
        return json.loads(PLANS_FILE.read_text(encoding='utf-8'))
    except Exception:
        return {}

def _current_mgmt() -> str:
    """Текущее управление пользователя (переиспользует маппинг AVAILABLE_TABLES)."""
    table_to_mgmt = {v: k for k, v in AVAILABLE_TABLES.items()}
    return table_to_mgmt.get(get_user_table_name(), 'Развития')

def _annual_plan(plans: dict, mgmt: str, pok: str) -> float:
    """Годовая сумма плана показателя (допускает число или словарь в JSON)."""
    node = plans.get(mgmt, {}).get(pok, 0)
    if isinstance(node, dict):
        try:
            return float(node.get('annual', node.get('default', 0)) or 0)
        except (TypeError, ValueError):
            return 0.0
    try:
        return float(node or 0)
    except (TypeError, ValueError):
        return 0.0

def _quarter_plan(plans: dict, mgmt: str, pok: str, yq: tuple[int, int]) -> float:
    """План квартала: корректировка из 'quarters' (или ключ ГГГГ-QN верхнего уровня), иначе annual / 4."""
    key = f'{yq[0]}-Q{yq[1]}'
    node = plans.get(mgmt, {}).get(pok, {})
    if isinstance(node, dict):
        ov = (node.get('quarters') or {}).get(key)
        if ov is None:
            ov = node.get(key)  # терпимы к плоской записи корректировки
        if ov is not None:
            try:
                return float(ov)
            except (TypeError, ValueError):
                pass
    return _annual_plan(plans, mgmt, pok) / 4.0

#────────────────────────────────────────────────
# ДАТЫ, КВАРТАЛЫ, ГРАНИЦЫ ПЕРИОДА
#────────────────────────────────────────────────
def _q_bounds_yq(year: int, q: int):
    """Границы квартала (date, date) для заданных года и номера квартала."""
    m_start = (q - 1) * 3 + 1
    m_end = q * 3
    last = (datetime(year, m_end, 28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return datetime(year, m_start, 1).date(), last.date()

def _quarter_bounds(offset: int = 0) -> tuple[str, str]:
    """Границы квартала в ISO: offset=0 — текущий."""
    now = datetime.now()
    q = (now.month - 1) // 3 + 1 + offset
    year = now.year
    while q < 1: q += 4; year -= 1
    while q > 4: q -= 4; year += 1
    a, b = _q_bounds_yq(year, q)
    return a.isoformat(), b.isoformat()

def _quarters_in_range(d1, d2) -> list:
    """Список (год, квартал), пересекающих период [d1, d2]."""
    qs = []
    y, q = d1.year, (d1.month - 1) // 3 + 1
    last = (d2.year, (d2.month - 1) // 3 + 1)
    while (y, q) <= last:
        qs.append((y, q))
        q += 1
        if q == 5: q, y = 1, y + 1
    return qs

def _task_dt(value) -> datetime | None:
    """Дата задачи как datetime на 00:00:00 (для сравнения с границами периода)."""
    try:
        return datetime.fromisoformat(str(value)[:10])
    except Exception:
        return None

#────────────────────────────────────────────────
# ЦВЕТОВЫЕ ПАЛИТРЫ ТЕМ (dark / light)
#────────────────────────────────────────────────
def _palette(dark: bool) -> dict:
    """Полная палитра оформления дашборда под текущую тему."""
    if dark:
        pal = {'text': '#cbd5e1', 'axis': '#475569', 'split': '#334155',
               'tooltip_bg': 'rgba(17,24,39,.92)', 'tooltip_border': 'rgba(99,102,241,.4)',
               'tooltip_text': '#e5e7eb', 'plan_bar': 'rgba(148,163,184,.22)',
               'plan_border': 'rgba(148,163,184,.75)', 'ring_track': 'rgba(148,163,184,.18)',
               'plan_solid': '#475569', 'plan_text': '#e2e8f0',
               'p1_fact': '#6366f1', 'p1_plan': '#a5b4fc',
               'p2_fact': '#ec4899', 'p2_plan': '#f9a8d4'}
    else:
        pal = {'text': '#334155', 'axis': '#94a3b8', 'split': '#e2e8f0',
               'tooltip_bg': 'rgba(255,255,255,.96)', 'tooltip_border': 'rgba(99,102,241,.35)',
               'tooltip_text': '#1e293b', 'plan_bar': 'rgba(100,116,139,.16)',
               'plan_border': 'rgba(100,116,139,.6)', 'ring_track': 'rgba(100,116,139,.18)',
               'plan_solid': '#64748b', 'plan_text': '#ffffff',
               'p1_fact': '#4338ca', 'p1_plan': '#818cf8',
               'p2_fact': '#be185d', 'p2_plan': '#f472b6'}
    pal['c'] = dict(DASH_COLORS if dark else DASH_COLORS_LIGHT)
    return pal

async def _detect_dark_theme() -> bool:
    """Текущая тема Quasar у клиента (класс body--dark); если клиент ещё не готов — серверный дефолт (dark)."""
    try:
        return bool(await ui.run_javascript('return document.body.classList.contains("body--dark")'))
    except Exception:
        return True

#────────────────────────────────────────────────
# ВИЗУАЛЬНЫЕ ХЕЛПЕРЫ (кольца, градиенты, базы графиков, рендер)
#────────────────────────────────────────────────
def _ring_svg(pct: float, color: str, track: str, size: int = 92) -> str:
    """SVG-кольцо прогресса с glow-эффектом (процент выполнения плана)."""
    r = 38
    circ = 2 * 3.1415926535 * r
    p = max(0.0, min(pct, 100.0))
    dash = circ * p / 100.0
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 90 90">'
            f'<circle cx="45" cy="45" r="{r}" fill="none" stroke="{track}" stroke-width="9"/>'
            f'<circle cx="45" cy="45" r="{r}" fill="none" stroke="{color}" stroke-width="9" stroke-linecap="round" '
            f'stroke-dasharray="{dash:.1f} {circ:.1f}" transform="rotate(-90 45 45)" '
            f'style="filter:drop-shadow(0 0 5px {color});transition:stroke-dasharray .8s ease"/>'
            f'<text x="45" y="51" text-anchor="middle" fill="{color}" font-size="17" font-weight="700">'
            f'{int(round(pct))}%</text></svg>')

def _vgrad(c1: str, c2: str) -> dict:
    """Вертикальный градиент для баров/областей ECharts."""
    return {'type': 'linear', 'x': 0, 'y': 0, 'x2': 0, 'y2': 1,
            'colorStops': [{'offset': 0, 'color': c1}, {'offset': 1, 'color': c2}], 'global': False}

def _chart_base(pal: dict) -> dict:
    """Базовая тема графиков ECharts из палитры текущей темы."""
    return {
        'backgroundColor': 'transparent',
        'textStyle': {'color': pal['text']},
        'grid': {'left': '3%', 'right': '4%', 'bottom': '3%', 'top': '46px', 'containLabel': True},
        'tooltip': {'backgroundColor': pal['tooltip_bg'], 'borderColor': pal['tooltip_border'],
                    'textStyle': {'color': pal['tooltip_text']}},
    }

def _render_chart(box, cache: dict, key: str, options: dict, height_px: int):
    """Пересоздаёт график в контейнере box только при изменении опций (фикс пустых диаграмм;
    кэш защищает от мигания при автообновлении). Высота задаётся в пикселях."""
    dump = json.dumps(options, ensure_ascii=False, sort_keys=True)
    if cache.get(key) == dump:
        return
    cache[key] = dump
    box.clear()
    with box:
        ui.echart(options).classes('w-full').style(f'height:{height_px}px')

async def render_dashboard():
    """Вкладка «Дашборд»: план/факт по показателям за выбранный период.
    Период по умолчанию: с начала текущего квартала по текущую системную дату.
    Границы учёта: первая дата с 00:00:00, последняя по 23:59:59.
    Факт = количество занесённых задач (внесённые считаем выполненными).
    План: годовая сумма из dashboard_plans.json; квартал = annual / 4 (или корректировка).
    Режим сравнения: квартал (период в одном квартале) / год (период зацепил 2+ квартала),
    переключается вручную без сброса дат.
    Оформление следует за темой приложения (dark/light) и меняется мгновенно через хук темы.
    Каждая плашка обновляется независимо: сбой в одном блоке не ломает остальные."""
    global current_refresh_dashboard, current_on_theme_change

    # ── Состояние периода (ISO): с = начало квартала, по = сегодня; dark = текущая тема ──
    today = datetime.now().date()
    q_start_iso, q_end_iso = _quarter_bounds(0)
    state = {'from': q_start_iso,
             'to': min(today, datetime.fromisoformat(q_end_iso).date()).isoformat(),
             'dark': None}
    auto_mode = {'on': True}      # пока True — режим сравнения выбирается автоматикой
    mode_guard = {'skip': False}  # защита от программного set_value в select

    # ── Шапка и панель периода ──
    with ui.card().classes('w-full p-5 mb-6'):
        with ui.row().classes('w-full justify-between items-center wrap gap-4'):
            with ui.column().classes('gap-0'):
                ui.label('Дашборд').classes('text-2xl font-semibold')
                period_hint = ui.label('').classes('text-xs opacity-60')
            with ui.row().classes('items-end gap-3 wrap'):
                date_from_in = ui.input('С', value=datetime.strptime(state['from'], '%Y-%m-%d').strftime('%d.%m.%Y')
                                        ).classes('w-36').props('readonly outlined dense')
                date_to_in = ui.input('По', value=datetime.strptime(state['to'], '%Y-%m-%d').strftime('%d.%m.%Y')
                                      ).classes('w-36').props('readonly outlined dense')
                date_from_in.on('click', lambda: show_date_picker(date_from_in, date_from_in.value,
                                                                  on_selected=lambda v: safe_refresh_dashboard(auto=True)))
                date_to_in.on('click', lambda: show_date_picker(date_to_in, date_to_in.value,
                                                                on_selected=lambda v: safe_refresh_dashboard(auto=True)))
                mode_select = ui.select(options=DASH_MODES, value=MODE_QUARTER, label='Сравнение'
                                        ).props('dense outlined').classes('w-72 min-w-[280px]')
                def on_mode_change():
                    """Ручная смена режима: даты не сбрасываются, меняется только план расчёта."""
                    if mode_guard['skip']:
                        return
                    auto_mode['on'] = False
                    safe_refresh_dashboard(auto=False)
                mode_select.on_value_change(on_mode_change)
                def set_current_quarter():
                    """Вернуться в исходное положение: текущий квартал по сегодня."""
                    state['from'] = q_start_iso
                    state['to'] = min(today, datetime.fromisoformat(q_end_iso).date()).isoformat()
                    date_from_in.value = datetime.strptime(state['from'], '%Y-%m-%d').strftime('%d.%m.%Y')
                    date_to_in.value = datetime.strptime(state['to'], '%Y-%m-%d').strftime('%d.%m.%Y')
                    safe_refresh_dashboard(auto=True)
                ui.button('Текущий квартал', icon='today', color='secondary',
                          on_click=set_current_quarter).props('dense flat')

    # ── Контейнер верхних плашек (пересоздаются целиком при каждом обновлении) ──
    ind_row = ui.row().classes('w-full gap-4 mb-6 items-stretch')

    def render_cards(total: int, stats: dict, period_word: str, pal: dict):
        """Полностью перестраивает плашки «Всего» + показатели: никаких устаревших ссылок на элементы."""
        cols = pal['c']
        ind_row.clear()
        with ind_row:
            with ui.card().classes('flex-1 min-w-[220px] p-5').style(f'border-left: 4px solid {cols["total"]}'):
                with ui.row().classes('items-center gap-3 no-wrap'):
                    ui.icon('inbox').style(f'color: {cols["total"]}').props('size=md')
                    with ui.column().classes('gap-0'):
                        ui.label(str(total)).classes('text-3xl font-bold leading-none')
                        ui.label('Всего задач за период').classes('text-xs opacity-70')
                ui.label(' · '.join(f'{p}: внесено {stats[p]["entered"]}' for p in POKAZATELS)
                         ).classes('text-xs opacity-60 mt-3')
            for pok in POKAZATELS:
                st = stats[pok]
                pct = (st['entered'] / st['plan'] * 100) if st['plan'] > 0 else (100.0 if st['entered'] > 0 else 0.0)
                color = cols['completed'] if pct >= 100 else (
                        cols['progress'] if pct >= 50 else cols['overdue'])
                with ui.card().classes('flex-1 min-w-[260px] p-5'):
                    with ui.row().classes('justify-between items-center no-wrap w-full'):
                        ui.label(pok).classes('text-lg font-semibold')
                        ui.icon('flag').classes('opacity-40')
                    with ui.element('div').classes('flex justify-center my-2'):
                        ui.html(_ring_svg(pct, color, pal['ring_track']))
                    ui.label(f'План на {period_word}: {st["plan"]:g}').classes('text-sm opacity-80')
                    ui.label(f'Внесено: {st["entered"]}').classes('text-sm opacity-80')
                    if st['plan'] <= 0:
                        ui.label('План не задан в dashboard_plans.json').classes('text-sm font-semibold opacity-60')
                    elif st['rest'] > 0:
                        ui.label(f'Недовыполнено до закрытия {period_word}: {st["rest"]:g}'
                                 ).classes('text-sm font-semibold').style(f'color: {cols["progress"]}')
                    else:
                        ui.label(f'Перевыполнено: +{st["over"]:g}'
                                 ).classes('text-sm font-semibold').style(f'color: {cols["completed"]}')

    # ── Контейнеры графиков (пересоздаются через _render_chart) ──
    chart_cache = {}
    with ui.row().classes('w-full gap-6 items-stretch mb-6'):
        with ui.card().classes('flex-1 min-w-[380px] p-5'):
            ui.label('План / Факт по показателям').classes('text-lg font-semibold mb-2')
            box_plan = ui.element('div').classes('w-full')
        with ui.card().classes('flex-1 min-w-[320px] p-5'):
            users_title = ui.label('Нагрузка по пользователям').classes('text-lg font-semibold mb-2')
            box_users = ui.element('div').classes('w-full')
    with ui.card().classes('w-full p-5'):
        ui.label('Накопительная динамика выполнения и темп плана').classes('text-lg font-semibold mb-2')
        box_pace = ui.element('div').classes('w-full')

    # ── Обновление дашборда ──
    async def refresh_dashboard(auto: bool = False, theme: bool | None = None):
        try:
            # Читаем период из полей ввода (календарь меняет их сам, пересчёт мгновенный)
            try:
                state['from'] = datetime.strptime(date_from_in.value.strip(), '%d.%m.%Y').strftime('%Y-%m-%d')
                state['to']   = datetime.strptime(date_to_in.value.strip(),   '%d.%m.%Y').strftime('%Y-%m-%d')
            except ValueError:
                ui.notify('Неверный формат даты периода', type='negative'); return
            from_date = datetime.fromisoformat(state['from']).date()
            to_date = datetime.fromisoformat(state['to']).date()
            if to_date < from_date:
                ui.notify('Дата «по» раньше даты «с»', type='negative'); return
            # Границы учёта: первая дата с 00:00:00, последняя по 23:59:59
            start_dt = datetime.combine(from_date, datetime.min.time())
            end_dt = datetime.combine(to_date, datetime.min.time()) + timedelta(days=1, seconds=-1)

            # Тема: явное значение от хука > закэшированное > опрос клиента при первой загрузке
            if theme is not None:
                state['dark'] = bool(theme)
            elif state['dark'] is None:
                state['dark'] = await _detect_dark_theme()
            pal = _palette(state['dark'])
            cols = pal['c']

            tasks = await load_all_tasks(DB_FILE)
            filtered = [t for t in tasks
                        if (dt := _task_dt(t.get('date'))) is not None and start_dt <= dt <= end_dt]

            mgmt = _current_mgmt()
            plans = load_dash_plans()
            quarters = _quarters_in_range(from_date, to_date)
            years = sorted({y for y, _ in quarters})

            # ── Режим сравнения: авто по периоду либо ручной выбор пользователя ──
            default_mode = MODE_QUARTER if len(quarters) <= 1 else MODE_YEAR
            if auto:
                auto_mode['on'] = True
            if auto_mode['on']:
                mode = default_mode
                if mode_select.value != mode:
                    mode_guard['skip'] = True
                    mode_select.set_value(mode)
                    mode_guard['skip'] = False
            else:
                mode = mode_select.value or default_mode
            period_word = 'квартала' if mode == MODE_QUARTER else 'года'

            def plan_for(pok: str) -> float:
                """План на выбранный период в текущем режиме сравнения."""
                if mode == MODE_QUARTER:
                    return sum(_quarter_plan(plans, mgmt, pok, yq) for yq in quarters)
                return sum(_annual_plan(plans, mgmt, pok) for _ in years)

            # ── Статистика по показателям: внесённые = выполненные ──
            stats = {}
            for pok in POKAZATELS:
                entered = sum(1 for t in filtered if (t.get('pokazatel') or '').strip() == pok)
                plan = plan_for(pok)
                stats[pok] = {'entered': entered, 'plan': plan,
                              'rest': max(plan - entered, 0.0),
                              'over': max(entered - plan, 0.0)}

            period_hint.set_text(f'Период: {format_date(state["from"])} 00:00:00 — '
                                 f'{format_date(state["to"])} 23:59:59 · записей: {len(filtered)} · {mode.lower()}')

            # ── Верхние плашки (изолированно: сбой не затрагивает графики) ──
            try:
                render_cards(len(filtered), stats, period_word, pal)
            except Exception as ce:
                print(f'❌ Дашборд: ошибка плашек показателей: {ce!r}')

            # ── График 1: План / Факт. Легенды нет: подписи внутри столбцов,
            #    план залит сплошным, «Внесено» окрашен по статусу, дельта — markPoint над баром ──
            try:
                data_plan, data_fact, mark_data = [], [], []
                for pok in POKAZATELS:
                    st = stats[pok]
                    pct = (st['entered'] / st['plan'] * 100) if st['plan'] > 0 else (100.0 if st['entered'] > 0 else 0.0)
                    fc = cols['completed'] if pct >= 100 else (
                         cols['progress'] if pct >= 50 else cols['overdue'])
                    data_plan.append({
                        'value': st['plan'],
                        'label': {'show': st['plan'] > 0, 'position': 'inside', 'color': pal['plan_text'],
                                  'fontWeight': 'bold', 'lineHeight': 18,
                                  'formatter': f'План\n{st["plan"]:g}'}})
                    data_fact.append({
                        'value': st['entered'],
                        'itemStyle': {'color': fc, 'borderRadius': [6, 6, 0, 0],
                                      'shadowColor': fc, 'shadowBlur': 14},
                        'label': {'show': st['entered'] > 0, 'position': 'inside',
                                  'color': _BAR_TEXT.get(fc, '#ffffff'),
                                  'fontWeight': 'bold', 'lineHeight': 18,
                                  'formatter': f'Внесено\n{st["entered"]:g}'}})
                    if st['plan'] > 0:
                        mark_data.append({'coord': [pok, st['entered']],
                                          'value': f'{st["entered"] - st["plan"]:+g}',
                                          'label': {'show': True, 'position': 'top', 'color': fc,
                                                    'fontWeight': 'bold', 'fontSize': 12,
                                                    'formatter': '{c}'}})
                _render_chart(box_plan, chart_cache, 'plan', {
                    **_chart_base(pal),
                    'tooltip': {**_chart_base(pal)['tooltip'], 'trigger': 'axis', 'axisPointer': {'type': 'shadow'}},
                    'xAxis': {'type': 'category', 'data': list(POKAZATELS),
                              'axisLine': {'lineStyle': {'color': pal['axis']}}, 'axisLabel': {'color': pal['text']}},
                    'yAxis': {'type': 'value', 'splitLine': {'lineStyle': {'color': pal['split']}},
                              'axisLabel': {'color': pal['text']}},
                    'series': [
                        {'name': 'План', 'type': 'bar', 'data': data_plan, 'barWidth': '30%',
                         'itemStyle': {'color': pal['plan_solid'], 'borderRadius': [6, 6, 0, 0]}},
                        {'name': 'Внесено', 'type': 'bar', 'data': data_fact, 'barWidth': '30%',
                         'markPoint': {'symbol': 'circle', 'symbolSize': 1,
                                       'itemStyle': {'opacity': 0},
                                       'data': mark_data}},
                    ],
                }, 288)
            except Exception as ce:
                print(f'❌ Дашборд: ошибка графика "План/Факт": {ce!r}')

            # ── График 2: нагрузка по ВСЕМ пользователям, высота под число строк ──
            try:
                user_cnt = {}
                for t in filtered:
                    u = t.get('user') or '—'
                    user_cnt[u] = user_cnt.get(u, 0) + 1
                users_sorted = sorted(user_cnt.items(), key=lambda kv: kv[1], reverse=True)
                users_sorted.reverse()  # для horizontal bar: лидер сверху
                users_title.set_text(f'Нагрузка по пользователям ({len(users_sorted)})')
                h_px = max(288, len(users_sorted) * 34 + 90)
                _render_chart(box_users, chart_cache, 'users', {
                    **_chart_base(pal),
                    'tooltip': {**_chart_base(pal)['tooltip'], 'trigger': 'axis', 'axisPointer': {'type': 'shadow'}},
                    'xAxis': {'type': 'value', 'splitLine': {'lineStyle': {'color': pal['split']}},
                              'axisLabel': {'color': pal['text']}},
                    'yAxis': {'type': 'category', 'data': [u for u, _ in users_sorted],
                              'axisLine': {'lineStyle': {'color': pal['axis']}},
                              'axisLabel': {'color': pal['text'], 'fontSize': 11}},
                    'series': [
                        {'name': 'Задач', 'type': 'bar', 'data': [c for _, c in users_sorted],
                         'itemStyle': {'color': _vgrad(cols['total'], cols['p1']), 'borderRadius': [0, 6, 6, 0]},
                         'label': {'show': True, 'position': 'right', 'color': pal['text']}},
                    ],
                }, h_px)
            except Exception as ce:
                print(f'❌ Дашборд: ошибка графика "Нагрузка": {ce!r}')

            # ── График 3: накопительный факт против темпа плана.
            #    Легенда внизу под диаграммой; у плановых линий задан itemStyle,
            #    чтобы маркеры легенды совпадали с линиями; палитра факт/план разведена по тону ──
            try:
                pts = [from_date]
                step = (7 - from_date.weekday()) % 7
                d = from_date + timedelta(days=step if step else 7)
                while d < to_date:
                    pts.append(d); d += timedelta(days=7)
                if pts[-1] != to_date: pts.append(to_date)

                def ramp_at(pok: str, p) -> float:
                    """Линия плана: равномерный темп в текущем режиме (квартал или год)."""
                    if mode == MODE_QUARTER:
                        yq = (p.year, (p.month - 1) // 3 + 1)
                        acc = 0.0
                        for yq2 in quarters:
                            if yq2 < yq:
                                acc += _quarter_plan(plans, mgmt, pok, yq2)
                            elif yq2 == yq:
                                qs, qe = _q_bounds_yq(*yq2)
                                acc += _quarter_plan(plans, mgmt, pok, yq2) * (((p - qs).days + 1) / ((qe - qs).days + 1))
                                break
                        return acc
                    acc = 0.0
                    for yr in years:
                        if yr < p.year:
                            acc += _annual_plan(plans, mgmt, pok)
                        elif yr == p.year:
                            y0, y1 = datetime(yr, 1, 1).date(), datetime(yr, 12, 31).date()
                            acc += _annual_plan(plans, mgmt, pok) * (((p - y0).days + 1) / ((y1 - y0).days + 1))
                            break
                    return acc

                pace_series = []
                for pok, fact_col, plan_col in ((POKAZATELS[0], pal['p1_fact'], pal['p1_plan']),
                                                (POKAZATELS[1], pal['p2_fact'], pal['p2_plan'])):
                    pok_tasks = [t for t in filtered if (t.get('pokazatel') or '').strip() == pok]
                    cum_fact, cum_plan = [], []
                    for p in pts:
                        p_dt = datetime.combine(p, datetime.min.time())
                        cum_fact.append(sum(1 for t in pok_tasks if (_task_dt(t.get('date')) or p_dt) <= p_dt))
                        cum_plan.append(round(ramp_at(pok, p), 1))
                    pace_series.append({'name': f'{pok} — факт', 'type': 'line', 'smooth': True,
                                        'symbol': 'circle', 'symbolSize': 6,
                                        'lineStyle': {'width': 3, 'color': fact_col,
                                                      'shadowColor': fact_col, 'shadowBlur': 10},
                                        'itemStyle': {'color': fact_col},
                                        'areaStyle': {'color': _vgrad(fact_col + '55', fact_col + '00')},
                                        'data': cum_fact})
                    pace_series.append({'name': f'{pok} — план', 'type': 'line', 'smooth': False,
                                        'symbol': 'none',
                                        'lineStyle': {'width': 2, 'type': 'dashed', 'color': plan_col},
                                        'itemStyle': {'color': plan_col},
                                        'data': cum_plan})
                _render_chart(box_pace, chart_cache, 'pace', {
                    **_chart_base(pal),
                    'grid': {'left': '3%', 'right': '4%', 'top': '40px', 'bottom': '64px', 'containLabel': True},
                    'tooltip': {**_chart_base(pal)['tooltip'], 'trigger': 'axis'},
                    'legend': {'bottom': 0, 'itemWidth': 26, 'itemGap': 18,
                               'textStyle': {'color': pal['text']}},
                    'xAxis': {'type': 'category', 'boundaryGap': False,
                              'data': [p.strftime('%d.%m') for p in pts],
                              'axisLine': {'lineStyle': {'color': pal['axis']}}, 'axisLabel': {'color': pal['text']}},
                    'yAxis': {'type': 'value', 'splitLine': {'lineStyle': {'color': pal['split']}},
                              'axisLabel': {'color': pal['text']}},
                    'series': pace_series,
                }, 340)
            except Exception as ce:
                print(f'❌ Дашборд: ошибка графика "Динамика": {ce!r}')
        except RuntimeError:
            pass  # страница уже закрыта
        except Exception as e:
            import traceback
            traceback.print_exc()  # полный трейсбек в консоль сервера для диагностики
            try: ui.notify(f'Ошибка обновления дашборда: {e}', type='negative', timeout=8000)
            except Exception: pass

    def safe_refresh_dashboard(auto: bool = False, theme: bool | None = None):
        try: asyncio.create_task(refresh_dashboard(auto, theme))
        except RuntimeError: pass

    def on_theme_change(is_dark: bool):
        """Хук из main_page: мгновенная перекраска дашборда при переключении темы."""
        state['dark'] = bool(is_dark)
        safe_refresh_dashboard(auto=False, theme=bool(is_dark))

    # Хуки: переключение управления и смены темы
    current_refresh_dashboard = refresh_dashboard
    current_on_theme_change = on_theme_change

    # Первичная загрузка + периодическое автообновление (режим пользователя не сбрасывается)
    await refresh_dashboard(auto=True)
    ui.timer(30, lambda: safe_refresh_dashboard(auto=False))

#────────────────────────────────────────────────
# ГЛАВНАЯ СТРАНИЦА
#────────────────────────────────────────────────
@ui.page('/main')
async def main_page():
    global DB_FILE, current_task_form
    if not is_authenticated():
        ui.navigate.to('/'); return
    if 'table_name' not in app.storage.user:
        app.storage.user['table_name'] = DEFAULT_TABLE_NAME
    if DB_FILE is None or not DB_FILE.is_file():
        ui.navigate.to('/admin') if is_admin() else ui.notify('Конфигурация не настроена.', type='negative')
        return
    valid, message = await check_database_structure(DB_FILE)
    if not valid:
        ui.label('Ошибка подключения к базе данных').classes('text-3xl text-negative font-bold text-center mt-10')
        ui.markdown(f"{message}\n\nПроверьте файл и структуру.").classes('text-lg text-center mt-6')
        if is_admin():
            ui.button('Настройки', on_click=lambda: ui.navigate.to('/admin'), color='negative').props('push').classes('mt-8 mx-auto block')
        return
    table_to_mgmt = {v: k for k, v in AVAILABLE_TABLES.items()}
    current_table = get_user_table_name()
    current_mgmt = table_to_mgmt.get(current_table, 'Развития')
    title_label = ui.label(f'Отслеживание задач Управления {current_mgmt}').classes('text-3xl font-bold text-center mt-4 mb-2')
    with ui.row().classes('absolute top-4 right-4 gap-3 items-center'):
        dark_mode = ui.dark_mode(value=True)
        theme_btn = ui.button(icon='dark_mode', on_click=lambda: (setattr(dark_mode, 'value', not dark_mode.value), ui.run_javascript(f'localStorage.setItem("darkMode", {str(dark_mode.value).lower()})'), theme_btn.props(f'icon={"dark_mode" if dark_mode.value else "light_mode"}'), current_on_theme_change(dark_mode.value) if current_on_theme_change else None)).props('flat round color=grey-4')
        if is_admin():
            ui.button('Админ-панель', on_click=lambda: ui.navigate.to('/admin'), color='blue-7', icon='admin_panel_settings').props('flat')
        mgmt_select = ui.select(options=list(AVAILABLE_TABLES.keys()), value=current_mgmt, label='Управление').props('dense outlined').classes('w-48')
        async def on_mgmt_change():
            nonlocal title_label
            selected_mgmt, new_table = mgmt_select.value, AVAILABLE_TABLES[mgmt_select.value]
            try:
                async with aiosqlite.connect(DB_FILE) as db:
                    if not await (await db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (new_table,))).fetchone():
                        ui.notify(f'Таблица {new_table} не найдена', type='negative', timeout=4000)
                        mgmt_select.value = table_to_mgmt.get(current_table, 'Развития'); return
            except Exception as e:
                ui.notify(f'Ошибка: {e}', type='negative', timeout=4000); return
            set_user_table_name(new_table)
            title_label.set_text(f'Отслеживание задач Управления {selected_mgmt}')
            if current_task_form:
                current_task_form.update()
            ui.notify(f'Переключено на: {selected_mgmt}', type='positive', timeout=1500)
            if current_refresh_table:
                try: await current_refresh_table()
                except RuntimeError: pass
            # НОВОЕ: обновляем дашборд при переключении управления
            if current_refresh_dashboard:
                try: await current_refresh_dashboard()
                except RuntimeError: pass
        mgmt_select.on_value_change(on_mgmt_change)
        async def logout():
            app.storage.user.clear(); ui.notify('Выход выполнен', type='info'); ui.navigate.to('/')
        ui.button('Выход', on_click=logout, color='red-7', icon='logout').props('flat')
    with ui.tabs().classes('text-lg') as tabs:
        # НОВОЕ: третья вкладка «Дашборд»
        tab_new, tab_report, tab_dashboard = ui.tab('Новая задача'), ui.tab('Реестр задач'), ui.tab('Дашборд')
    with ui.tab_panels(tabs, value='Новая задача').classes('w-full'):
        with ui.tab_panel(tab_new):
            current_task_form = await render_new_task_form()
        with ui.tab_panel(tab_report):
            await render_task_registry()
        with ui.tab_panel(tab_dashboard):  # НОВОЕ: панель дашборда
            await render_dashboard()

#────────────────────────────────────────────────
# ДИАЛОГ РЕДАКТИРОВАНИЯ ЗАДАЧИ
#────────────────────────────────────────────────
async def show_edit_dialog(row: dict):
    with ui.dialog(value=True).props('persistent') as dlg, ui.card().classes('w-full max-w-4xl max-h-[85vh] overflow-y-auto'):
        ui.label(f'Редактирование задачи #{row.get("id", "?")}').classes('text-lg font-bold mb-4')
        num = ui.input('Номер', value=row.get('number', '')).classes('w-full mb-3')
        nam = ui.input('Название', value=row.get('name', '')).classes('w-full mb-3')
        desc = ui.textarea('Описание', value=row.get('_raw_description', '')).classes('w-full h-48 resize-y overflow-auto mb-6')
        initial_pok = row.get('pokazatel') if row.get('pokazatel') in ['Показатель 1', 'Показатель 2'] else 'Показатель 1'
        pok = ui.radio(['Показатель 1', 'Показатель 2'], value=initial_pok).props('inline dense').classes('mb-3')
        table_to_mgmt = {v: k for k, v in AVAILABLE_TABLES.items()}
        current_mgmt = table_to_mgmt.get(get_user_table_name(), 'Развития')
        base_opts = get_work_types(pok.value, current_mgmt)[:]
        init_wt = row.get('work_type')
        if init_wt and init_wt not in base_opts: base_opts.append(init_wt)
        wt = ui.select(options=base_opts, value=init_wt, label='Тип работы', with_input=True, clearable=True).classes('w-full mb-3')
        async def on_pok_change():
            new_opts = get_work_types(pok.value, current_mgmt)[:]
            if wt.value not in new_opts: wt.value = None
            wt.options = new_opts; wt.update()
        pok.on_value_change(on_pok_change)
        date_in = ui.input('Дата', value=row.get('date', '')).classes('w-44 mb-3').props('readonly').on('click', lambda: show_date_picker(date_in))
        with ui.expansion('Дополнительные поля').classes('w-full mb-3'):
            task_type = ui.input('Тип задачи', value=row.get('task_type', '')).classes('w-full mb-3')
            status = ui.input('Статус', value=row.get('status', '')).classes('w-full mb-3')
            creation_in = ui.input('Создано', value=row.get('creation_date', '')).classes('w-44 mb-3').props('readonly').on('click', lambda: show_date_picker(creation_in))
            deadline_in = ui.input('Срок', value=row.get('deadline', '')).classes('w-44 mb-3').props('readonly').on('click', lambda: show_date_picker(deadline_in))
            component = ui.input('Компоненты', value=row.get('component', '')).classes('w-full mb-3')
        async def save_changes():
            try:
                d_iso = datetime.strptime(date_in.value, '%d.%m.%Y').strftime('%Y-%m-%d') if date_in.value else None
                c_iso = datetime.strptime(creation_in.value, '%d.%m.%Y').strftime('%Y-%m-%d') if creation_in.value else None
                dl_iso = datetime.strptime(deadline_in.value, '%d.%m.%Y').strftime('%Y-%m-%d') if deadline_in.value else None
            except ValueError:
                ui.notify('Неверный формат даты', type='negative'); return
            short_num = (num.value or '').replace(JIRA_BASE_URL, '').strip()
            if '-' not in short_num or not all([short_num, (nam.value or '').strip(), (desc.value or '').strip(), pok.value]):
                ui.notify('Заполните поля', type='negative'); return
            data = {
                'id': row['id'],
                'link': f"{JIRA_BASE_URL}{short_num}",
                'number': short_num,
                'task_type': (task_type.value or '').strip() or None,
                'pokazatel': pok.value,
                'status': (status.value or '').strip() or None,
                'creation_date': c_iso,
                'name': (nam.value or '').strip(),
                'work_type': wt.value,
                'description': (desc.value or '').strip(),
                'date': d_iso,
                'deadline': dl_iso,
                'component': (component.value or '').strip() or None,
                'user': row.get('user', get_current_user())
            }
            is_dup, ep = await is_duplicate_strict(DB_FILE, data, exclude_id=data['id'])
            if is_dup:
                ui.notify(f'Дубликат в {ep}', type='warning'); return
            try:
                await update_task(DB_FILE, data); ui.notify('Сохранено', type='positive'); dlg.close()
            except Exception as e:
                ui.notify(f'Ошибка: {e}', type='negative')
        async def delete_this_task():
            with ui.dialog(value=True).props('persistent') as cdlg, ui.card().classes('w-96 p-6'):
                ui.label('Удалить задачу?').classes('text-xl font-bold mb-4')
                async def proceed():
                    try:
                        await delete_task(DB_FILE, row['id'])
                        log_deletion(row.get('number', ''), row.get('user', ''), row.get('date', ''), get_current_user() or 'Неизвестно')
                        ui.notify('Удалено', type='positive'); cdlg.close(); dlg.close()
                    except Exception as e:
                        ui.notify(f'Ошибка: {e}', type='negative'); cdlg.close()
                with ui.row().classes('justify-end gap-4'):
                    ui.button('Отмена', on_click=cdlg.close, color='grey-7').props('outline')
                    ui.button('Удалить', on_click=proceed, color='red-8').props('push')
        with ui.row().classes('justify-end gap-4 mt-6 sticky bottom-0 bg-[var(--nicegui-bg)] py-4 -mx-6 -mb-6 px-6 border-t'):
            if is_admin() or row.get('user', '').lower() == get_current_user().lower():
                ui.button('Удалить', on_click=delete_this_task, color='red-8').props('outline flat')
            ui.button('Отмена', on_click=dlg.close, color='grey-7').props('outline')
            ui.button('Сохранить', on_click=save_changes, color='green-7').props('push')

#────────────────────────────────────────────────
# ЗАПУСК
#────────────────────────────────────────────────
if __name__ == '__main__':
    DB_FILE = load_or_init_config()
    load_pokazatel_types()
    port = 50000
    server_ip = get_local_ip()
    print("=" * 80)
    print("          ЗАПУСК ВЕБ-СЕРВИСА ОТСЛЕЖИВАНИЯ ЗАДАЧ ДЛЯ ГЗ    ")
    print("=" * 80)
    print("Версия: ws_sheets от 10.09.2026 by TEp    ")
    print(f"Сервер запущен на порту: {port}    ")
    print(f"Доступен по адресу: http://localhost:{port} или http://{server_ip}:{port}   ")
    print("=" * 80)
    ui.run(title='Отслеживание задач', favicon='_pic/icon1.png', host='0.0.0.0', port=port,
           show=False, reload=False, dark=True, show_welcome_message=False,
           storage_secret='task_tracker_secret_key_v2')
