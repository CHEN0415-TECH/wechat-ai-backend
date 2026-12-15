"""Agent 基类：统一持有模型、system 提示与会话历史。"""

from src.memory.full_history import FullHistory
from src.prompts.lu import LU_SYSTEM_PROMPT


class BaseAgent:
    """Agent 公共基类：只管理模型与会话记忆，不含具体问答逻辑。"""

    def __init__(self, model, system_prompt=None):
        self.model = model
        self.system_prompt = system_prompt or LU_SYSTEM_PROMPT
        self.history = FullHistory(self.system_prompt)

    def clear_memory(self):
        """清空当前会话历史（长期记忆不受影响）。"""
        self.history.clear()

    def memory_size(self):
        """统计会话中的用户/助手消息条数。"""
        return sum(
            1 for m in self.history.get_messages()
            if m["role"] in ("user", "assistant")
        )
