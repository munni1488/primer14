import os, sqlite3

DB = os.getenv("DB_PATH", "davomat.db")


def conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS employees(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            pos TEXT DEFAULT '',
            code TEXT UNIQUE,          -- botga ulanish kodi
            chat_id INTEGER            -- Telegram chat ID (bot ulangach yoziladi)
        );
        CREATE TABLE IF NOT EXISTS attendance(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            day TEXT NOT NULL,         -- YYYY-MM-DD
            in_time TEXT,              -- HH:MM
            out_time TEXT,
            UNIQUE(employee_id, day)
        );
        CREATE TABLE IF NOT EXISTS notifications(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT, to_whom TEXT, text TEXT, delivered INTEGER DEFAULT 0
        );
        """)
