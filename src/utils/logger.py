"""日志工具：同一份日志同时输出到控制台与项目根目录的 log.txt。"""

import logging
from pathlib import Path

from src.config import PROJECT_ROOT


def get_logger(name="agent"):
    """按名称取得 logger；已初始化过则直接复用，避免重复挂 handler。"""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%H:%M:%S")

    stream = logging.StreamHandler()
    stream.setFormatter(fmt)
    logger.addHandler(stream)

    file_handler = logging.FileHandler(PROJECT_ROOT / "log.txt", encoding="utf-8")
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)
    return logger
