"""命令行直连入口：本机直接调用 ToolAgent，不经过 HTTP 服务。"""

import sys
from pathlib import Path

# debugpy / VS Code 直接运行本文件时，先把项目根目录加入 sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.agents.tool_agent import ToolAgent


def main():
    """交互式对话：内置命令优先处理，普通问题交给 Agent 流式回答。"""
    username = input("用户名（直接回车使用 default）: ").strip() or "default"
    bot = ToolAgent(username=username, verbose=True)
    print("基础 Agent 已启动（流式输出 + 会话记忆 + 用户长期记忆）。")
    print("exit 退出 | clear 清空会话 | profile 查看长期记忆 | clearprofile 清空长期记忆")

    while True:
        question = input("\nYou: ").strip()
        cmd = question.lower()

        # 1. 内置命令：退出、清会话、查/清长期记忆、看会话轮数
        if cmd in ("exit", "quit"):
            break
        if cmd in ("clear", "reset"):
            bot.clear_memory()
            print("已清空当前会话记忆（长期记忆保留）。")
            continue
        if cmd == "profile":
            if bot.profile:
                print(f"--- {username} 的长期记忆 ---")
                print(bot.profile.to_prompt_text())
            else:
                print("未启用用户档案。")
            continue
        if cmd == "clearprofile":
            bot.clear_profile()
            print("已清空长期记忆档案。")
            continue
        if cmd == "history":
            print(f"当前会话轮数: {bot.memory_size()}")
            continue
        if not question:
            continue

        # 2. 普通问题：流式打印回答片段
        print("Agent: ", end="", flush=True)
        try:
            bot.ask(question, on_content=lambda piece: print(piece, end="", flush=True))
        except Exception as e:
            print(f"[请求失败] {e}")


if __name__ == "__main__":
    main()
