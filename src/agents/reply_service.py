"""双轨制对话服务：DB 全量留痕 + 窗口化上下文 + 异步记忆压缩。"""

import threading

from src.db import chat_store
from src.models.deepseek import DeepSeek
from src.prompts.lu import LU_SYSTEM_PROMPT
from src.utils.logger import get_logger

logger = get_logger("reply-service")

RECENT_LIMIT = 10       # 喂给模型的最近原话条数
COMPRESS_EVERY = 20     # 消息数达到 20 的倍数时触发压缩
SUMMARY_MAX = 500       # 长期摘要长度上限，防止摘要本身膨胀

_model = None
_summary_model = None


def _get_model():
    """懒加载主模型，避免无 API Key 时导入即报错。"""
    global _model
    if _model is None:
        _model = DeepSeek()
    return _model


def _get_summary_model():
    """摘要模型：关闭 thinking、降低 temperature，输出更稳定。"""
    global _summary_model
    if _summary_model is None:
        _summary_model = DeepSeek(thinking=False, temperature=0.3)
    return _summary_model


def build_context(user_id, new_user_message, exclude_id=None):
    """组装模型上下文：system + 长期记忆 + 最近原话 + 新消息。"""
    # 1. System Prompt：清掉旧占位符，改为统一格式的长期记忆注入
    memory = chat_store.get_memory(user_id)
    system = LU_SYSTEM_PROMPT.replace("{past_memories}", "")
    system += "\n\n【你对用户的长期记忆】：" + (memory or "暂无。")

    # 2. 短期上下文：只取窗口内原话，排除刚入库的新消息避免重复
    recent = chat_store.get_recent(user_id, RECENT_LIMIT + (1 if exclude_id else 0))
    recent = [m for m in recent if m["id"] != exclude_id]

    # 3. 新消息永远放在最后
    return (
        [{"role": "system", "content": system}]
        + [{"role": m["role"], "content": m["content"]} for m in recent]
        + [{"role": "user", "content": new_user_message}]
    )


def _compress_async(user_id):
    """后台线程摘要老对话，不阻塞当前回复。"""
    def worker():
        try:
            batch = chat_store.get_summary_batch(user_id, chat_store.count_messages(user_id))
            if not batch:
                return
            convo = "\n".join(f"{m['role']}: {m['content']}" for m in batch)
            prompt = (
                "请用不超过 50 个字总结下面对话中关于用户的重要信息、情绪或事件。"
                "只输出总结正文，不要解释。\n\n" + convo
            )
            text, _, _ = _get_summary_model().chat_stream(
                [{"role": "user", "content": prompt}]
            )
            summary = text.strip()
            if not summary:
                return
            existing = chat_store.get_memory(user_id)
            merged = f"{existing}；{summary}" if existing else summary
            chat_store.save_memory(user_id, merged[-SUMMARY_MAX:])
            logger.info("已更新 %s 的长期记忆摘要", user_id)
        except Exception as e:
            logger.warning("记忆压缩失败（不影响对话）: %s", e)

    threading.Thread(target=worker, daemon=True).start()


def generate_reply(user_id, new_user_message, on_content=None):
    """核心函数：全量留痕 -> 构建窗口上下文 -> 回复 -> 异步压缩。"""
    # 1. 用户原话立刻入库，拿到 id 用于上下文去重
    msg_id = chat_store.save_message(user_id, "user", new_user_message)

    # 2. 严格按 system + 长期记忆 + 最近原话 + 新消息 组装
    messages = build_context(user_id, new_user_message, exclude_id=msg_id)

    # 3. 请求模型，可选流式回调
    answer, _, _ = _get_model().chat_stream(messages, on_content=on_content)

    # 4. AI 原话同样全量入库
    chat_store.save_message(user_id, "assistant", answer)

    # 5. 每满 20 条触发一次后台摘要
    if chat_store.count_messages(user_id) % COMPRESS_EVERY == 0:
        _compress_async(user_id)

    return answer
