# agent

基础 DeepSeek Agent，支持流式输出与工具调用。

## 运行

```powershell
cd D:\my_d2l\agent
python -m src.main
```

## 结构

```
src/
├── agents/       Agent 实现（chat / tool_agent）
├── memory/       对话历史管理
├── models/        模型客户端（deepseek）
├── prompts/       系统提示词
├── tools/         工具定义与注册（index 为注册中心）
├── utils/         日志
└── main.py        入口
```

## 扩展工具

在 `src/tools/` 下新建文件，用 `@register(name, description, parameters)` 装饰函数，并在 `src/tools/__init__.py` 中导入即可。
