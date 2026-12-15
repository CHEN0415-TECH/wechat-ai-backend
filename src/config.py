"""全局配置：从 .env 读取模型参数与上下文压缩阈值。"""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_env(path=None):
    """把 .env 的键值对载入环境变量，不覆盖已有值。"""
    path = path or PROJECT_ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


# 1. 启动时加载 .env，之后的常量都从环境变量读取
load_env()

# 2. 模型接口参数（默认 DeepSeek，兼容 OpenAI 接口）
API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
BASE_URL = os.environ.get(
    "DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"
).rstrip("/")
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")

# 2b. 多模态模型：图片/视频走千问，文字仍走 DeepSeek
VISION_API_KEY = os.environ.get("VISION_API_KEY", "")
VISION_BASE_URL = os.environ.get(
    "VISION_BASE_URL", "https://maas.qianwenaiapi.com/compatible-mode/v1"
).rstrip("/")
VISION_MODEL = os.environ.get("VISION_MODEL", "qwen3.8-max")

# 3. 上下文压缩：保留最近 N 条，更早的压成摘要；0 表示关闭
CONTEXT_KEEP = int(os.environ.get("CONTEXT_KEEP", "6"))


def db_url():
    """返回数据库连接串；未配置时给出明确错误。"""
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        raise RuntimeError("缺少 DATABASE_URL：请在 Render 环境变量中配置 Supabase 连接串")
    return url
