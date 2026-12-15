"""工具注册表：装饰器注册、生成 OpenAI 工具定义、统一调用入口。"""

TOOLS = {}


def register(name, description, parameters):
    """注册工具：parameters 为 OpenAI 风格的 JSON Schema"""
    def decorator(fn):
        TOOLS[name] = {
            "fn": fn,
            "spec": {
                "type": "function",
                "function": {
                    "name": name,
                    "description": description,
                    "parameters": parameters,
                },
            },
        }
        return fn
    return decorator


def get_specs():
    """输出全部工具的 OpenAI function-calling 定义。"""
    return [item["spec"] for item in TOOLS.values()]


def call(name, arguments):
    """按名称执行工具；异常转成字符串回传给模型，不中断主流程。"""
    if name not in TOOLS:
        return f"错误：未知工具 {name}"
    try:
        return str(TOOLS[name]["fn"](**arguments))
    except Exception as e:
        return f"工具执行错误：{e}"
