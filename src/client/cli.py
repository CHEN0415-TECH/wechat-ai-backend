"""HTTP 客户端示例：登录后通过 SSE 与后端流式对话。"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import requests

BASE = os.environ.get("AGENT_BASE_URL", "http://127.0.0.1:8000")


def login(username):
    """调用 /login 取得 token。"""
    resp = requests.post(f"{BASE}/login", json={"username": username}, timeout=10)
    resp.raise_for_status()
    return resp.json()["token"]


def chat(token, session_id, question):
    """POST /chat，逐块读取 SSE 事件。"""
    headers = {"Authorization": f"Bearer {token}"}
    payload = {"question": question, "session_id": session_id}
    with requests.post(
        f"{BASE}/chat", json=payload, headers=headers, stream=True, timeout=120
    ) as resp:
        resp.raise_for_status()
        new_session = session_id
        for line in resp.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data:"):
                continue
            event = json.loads(line[5:].strip())
            kind = event.get("event")
            if kind == "session":
                new_session = event["session_id"]
            elif kind == "delta":
                print(event["content"], end="", flush=True)
            elif kind == "error":
                print(f"\n[服务端错误] {event['message']}")
            elif kind == "done":
                print()
        return new_session


def main():
    """交互式客户端：登录 -> 循环对话 -> 处理内置命令。"""
    username = input("用户名（直接回车用 default）: ").strip() or "default"
    try:
        token = login(username)
    except Exception as e:
        print(f"登录失败: {e}")
        return

    print("已登录。输入 exit 退出，new 开启新会话，profile 查看长期记忆。")
    session_id = None
    while True:
        question = input("\nYou: ").strip()

        # 1. 内置命令：退出、新会话、查长期记忆
        if question.lower() in ("exit", "quit"):
            break
        if question.lower() == "new":
            session_id = None
            print("已开启新会话。")
            continue
        if question.lower() == "profile":
            try:
                resp = requests.get(
                    f"{BASE}/profile",
                    headers={"Authorization": f"Bearer {token}", "X-Session-Id": session_id or ""},
                    timeout=10,
                )
                print(json.dumps(resp.json(), ensure_ascii=False, indent=2))
            except Exception as e:
                print(f"查询失败: {e}")
            continue
        if not question:
            continue

        # 2. 普通问题：走 SSE 流式输出，并接住服务端返回的新 session_id
        print("Agent: ", end="", flush=True)
        try:
            session_id = chat(token, session_id, question)
        except Exception as e:
            print(f"[请求失败] {e}")


if __name__ == "__main__":
    main()
