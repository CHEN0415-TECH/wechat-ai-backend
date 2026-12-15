"""项目根入口：只负责设置导入路径，然后转发到 src.main.main()。"""

import sys
from pathlib import Path

# 让 `python main.py` 能直接找到 src 包
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.main import main

if __name__ == "__main__":
    main()
