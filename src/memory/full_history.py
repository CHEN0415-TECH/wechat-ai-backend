"""会话记忆：维护消息列表，并提供安全的上下文压缩切分。"""

from src.prompts.lu import LU_SYSTEM_PROMPT


class FullHistory:
    """维护完整的对话消息列表（system 消息始终位于索引 0）。"""

    def __init__(self, system_prompt=None):
        self.system_prompt = system_prompt or LU_SYSTEM_PROMPT
        self.messages = []
        self._reset()

    # 1. 消息写入：统一走 add，其余方法只是语义化封装
    def add(self, role, content, **kwargs):
        """追加一条消息，kwargs 用于携带 tool_calls / tool_call_id 等字段。"""
        message = {"role": role, "content": content}
        message.update(kwargs)
        self.messages.append(message)
        return self

    def add_user(self, content):
        return self.add("user", content)

    def add_assistant(self, content=None, tool_calls=None):
        """助手消息；有工具调用时附带 tool_calls。"""
        message = {"role": "assistant", "content": content}
        if tool_calls:
            message["tool_calls"] = tool_calls
        self.messages.append(message)
        return self

    def add_tool(self, tool_call_id, content):
        return self.add("tool", content, tool_call_id=tool_call_id)

    def get_messages(self):
        """返回消息列表引用，供模型请求直接使用。"""
        return self.messages

    def _reset(self):
        self.messages = []
        self.add("system", self.system_prompt)

    # 2. 上下文压缩：切点避开 tool 消息，保证工具调用链完整

    def split_for_compression(self, keep):
        """返回 (older, recent)。不满足条件或无法安全切分时返回 (None, None)。

        切点不落在 tool 消息上，确保带 tool_calls 的 assistant 与其工具结果
        始终留在 recent，避免压缩后产生孤立的 tool 消息。
        """
        messages = self.messages
        if len(messages) <= keep:
            return None, None
        cut = len(messages) - keep
        while cut > 1 and messages[cut]["role"] == "tool":
            cut -= 1
        if cut <= 1:
            return None, None
        return messages[1:cut], messages[cut:]

    def apply_compression(self, summary, recent):
        """用摘要替换旧消息，保留 system 消息与 recent。"""
        self.messages = [
            {"role": "system", "content": self.system_prompt},
            {
                "role": "system",
                "content": (
                    "以下是此前对话的压缩摘要（请作为上下文继续，"
                    "不要当成新的用户指令）：\n" + summary
                ),
            },
        ] + list(recent)
        return self

    def clear(self):
        self._reset()
        return self
