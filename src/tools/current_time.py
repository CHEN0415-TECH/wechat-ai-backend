"""时间工具：返回本地日期时间字符串。"""

from datetime import datetime

from src.tools.index import register


@register(
    name="current_time",
    description="获取当前的日期和时间（本地时间）",
    parameters={"type": "object", "properties": {}},
)
def current_time():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
