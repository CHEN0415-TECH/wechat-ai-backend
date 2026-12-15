"""计算器工具：用 AST 白名单解析表达式，避免 eval 执行任意代码。"""

import ast
import operator

from src.tools.index import register

# 只允许这些运算，其他语法一律拒绝
_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _safe_eval(node):
    """递归求值：仅支持数字常量、白名单二元运算与一元运算。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_safe_eval(node.operand))
    raise ValueError("不支持的表达式")


@register(
    name="calculator",
    description="计算数学表达式，支持加减乘除、乘方和括号",
    parameters={
        "type": "object",
        "properties": {
            "expression": {"type": "string", "description": "表达式，如 (12+3)*2"}
        },
        "required": ["expression"],
    },
)
def calculator(expression: str):
    return _safe_eval(ast.parse(expression, mode="eval").body)
