"""لایه دسترسی به پایگاه داده SQLite برنامه مدیریت وظایف."""
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime

# مسیر مطلق: فایل پایگاه داده همیشه کنار برنامه ساخته می‌شود، نه در پوشه اجرا
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tasks.db")

STATUS_PENDING = "pending"
STATUS_DONE = "done"

PRIORITY_LOW = "low"
PRIORITY_MEDIUM = "medium"
PRIORITY_HIGH = "high"
PRIORITIES = (PRIORITY_LOW, PRIORITY_MEDIUM, PRIORITY_HIGH)
DEFAULT_PRIORITY = PRIORITY_MEDIUM

# بزرگ‌ترین عدد صحیحی که SQLite به‌عنوان INTEGER ذخیره می‌کند
MAX_SQLITE_INT = 2 ** 63 - 1


def get_connection():
    """یک اتصال جدید به پایگاه داده برمی‌گرداند."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db_session():
    """اتصال را باز می‌کند، در پایان commit (یا rollback) می‌کند و حتماً می‌بندد."""
    conn = get_connection()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def is_valid_id(task_id):
    """شناسه معتبر یعنی عدد صحیح مثبت و قابل ذخیره در SQLite."""
    return isinstance(task_id, int) and 0 < task_id <= MAX_SQLITE_INT


def check_priority(priority):
    """اگر اولویت یکی از سه مقدار مجاز نباشد ValueError می‌دهد."""
    if priority not in PRIORITIES:
        raise ValueError(f"Invalid priority: {priority!r}")


def migrate_schema(conn):
    """
    ساختار پایگاه داده‌ی نسخه‌های قبلی را به ساختار فعلی ارتقا می‌دهد.

    نسخه ۱.۰.۰ ستون priority نداشت. این تابع (در صورت نبودن) ستون را اضافه می‌کند
    و مقدار همه‌ی وظایف قبلی را به‌صورت پیش‌فرض medium می‌گذارد. چند بار اجرا
    شدنش بی‌خطر است (idempotent) و هیچ داده‌ای را پاک نمی‌کند.
    """
    columns = [row["name"] for row in conn.execute("PRAGMA table_info(tasks)")]
    if "priority" not in columns:
        conn.execute(
            f"ALTER TABLE tasks ADD COLUMN priority "
            f"TEXT NOT NULL DEFAULT '{DEFAULT_PRIORITY}'"
        )


def init_db():
    """ساخت جدول در صورت نبودن آن و ارتقای ساختار نسخه‌های قبلی."""
    with db_session() as conn:
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS tasks (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                title       TEXT NOT NULL,
                description TEXT,
                status      TEXT NOT NULL DEFAULT 'pending',
                created_at  TEXT NOT NULL,
                priority    TEXT NOT NULL DEFAULT '{DEFAULT_PRIORITY}'
            )
            """
        )
        migrate_schema(conn)


def add_task(title, description="", priority=DEFAULT_PRIORITY):
    """وظیفه جدید با وضعیت pending ثبت می‌کند و شناسه آن را برمی‌گرداند."""
    check_priority(priority)
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with db_session() as conn:
        cursor = conn.execute(
            "INSERT INTO tasks (title, description, status, created_at, priority) "
            "VALUES (?, ?, ?, ?, ?)",
            (title, description, STATUS_PENDING, created_at, priority),
        )
        return cursor.lastrowid


def get_all_tasks():
    """همه وظایف را از جدیدترین به قدیمی‌ترین برمی‌گرداند."""
    with db_session() as conn:
        return conn.execute(
            "SELECT id, title, description, status, created_at, priority "
            "FROM tasks ORDER BY id DESC"
        ).fetchall()


def get_task(task_id):
    """یک وظیفه را برمی‌گرداند؛ اگر وجود نداشت (یا شناسه نامعتبر بود) None."""
    if not is_valid_id(task_id):
        return None
    with db_session() as conn:
        return conn.execute(
            "SELECT id, title, description, status, created_at, priority "
            "FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()


def update_task(task_id, title, description, priority=None):
    """
    ویرایش عنوان، توضیحات و (در صورت ارسال) اولویت.
    اگر priority برابر None باشد، اولویت فعلی تغییر نمی‌کند.
    اگر وظیفه وجود نداشت False برمی‌گرداند.
    """
    if priority is not None:
        check_priority(priority)
    if not is_valid_id(task_id):
        return False
    with db_session() as conn:
        if priority is None:
            cursor = conn.execute(
                "UPDATE tasks SET title = ?, description = ? WHERE id = ?",
                (title, description, task_id),
            )
        else:
            cursor = conn.execute(
                "UPDATE tasks SET title = ?, description = ?, priority = ? "
                "WHERE id = ?",
                (title, description, priority, task_id),
            )
        return cursor.rowcount > 0


def toggle_status(task_id):
    """تغییر وضعیت بین pending و done. اگر وظیفه وجود نداشت False."""
    if not is_valid_id(task_id):
        return False
    with db_session() as conn:
        cursor = conn.execute(
            "UPDATE tasks SET status = CASE status "
            "WHEN ? THEN ? ELSE ? END WHERE id = ?",
            (STATUS_PENDING, STATUS_DONE, STATUS_PENDING, task_id),
        )
        return cursor.rowcount > 0


def delete_task(task_id):
    """حذف وظیفه. اگر وظیفه وجود نداشت False."""
    if not is_valid_id(task_id):
        return False
    with db_session() as conn:
        cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        return cursor.rowcount > 0