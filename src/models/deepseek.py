"""DeepSeek 客户端：有 openai SDK 走 SDK，否则回退 requests + SSE，统一输出格式。"""

import importlib.util
import json

import requests

from src.config import API_KEY, BASE_URL, MODEL
from src.utils.logger import get_logger

logger = get_logger("deepseek")

# 1. 动态检测 SDK：未安装时用 requests，保证两种环境都能运行
HAS_SDK = importlib.util.find_spec("openai") is not None
OpenAI = getattr(importlib.import_module("openai"), "OpenAI") if HAS_SDK else None


# 2. 把 SDK 的 chunk 对象转换成与 SSE JSON 一致的 dict，后续逻辑只处理一种结构
def _sdk_chunk_to_dict(chunk):
    """把 SDK 的 chunk 对象转成与 SSE JSON 相同的 dict 结构。"""
    if not chunk.choices:
        return None
    choice = chunk.choices[0]
    delta = choice.delta
    tool_calls = []
    for part in getattr(delta, "tool_calls", None) or []:
        tool_calls.append({
            "index": part.index,
            "id": getattr(part, "id", None),
            "type": getattr(part, "type", None),
            "function": {
                "name": getattr(part.function, "name", None),
                "arguments": getattr(part.function, "arguments", None),
            },
        })
    return {
        "content": getattr(delta, "content", None),
        "tool_calls": tool_calls,
        "finish_reason": choice.finish_reason,
    }


class DeepSeek:
    """DeepSeek 客户端：有 openai SDK 时用 SDK，否则回退到 requests。"""

    # 3. 初始化：准备对应客户端；thinking 是 DeepSeek 扩展字段，走 extra_body
    def __init__(self, api_key=None, base_url=None, model=None,
                 timeout=60, max_tokens=None, thinking=True, temperature=0.7):
        self.api_key = api_key or API_KEY
        self.base_url = (base_url or BASE_URL).rstrip("/")
        self.model = model or MODEL
        self.timeout = timeout
        self.max_tokens = max_tokens
        self.thinking = thinking
        self.temperature = temperature
        if not self.api_key:
            raise ValueError("缺少 API Key：请设置 DEEPSEEK_API_KEY")

        if HAS_SDK:
            self.client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        else:
            self.session = requests.Session()
            self.session.headers.update({
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            })

    # 4. 组装请求体：工具定义、temperature、max_tokens 与 thinking 扩展参数
    def _build_request(self, messages, tools, stream):
        request = {
            "model": self.model,
            "messages": messages,
            "stream": stream,
            "temperature": self.temperature,
        }
        if tools:
            request["tools"] = tools
            request["tool_choice"] = "auto"
        if self.max_tokens:
            request["max_tokens"] = self.max_tokens
        # thinking 是 DeepSeek 扩展字段；千问用标准 enable_thinking 参数
        extra_body = {}
        if "deepseek" in self.base_url:
            extra_body["thinking"] = {
                "type": "enabled" if self.thinking else "disabled"
            }
        elif "qianwenaiapi" in self.base_url or "dashscope" in self.base_url:
            request["enable_thinking"] = bool(self.thinking)
        logger.debug("请求: %s", {k: v for k, v in request.items() if k != "messages"})
        logger.debug("消息: %s", messages)
        return request, extra_body

    # 5. 流式读取：SDK 路径与 requests/SSE 路径最终 yield 相同结构
    def _iter_chunks(self, request, extra_body):
        """产生统一 dict 格式的 chunk。"""
        if HAS_SDK:
            for chunk in self.client.chat.completions.create(**request, extra_body=extra_body):
                item = _sdk_chunk_to_dict(chunk)
                if item:
                    yield item
            return

        with self.session.post(
            f"{self.base_url}/chat/completions",
            json={**request, **extra_body}, stream=True, timeout=self.timeout,
        ) as resp:
            if not resp.ok:
                raise RuntimeError(
                    f"API 请求失败 {resp.status_code}: {resp.text[:300]}。"
                    "请检查模型 API Key、Base URL 和模型名称。"
                )
            for line in resp.iter_lines(decode_unicode=True):
                if not line or not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError:
                    continue
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                choice = choices[0]
                delta = choice.get("delta") or {}
                yield {
                    "content": delta.get("content"),
                    "tool_calls": delta.get("tool_calls") or [],
                    "finish_reason": choice.get("finish_reason"),
                }

    # 6. 对外主接口：聚合正文与分片工具调用，边生成边回调 on_content
    def chat_stream(self, messages, tools=None, on_content=None):
        """流式请求，返回 (完整文本, 工具调用列表, finish_reason)。"""
        request, extra_body = self._build_request(messages, tools, stream=True)
        full_content = ""
        tool_acc = {}
        finish_reason = None

        for chunk in self._iter_chunks(request, extra_body):
            if chunk.get("content"):
                full_content += chunk["content"]
                if on_content:
                    on_content(chunk["content"])

            for part in chunk.get("tool_calls") or []:
                idx = part.get("index", 0)
                tc = tool_acc.setdefault(idx, {
                    "id": "", "type": "function",
                    "function": {"name": "", "arguments": ""},
                })
                if part.get("id"):
                    tc["id"] = part["id"]
                if part.get("type"):
                    tc["type"] = part["type"]
                fn = part.get("function") or {}
                if fn.get("name"):
                    tc["function"]["name"] += fn["name"]
                if fn.get("arguments"):
                    tc["function"]["arguments"] += fn["arguments"]

            if chunk.get("finish_reason"):
                finish_reason = chunk["finish_reason"]

        return full_content, [tool_acc[i] for i in sorted(tool_acc)], finish_reason
