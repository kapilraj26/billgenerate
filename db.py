"""Database helpers for the Aiven MySQL backend."""

import os
import threading
from contextlib import contextmanager

import mysql.connector
from mysql.connector.pooling import MySQLConnectionPool


SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS customers (
        id INT AUTO_INCREMENT PRIMARY KEY,
        customer_name VARCHAR(150) NOT NULL,
        phone VARCHAR(30) NULL,
        pending_balance DECIMAL(12, 2) NOT NULL DEFAULT 0
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS bills (
        id INT AUTO_INCREMENT PRIMARY KEY,
        bill_no VARCHAR(40) NOT NULL UNIQUE,
        customer_id INT NOT NULL,
        bill_date DATE NOT NULL,
        total_qty DECIMAL(12, 2) NOT NULL DEFAULT 0,
        grand_total DECIMAL(12, 2) NOT NULL DEFAULT 0,
        received DECIMAL(12, 2) NOT NULL DEFAULT 0,
        balance DECIMAL(12, 2) NOT NULL DEFAULT 0,
        CONSTRAINT fk_bill_customer FOREIGN KEY (customer_id)
            REFERENCES customers (id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS bill_items (
        id INT AUTO_INCREMENT PRIMARY KEY,
        bill_id INT NOT NULL,
        product VARCHAR(150) NOT NULL,
        quantity DECIMAL(12, 2) NOT NULL DEFAULT 0,
        rate DECIMAL(12, 2) NOT NULL DEFAULT 0,
        amount DECIMAL(12, 2) NOT NULL DEFAULT 0,
        CONSTRAINT fk_item_bill FOREIGN KEY (bill_id)
            REFERENCES bills (id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
    """
    CREATE TABLE IF NOT EXISTS app_settings (
        setting_key VARCHAR(100) PRIMARY KEY,
        setting_value VARCHAR(255) NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """,
]


class DatabaseNotConfigured(RuntimeError):
    """Raised when Aiven connection environment variables are missing."""


def db_settings():
    host = os.getenv("DB_HOST", "").strip()
    port = os.getenv("DB_PORT", "").strip()
    user = os.getenv("DB_USER", "avnadmin").strip()
    password = os.getenv("DB_PASSWORD", "")
    name = os.getenv("DB_NAME", "defaultdb").strip()

    missing = []
    if not host:
        missing.append("DB_HOST")
    if not port:
        missing.append("DB_PORT")
    if not password:
        missing.append("DB_PASSWORD")

    if missing:
        raise DatabaseNotConfigured(
            "Missing Aiven MySQL settings: " + ", ".join(missing)
        )

    return {
        "host": host,
        "port": int(port),
        "user": user,
        "password": password,
        "database": name,
    }


_pool = None
_pool_key = None
_pool_lock = threading.Lock()


def connection_kwargs():
    settings = db_settings()

    kwargs = {
        "host": settings["host"],
        "port": settings["port"],
        "user": settings["user"],
        "password": settings["password"],
        "database": settings["database"],
        "charset": "utf8mb4",
        "autocommit": True,
        "connection_timeout": 15,
    }

    ca_path = os.getenv("DB_SSL_CA", "").strip()
    if ca_path:
        kwargs["ssl_ca"] = ca_path
        kwargs["ssl_verify_cert"] = True

    if os.getenv("DB_SSL_DISABLED", "").strip().lower() in ("1", "true", "yes"):
        kwargs["ssl_disabled"] = True

    return kwargs


def get_pool():
    global _pool, _pool_key
    kwargs = connection_kwargs()
    key = (kwargs["host"], kwargs["port"], kwargs["user"], kwargs["database"])
    if _pool is None or _pool_key != key:
        with _pool_lock:
            if _pool is None or _pool_key != key:
                _pool = MySQLConnectionPool(
                    pool_name="billgenerate",
                    pool_size=5,
                    pool_reset_session=True,
                    **kwargs,
                )
                _pool_key = key
    return _pool


def get_connection():
    try:
        conn = get_pool().get_connection()
        conn.ping(reconnect=True)
        return conn
    except Exception:
        return mysql.connector.connect(**connection_kwargs())


_schema_ready = False


def ensure_schema(conn):
    """Create the required tables once for this process."""
    global _schema_ready
    if _schema_ready:
        return
    cursor = conn.cursor()
    try:
        for statement in SCHEMA_STATEMENTS:
            cursor.execute(statement)
        _schema_ready = True
    finally:
        cursor.close()


@contextmanager
def db_cursor(dictionary=True, create_schema=True):
    conn = get_connection()
    try:
        if create_schema:
            ensure_schema(conn)
        cursor = conn.cursor(dictionary=dictionary)
        try:
            yield conn, cursor
        finally:
            cursor.close()
    finally:
        conn.close()


@contextmanager
def db_transaction():
    conn = get_connection()
    try:
        conn.autocommit = False
        ensure_schema(conn)
        cursor = conn.cursor(dictionary=True)
        try:
            yield conn, cursor
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
    finally:
        conn.close()
