"""会话状态：内存缓存运行中的 Agent，token/session 关系由 SQLite 持久化。"""

import uuid

from src.agents.tool_agent import ToolAgent
from src.server.store import (
    get_session_username,
    get_token_username,
    save_session,
    save_token,
)

# 内存里只放运行中的 Agent 实例；token/session 的持久化交给 SQLite
SESSIONS = {}


def _make_agent(username):
    """按用户创建 Agent，集中管理服务端统一的运行参数。"""
    return ToolAgent(username=username, verbose=False)


def login(username):
    token = uuid.uuid4().hex
    save_token(token, username)
    return token


def get_username(token):
    return get_token_username(token)


def new_session(username):
    session_id = uuid.uuid4().hex
    save_session(session_id, username)
    SESSIONS[session_id] = (username, _make_agent(username))
    return session_id


def get_session(session_id, username):
    """取回已有 session；不存在则新建。"""
    stored_user = get_session_username(session_id)
    if stored_user == username:
        if session_id not in SESSIONS:
            SESSIONS[session_id] = (username, _make_agent(username))
        return session_id, SESSIONS[session_id][1]

    new_id = new_session(username)
    return new_id, SESSIONS[new_id][1]


def get_agent(session_id):
    """即使服务重启过，也能按 session_id 恢复 Agent。"""
    item = SESSIONS.get(session_id)
    if item:
        return item[1]

    username = get_session_username(session_id)
    if username:
        agent = _make_agent(username)
        SESSIONS[session_id] = (username, agent)
        return agent
    return None
