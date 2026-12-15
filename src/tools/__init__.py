"""工具包入口：导入各工具模块即完成注册。"""

import os

from src.tools.index import call, get_specs, register
from src.tools import calculator, current_time, web_image

# 猫狗分类依赖 torch/torchvision，云端默认跳过以减小镜像与内存占用。
if os.environ.get("ENABLE_CATDOG", "false").lower() in ("1", "true", "yes"):
    from src.tools import catdog

__all__ = ["call", "get_specs", "register"]
