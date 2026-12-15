"""用户长期档案：按用户名把核心事件、情绪、备注持久化到 Postgres JSONB。"""

import psycopg
from psycopg.types.json import Jsonb

from src.config import db_url

EMPTY_MEMORY = "暂无记录。这是你第一次见到这个人。"


class UserProfile:
    """按用户名持久化长期记忆：核心事件、情绪状态、备注。"""

    def __init__(self, username):
        self.username = username or "default"
        self.data = self._load()

    def _load(self):
        with psycopg.connect(db_url()) as conn:
            row = conn.execute(
                "SELECT data FROM user_profiles WHERE username = %s", (self.username,)
            ).fetchone()
        data = row[0] if row else {}
        return {
            "events": data.get("events", []),
            "emotions": data.get("emotions", []),
            "notes": data.get("notes", []),
        }

    def save(self):
        with psycopg.connect(db_url()) as conn:
            conn.execute(
                """
                INSERT INTO user_profiles(username, data)
                VALUES (%s, %s)
                ON CONFLICT(username) DO UPDATE SET data = EXCLUDED.data
                """,
                (self.username, Jsonb(self.data)),
            )

    def update(self, extracted):
        """合并新提取的记忆，去重并限制每条列表长度。"""
        for key in ("events", "emotions", "notes"):
            for item in extracted.get(key, []) or []:
                item = str(item).strip()
                if item and item not in self.data[key]:
                    self.data[key].append(item)
            self.data[key] = self.data[key][-30:]
        self.save()

    def to_prompt_text(self):
        """渲染成注入 system prompt 的自然语言。"""
        if not any(self.data.values()):
            return EMPTY_MEMORY
        lines = []
        if self.data["events"]:
            lines.append("核心事件：")
            lines.extend(f"- {e}" for e in self.data["events"])
        if self.data["emotions"]:
            lines.append("情绪状态：")
            lines.extend(f"- {e}" for e in self.data["emotions"])
        if self.data["notes"]:
            lines.append("其他：")
            lines.extend(f"- {n}" for n in self.data["notes"])
        return "\n".join(lines)

    def clear(self):
        self.data = {"events": [], "emotions": [], "notes": []}
        self.save()
