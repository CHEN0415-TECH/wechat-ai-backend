"""HTTP 服务：/login、/chat_sync、/chat(SSE)、/history、/profile、/health。"""

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.agents.reply_service import generate_reply
from src.db import chat_store
from src.server.state import get_username, login

HOST = "0.0.0.0"
PORT = int(os.environ.get("PORT", 8000))


class Handler(BaseHTTPRequestHandler):
    """请求处理器：只实现本项目需要的少量接口。"""

    def log_message(self, fmt, *args):
        pass  # 静音默认访问日志

    # 1. 公共响应工具：CORS 头、JSON 响应、鉴权读取
    def _cors_headers(self):
        """统一写入跨域头，避免每个响应重复三行。"""
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, X-Session-Id")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _read_json(self):
        """读取请求体 JSON；空体或解析失败时返回空字典。"""
        length = int(self.headers.get("Content-Length", 0))
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError:
            return {}

    def _send_json(self, data, status=200):
        """以 JSON 回写响应，带 CORS 头。"""
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self._cors_headers()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _token(self):
        """从 Authorization: Bearer xxx 中取出 token。"""
        auth = self.headers.get("Authorization", "")
        return auth[7:].strip() if auth.startswith("Bearer ") else ""

    def _query(self):
        """解析 URL 查询参数。"""
        raw = self.path.split("?", 1)
        return parse_qs(raw[1]) if len(raw) > 1 else {}

    def _resolve_user_id(self, given=""):
        """token 优先；无 token 时退回显式 user_id，便于本地调试。"""
        return get_username(self._token()) or (given or "").strip() or None

    def do_OPTIONS(self):
        """浏览器跨域预检请求。"""
        self.send_response(204)
        self._cors_headers()
        self.end_headers()

    # 2. POST：登录与两种对话接口
    def do_POST(self):
        path = self.path.split("?")[0]

        if path == "/login":
            data = self._read_json()
            username = (data.get("username") or "default").strip()
            token = login(username)
            self._send_json({"token": token, "username": username})
            return

        # /api/chat/send：小程序聊天接口，body 为 {user_id, content}
        if path == "/api/chat/send":
            data = self._read_json()
            uid = self._resolve_user_id(data.get("user_id"))
            content = (data.get("content") or "").strip()
            if not uid or not content:
                self._send_json({"error": "缺少 user_id 或 content"}, status=400)
                return
            try:
                answer = generate_reply(uid, content)
                self._send_json({
                    "content": answer,
                    "answer": answer,
                    "messages": [{"role": "assistant", "content": answer}],
                })
            except Exception as e:
                self._send_json({"error": str(e)}, status=500)
            return

        user_id = get_username(self._token())
        if not user_id:
            self._send_json({"error": "未登录或 token 无效"}, status=401)
            return

        if path in ("/chat_sync", "/chat"):
            data = self._read_json()
            question = (data.get("question") or "").strip()
            if not question:
                self._send_json({"error": "question 不能为空"}, status=400)
                return

            # /chat_sync：一次性 JSON 响应，供小程序调用
            if path == "/chat_sync":
                try:
                    answer = generate_reply(user_id, question)
                    self._send_json({"session_id": data.get("session_id") or "", "answer": answer})
                except Exception as e:
                    self._send_json({"error": str(e)}, status=500)
                return

            # /chat：SSE 流式接口，保留给网页/调试使用
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()

            def emit(obj):
                line = "data: " + json.dumps(obj, ensure_ascii=False) + "\n\n"
                self.wfile.write(line.encode("utf-8"))
                self.wfile.flush()

            emit({"event": "session", "session_id": data.get("session_id") or ""})
            try:
                generate_reply(
                    user_id, question,
                    on_content=lambda piece: emit({"event": "delta", "content": piece}),
                )
                emit({"event": "done"})
            except Exception as e:
                emit({"event": "error", "message": str(e)})
            return

        self._send_json({"error": "not found"}, status=404)

    # 3. GET：健康检查、全量历史、长期摘要
    def do_GET(self):
        path = self.path.split("?")[0]

        if path == "/health":
            self._send_json({"ok": True, "service": "agent-backend"})
            return

        # /api/chat/history：前端渲染用，返回 {messages: [{role, content}]}
        if path == "/api/chat/history":
            uid = self._resolve_user_id((self._query().get("user_id") or [""])[0])
            if not uid:
                self._send_json({"error": "未登录或缺少 user_id"}, status=401)
                return
            rows = chat_store.get_history(uid)
            self._send_json({
                "messages": [{"role": m["role"], "content": m["content"]} for m in rows]
            })
            return

        user_id = get_username(self._token())
        if not user_id:
            self._send_json({"error": "未登录或 token 无效"}, status=401)
            return

        if path == "/history":
            """前端渲染用：从 messages 表拉取该用户全部历史。"""
            self._send_json({"user_id": user_id, "messages": chat_store.get_history(user_id)})
            return

        if path == "/profile":
            """读取 user_memories 表中的长期摘要。"""
            self._send_json({
                "user_id": user_id,
                "username": user_id,
                "profile": {"summary_content": chat_store.get_memory(user_id)},
            })
            return

        self._send_json({"error": "not found"}, status=404)

    # 4. DELETE：清空聊天记录
    def do_DELETE(self):
        """DELETE /api/chat/history?user_id=xxx"""
        path = self.path.split("?")[0]
        if path == "/api/chat/history":
            uid = self._resolve_user_id((self._query().get("user_id") or [""])[0])
            if not uid:
                self._send_json({"error": "未登录或缺少 user_id"}, status=401)
                return
            chat_store.delete_history(uid)
            self._send_json({"ok": True})
            return
        self._send_json({"error": "not found"}, status=404)


def main():
    """启动线程化 HTTP 服务，并打印接口清单。"""
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Agent 后端已启动: http://{HOST}:{PORT}")
    print("GET  /health")
    print("POST /login      {'username': 'Taro'} -> token")
    print("POST /chat_sync  Bearer token + {'question': '...'} -> JSON")
    print("POST /chat       Bearer token -> SSE 流式")
    print("GET  /history    Bearer token -> 全量聊天记录")
    print("GET  /api/chat/history?user_id=xxx -> {messages:[{role,content}]}")
    print("POST /api/chat/send  {user_id, content} -> {content, answer}")
    print("DELETE /api/chat/history?user_id=xxx -> 清空聊天记录")
    print("GET  /profile    Bearer token -> 长期记忆摘要")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止")
        server.shutdown()


if __name__ == "__main__":
    main()
