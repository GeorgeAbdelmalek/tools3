"""Database layer.

The app talks to the database through get_db().execute(sql, params) with `?`
placeholders. Two engines are supported:

* SQLite      - default, used for quick local development (no setup needed).
* PostgreSQL  - used inside the containers. Selected when DB_HOST (or
                DATABASE_URL) is set. Credentials come from environment
                variables; the password is read from a Podman secret file
                (DB_PASSWORD_FILE) so it is never hard-coded.
"""
import os
import sqlite3
import time
from pathlib import Path

from flask import g

DB_PATH = Path(__file__).resolve().parent / "app.db"

# --------------------------------------------------------------------------
# Schemas
# --------------------------------------------------------------------------
SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    phone         TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'user',
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS orders (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL,
    pickup_location   TEXT NOT NULL,
    dropoff_location  TEXT NOT NULL,
    package_details   TEXT NOT NULL,
    delivery_time     TEXT NOT NULL,
    status            TEXT NOT NULL DEFAULT 'pending',
    courier_name      TEXT,
    courier_phone     TEXT,
    courier_id        INTEGER,
    created_at        TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (courier_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_orders_user_id ON orders (user_id);

-- Every status change of an order is recorded here.
CREATE TABLE IF NOT EXISTS order_status_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id    INTEGER NOT NULL,
    status      TEXT NOT NULL,
    changed_by  INTEGER,
    changed_at  TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE CASCADE,
    FOREIGN KEY (changed_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_history_order_id ON order_status_history (order_id);
"""

# Same tables for PostgreSQL. Keep in sync with database/init.sql.
POSTGRES_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            SERIAL PRIMARY KEY,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    phone         TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'user',
    created_at    TEXT NOT NULL DEFAULT to_char(timezone('utc', now()), 'YYYY-MM-DD HH24:MI:SS')
);

CREATE TABLE IF NOT EXISTS orders (
    id                SERIAL PRIMARY KEY,
    user_id           INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    pickup_location   TEXT NOT NULL,
    dropoff_location  TEXT NOT NULL,
    package_details   TEXT NOT NULL,
    delivery_time     TEXT NOT NULL,
    status            TEXT NOT NULL DEFAULT 'pending',
    courier_name      TEXT,
    courier_phone     TEXT,
    courier_id        INTEGER REFERENCES users (id) ON DELETE SET NULL,
    created_at        TEXT NOT NULL DEFAULT to_char(timezone('utc', now()), 'YYYY-MM-DD HH24:MI:SS')
);

CREATE INDEX IF NOT EXISTS idx_orders_user_id ON orders (user_id);
CREATE INDEX IF NOT EXISTS idx_orders_courier_id ON orders (courier_id);

CREATE TABLE IF NOT EXISTS order_status_history (
    id          SERIAL PRIMARY KEY,
    order_id    INTEGER NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
    status      TEXT NOT NULL,
    changed_by  INTEGER REFERENCES users (id) ON DELETE SET NULL,
    changed_at  TEXT NOT NULL DEFAULT to_char(timezone('utc', now()), 'YYYY-MM-DD HH24:MI:SS')
);

CREATE INDEX IF NOT EXISTS idx_history_order_id ON order_status_history (order_id);
"""

# Columns added after the first version of the SQLite schema. init_db() adds
# them to an already-existing app.db so nobody has to delete their database.
SQLITE_MIGRATIONS = [
    ("users", "role", "TEXT NOT NULL DEFAULT 'user'"),
    ("orders", "courier_id", "INTEGER REFERENCES users (id) ON DELETE SET NULL"),
]
SQLITE_POST_MIGRATION = """
CREATE INDEX IF NOT EXISTS idx_orders_courier_id ON orders (courier_id);
"""


# --------------------------------------------------------------------------
# Engine selection / connection
# --------------------------------------------------------------------------
def is_postgres() -> bool:
    return bool(os.environ.get("DB_HOST") or os.environ.get("DATABASE_URL"))


def read_secret(name: str, default: str = "") -> str:
    """Value of env var NAME, or the content of the file named by NAME_FILE."""
    path = os.environ.get(f"{name}_FILE")
    if path:
        return Path(path).read_text().strip()
    return os.environ.get(name, default)


class _PgCursor:
    """Small wrapper so a PostgreSQL cursor looks like a SQLite one."""

    def __init__(self, cursor, lastrowid=None):
        self._cursor = cursor
        self.lastrowid = lastrowid

    @property
    def rowcount(self):
        return self._cursor.rowcount

    def fetchone(self):
        return self._cursor.fetchone() if self._cursor.description else None

    def fetchall(self):
        return self._cursor.fetchall() if self._cursor.description else []


class _PgConnection:
    """Gives a psycopg connection the SQLite-style API used by the routes."""

    def __init__(self, connection):
        self._conn = connection

    def execute(self, sql, params=()):
        sql = sql.replace("?", "%s")
        is_insert = sql.lstrip().upper().startswith("INSERT")
        if is_insert and "RETURNING" not in sql.upper():
            sql += " RETURNING id"
        cursor = self._conn.cursor()
        cursor.execute(sql, params)
        lastrowid = cursor.fetchone()["id"] if is_insert else None
        return _PgCursor(cursor, lastrowid)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()


def _connect_postgres(retries: int = 1, delay: float = 1.0) -> _PgConnection:
    import psycopg
    from psycopg.rows import dict_row

    url = os.environ.get("DATABASE_URL")
    kwargs = {"row_factory": dict_row}
    if url:
        target = {"conninfo": url}
    else:
        target = {
            "host": os.environ["DB_HOST"],
            "port": int(os.environ.get("DB_PORT", "5432")),
            "dbname": os.environ.get("DB_NAME", "swiftship"),
            "user": os.environ.get("DB_USER", "swiftship"),
            "password": read_secret("DB_PASSWORD"),
        }

    last_error = None
    for attempt in range(retries):
        try:
            return _PgConnection(psycopg.connect(connect_timeout=5, **target, **kwargs))
        except psycopg.OperationalError as exc:  # database still starting up
            last_error = exc
            if attempt < retries - 1:
                time.sleep(delay)
    raise last_error


def connect(retries: int = 1):
    """A new connection with the SQLite-style API (execute / commit / close)."""
    if is_postgres():
        return _connect_postgres(retries)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def get_db():
    if "db" not in g:
        g.db = connect()
    return g.db


def close_db(_exception=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


# --------------------------------------------------------------------------
# Schema creation
# --------------------------------------------------------------------------
def _columns(connection: sqlite3.Connection, table: str) -> set:
    return {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}


def init_db() -> None:
    """Create the tables if they do not exist (safe to run many times)."""
    if is_postgres():
        # The database container may still be starting: retry for ~60 seconds.
        connection = _connect_postgres(retries=30, delay=2.0)
        try:
            connection._conn.execute(POSTGRES_SCHEMA)
            connection.commit()
        finally:
            connection.close()
        return

    connection = sqlite3.connect(DB_PATH)
    try:
        connection.executescript(SQLITE_SCHEMA)
        for table, column, ddl in SQLITE_MIGRATIONS:
            if column not in _columns(connection, table):
                connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
        connection.executescript(SQLITE_POST_MIGRATION)
        connection.commit()
    finally:
        connection.close()
