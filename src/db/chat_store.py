"""Postgres 持久化：messages 全量留痕 + user_memories 长期摘要。"""

import threading
from datetime import datetime

import psycopg

from src.config import db_url

LOCK = threading.Lock()


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def init_db():
    """建两张表和索引；已存在则跳过。"""
    with psycopg.connect(db_url()) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                user_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_user_id ON messages(user_id, id)"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_memories (
                user_id TEXT PRIMARY KEY,
                summary_content TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_profiles (
                username TEXT PRIMARY KEY,
                data JSONB NOT NULL
            )
            """
        )


# 1. 全量消息：前端展示用，写入即留痕
def save_message(user_id, role, content):
    """保存一条原话，返回自增 id（用于构建上下文时排除刚写入的新消息）。"""
    with LOCK, psycopg.connect(db_url()) as conn:
        row = conn.execute(
            "INSERT INTO messages(user_id, role, content, created_at) "
            "VALUES (%s, %s, %s, %s) RETURNING id",
            (user_id, role, content, _now()),
        ).fetchone()
        return row[0]


def get_history(user_id):
    """前端渲染用：按时间正序返回该用户全部消息。"""
    with psycopg.connect(db_url()) as conn:
        rows = conn.execute(
            "SELECT id, role, content, created_at FROM messages "
            "WHERE user_id = %s ORDER BY id",
            (user_id,),
        ).fetchall()
    return [
        {"id": r[0], "role": r[1], "content": r[2], "created_at": r[3]}
        for r in rows
    ]


def delete_history(user_id):
    """清空该用户的全部聊天记录；长期摘要保留。"""
    with LOCK, psycopg.connect(db_url()) as conn:
        conn.execute("DELETE FROM messages WHERE user_id = %s", (user_id,))


def get_recent(user_id, limit=10):
    """模型上下文用：取最近 limit 条，保持时间正序。"""
    with psycopg.connect(db_url()) as conn:
        rows = conn.execute(
            "SELECT id, role, content FROM messages "
            "WHERE user_id = %s ORDER BY id DESC LIMIT %s",
            (user_id, limit),
        ).fetchall()
    return [{"id": r[0], "role": r[1], "content": r[2]} for r in reversed(rows)]


def count_messages(user_id):
    """统计消息总数，用于判断是否触发压缩。"""
    with psycopg.connect(db_url()) as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM messages WHERE user_id = %s", (user_id,)
        ).fetchone()[0]


# 2. 长期摘要：只存模型总结，不存原始对话
def get_memory(user_id):
    """读取该用户的长期记忆摘要；没有则返回空串。"""
    with psycopg.connect(db_url()) as conn:
        row = conn.execute(
            "SELECT summary_content FROM user_memories WHERE user_id = %s", (user_id,)
        ).fetchone()
    return row[0] if row else ""


def save_memory(user_id, summary):
    """新增或更新用户摘要。"""
    with LOCK, psycopg.connect(db_url()) as conn:
        conn.execute(
            """
            INSERT INTO user_memories(user_id, summary_content, updated_at)
            VALUES (%s, %s, %s)
            ON CONFLICT(user_id) DO UPDATE SET
                summary_content = EXCLUDED.summary_content,
                updated_at = EXCLUDED.updated_at
            """,
            (user_id, summary, _now()),
        )


def get_summary_batch(user_id, count):
    """取紧邻短期窗口之前的一批老消息，避免重复总结。

    count 为当前消息总数；短期窗口固定保留最近 10 条，
    因此总结范围落在 [count-30, count-10)，与窗口不重叠。
    """
    start = max(0, count - 30)
    end = max(start, count - 10)
    if end <= start:
        return []
    with psycopg.connect(db_url()) as conn:
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE user_id = %s "
            "ORDER BY id LIMIT %s OFFSET %s",
            (user_id, end - start, start),
        ).fetchall()
    return [{"role": r[0], "content": r[1]} for r in rows]


# 3. 导入模块即保证表结构就绪
init_db()
