"""核心 Agent：工具调用循环 + 上下文压缩 + 用户长期记忆。"""

import json

from src.agents.base import BaseAgent
from src.config import CONTEXT_KEEP
from src.memory.user_profile import EMPTY_MEMORY, UserProfile
from src.models.deepseek import DeepSeek
from src.prompts.memory import CONTEXT_SUMMARY_PROMPT, MEMORY_SUMMARY_PROMPT
from src.prompts.lu import LU_SYSTEM_PROMPT
from src.tools import call, get_specs
from src.utils.logger import get_logger

logger = get_logger("tool-agent")


class ToolAgent(BaseAgent):
    """带工具调用、会话记忆与用户长期记忆的 Agent。"""

    def __init__(self, model=None, system_prompt=None, username=None,
                 max_iterations=8, verbose=False, context_keep=None):
        # 1. 有用户名才启用长期档案，并把记忆渲染进 system 提示
        self.profile = UserProfile(username) if username else None
        prompt = system_prompt or LU_SYSTEM_PROMPT
        prompt = prompt.replace(
            "{past_memories}",
            self.profile.to_prompt_text() if self.profile else EMPTY_MEMORY,
        )
        super().__init__(model or DeepSeek(), prompt)

        # 2. 运行参数：工具循环上限、详细日志、压缩阈值
        self.max_iterations = max_iterations
        self.verbose = verbose
        self.context_keep = CONTEXT_KEEP if context_keep is None else context_keep

    def _model_text(self, prompt):
        """内部辅助调用：单次问答取回文本，不触发流式回调。"""
        text, _, _ = self.model.chat_stream([{"role": "user", "content": prompt}])
        return text.strip()

    def _log(self, message):
        """详细模式下同时打印到终端与日志文件。"""
        if self.verbose:
            print(message)
        logger.info(message)

    def ask(self, question, on_content=None):
        """主流程：记录问题 -> 按需压缩 -> 工具循环 -> 更新长期记忆。"""
        self.history.add_user(question)
        for _ in range(self.max_iterations):
            self._maybe_compress_context()

            # 1. 请求模型（携带全部工具定义），流式输出正文
            content, tool_calls, _ = self.model.chat_stream(
                self.history.get_messages(), tools=get_specs(), on_content=on_content
            )
            if not tool_calls:
                self.history.add_assistant(content)
                self._update_profile(question, content)
                return content

            # 2. 有工具调用：逐个执行并把结果回填到历史，再进入下一轮
            self.history.add_assistant(content or None, tool_calls)
            for tc in tool_calls:
                name = tc["function"]["name"]
                arguments = json.loads(tc["function"].get("arguments") or "{}")
                result = call(name, arguments)
                self._log(f"[调用工具] {name}({arguments}) -> {result}")
                self.history.add_tool(tc["id"], result)

        # 3. 超过循环上限：给出兜底回复，避免无限调用
        reply = "已达到最大工具调用轮次，未得到最终回答。"
        self.history.add_assistant(reply)
        self._update_profile(question, reply)
        return reply

    def _maybe_compress_context(self):
        """历史过长时把旧消息压成摘要，保留最近若干条及完整工具调用。"""
        if not self.context_keep or self.context_keep <= 0:
            return
        older, recent = self.history.split_for_compression(self.context_keep)
        if older is None:
            return
        prompt = CONTEXT_SUMMARY_PROMPT.format(
            conversation=json.dumps(older, ensure_ascii=False, indent=2)
        )
        try:
            summary = self._model_text(prompt)
            if not summary:
                return
            self.history.apply_compression(summary, recent)
            self._log(
                f"[上下文压缩] {len(older)} 条旧消息压成摘要，"
                f"保留最近 {len(recent)} 条"
            )
        except Exception as e:
            logger.warning("上下文压缩失败（不影响对话）: %s", e)

    def _update_profile(self, question, answer):
        """每轮对话后调用模型提取核心事件与情绪，合并到用户档案。"""
        if not self.profile:
            return
        prompt = MEMORY_SUMMARY_PROMPT.format(
            existing=json.dumps(self.profile.data, ensure_ascii=False),
            question=question,
            answer=answer,
        )
        try:
            text = self._model_text(prompt)
            # 模型偶尔会包 ```json 代码块，这里统一剥掉
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            self.profile.update(json.loads(text.strip()))
            logger.info("已更新 %s 的记忆档案", self.profile.username)
        except Exception as e:
            logger.warning("记忆更新失败（不影响对话）: %s", e)

    def clear_profile(self):
        """清空当前用户的长期档案。"""
        if self.profile:
            self.profile.clear()
