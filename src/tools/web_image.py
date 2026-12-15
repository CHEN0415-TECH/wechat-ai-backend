"""图片搜索工具：从 Wikimedia Commons 查候选图，附带作者/许可证/来源。"""

import html
import json
import re

import requests

from src.tools.index import register

API = "https://commons.wikimedia.org/w/api.php"
HEADERS = {"User-Agent": "LuAgent/1.0 (local educational demo)"}


def _clean(value):
    """清洗 Commons 的富文本元数据：去标签、反转义、去首尾空白。"""
    if isinstance(value, dict):
        value = value.get("value", "")
    value = re.sub(r"<[^>]+>", "", str(value or ""))
    return html.unescape(value).strip()


@register(
    name="search_web_images",
    description=(
        "从 Wikimedia Commons 搜索网上图片，返回候选图片链接、作者、许可证和来源页。"
        "只用于生成候选，不下载、不发布，也不能替用户确认授权。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "图片搜索关键词，如 绘画、美术馆、猫"},
            "limit": {"type": "integer", "description": "候选图片数量，1 到 5，默认 3"},
        },
        "required": ["query"],
    },
)
def search_web_images(query: str, limit: int = 3):
    # 1. 限制返回数量在 1~5，防止参数异常
    try:
        limit = max(1, min(int(limit), 5))
    except (TypeError, ValueError):
        limit = 3

    # 2. 查询 Commons 文件命名空间，取图片链接与扩展元数据
    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": f"{query} filetype:bitmap",
        "gsrnamespace": 6,
        "gsrlimit": limit,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": 800,
        "format": "json",
    }

    resp = requests.get(API, params=params, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    data = resp.json()

    # 3. 按搜索排序整理结果，只返回候选信息，不下载、不发布
    pages = data.get("query", {}).get("pages", {})
    results = []
    for page in sorted(pages.values(), key=lambda p: p.get("index", 999)):
        info = (page.get("imageinfo") or [{}])[0]
        ext = info.get("extmetadata") or {}
        results.append({
            "title": page.get("title", ""),
            "image_url": info.get("thumburl") or info.get("url", ""),
            "source_url": info.get("descriptionurl", ""),
            "license": _clean(ext.get("LicenseShortName", "")),
            "author": _clean(ext.get("Artist", ""))[:120],
            "notice": "仅作为候选图片；发布前请用户本人确认并核对授权。",
        })

    if not results:
        return "没有找到合适的候选图片。"

    return json.dumps(results, ensure_ascii=False, indent=2)
