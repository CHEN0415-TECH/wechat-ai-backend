"""Postgres 持久化层：保存登录 token 与 session_id 到用户名的映射。"""

import threading
from datetime import datetime

import psycopg

from src.config import db_url

LOCK = threading.Lock()


def init_db():
    """建表：tokens 与 sessions；已存在则跳过。"""
    with psycopg.connect(db_url()) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tokens (
                token TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# 1. token 表：登录令牌 -> 用户名
def save_token(token, username):
    with LOCK, psycopg.connect(db_url()) as conn:
        conn.execute(
            """
            INSERT INTO tokens(token, username, created_at)
            VALUES (%s, %s, %s)
            ON CONFLICT(token) DO UPDATE SET
                username = EXCLUDED.username,
                created_at = EXCLUDED.created_at
            """,
            (token, username, _now()),
        )


def get_token_username(token):
    with psycopg.connect(db_url()) as conn:
        row = conn.execute(
            "SELECT username FROM tokens WHERE token = %s", (token,)
        ).fetchone()
    return row[0] if row else None


# 2. session 表：会话 ID -> 用户名
def save_session(session_id, username):
    now = _now()
    with LOCK, psycopg.connect(db_url()) as conn:
        conn.execute(
            """
            INSERT INTO sessions(session_id, username, created_at, updated_at)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT(session_id) DO UPDATE SET
                username = EXCLUDED.username,
                updated_at = EXCLUDED.updated_at
            """,
            (session_id, username, now, now),
        )


def get_session_username(session_id):
    if not session_id:
        return None
    with psycopg.connect(db_url()) as conn:
        row = conn.execute(
            "SELECT username FROM sessions WHERE session_id = %s", (session_id,)
        ).fetchone()
    return row[0] if row else None


# 3. 导入模块时确保表结构就绪
init_db()
