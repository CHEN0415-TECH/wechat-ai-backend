"""平台入口：启动 HTTP 服务；本地命令行交互请用 python -m src.main。"""

import sys
from pathlib import Path

# 让 `python main.py` 能直接找到 src 包
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.server.app import main

if __name__ == "__main__":
    main()
