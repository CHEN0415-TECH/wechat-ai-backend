"""src 包初始化：统一把项目根目录加入 sys.path，保证任意启动方式都能 import src.xxx。"""

import sys
from pathlib import Path

# 统一路径引导：只在缺失时插入，避免重复
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
