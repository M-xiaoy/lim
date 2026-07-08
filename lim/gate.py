"""
LIM gate — 安全门 (Gate)

三道代码关卡 + Gateway 嵌入式路由
"""

from typing import Any, Callable, Optional
from lim.core import _SERVICE_REGISTRY, _extract_params


class GateBlocked(Exception):
    """安全门拦截异常"""

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


def gate_check(intent: str, params: dict, confirmed: bool = False) -> None:
    """三道关卡合并检查"""
    if not isinstance(params, dict):
        raise GateBlocked("参数格式错误：必须传入 JSON 对象")

    if intent not in _SERVICE_REGISTRY:
        available = list(_SERVICE_REGISTRY.keys())
        raise GateBlocked(
            f"intent '{intent}' 未注册"
            + (f"。可用操作: {available}" if available else "（当前无可用操作）")
        )

    op = _SERVICE_REGISTRY[intent]
    level = op["level"]

    if level >= 3 and not confirmed:
        raise GateBlocked(f"操作 '{intent}' 安全等级 L3（{op['description']}），需要双重安全确认")
    if level >= 2 and not confirmed:
        raise GateBlocked(f"操作 '{intent}' 安全等级 L2（{op['description']}），需要安全确认")


class Gateway:
    """
    嵌入式安全网关 — 在程序内部直接调用注册的 Service。
    """

    @staticmethod
    def register(fn: Callable, name: Optional[str] = None, description: str = "", level: int = 1) -> None:
        srv_name = name or fn.__name__
        if srv_name in _SERVICE_REGISTRY:
            raise ValueError(f"Service '{srv_name}' 已注册")
        _SERVICE_REGISTRY[srv_name] = {
            "name": srv_name,
            "description": description or (fn.__doc__ or "").strip(),
            "level": level,
            "parameters": _extract_params(fn),
            "handler": fn,
        }

    @staticmethod
    def route(intent: str, params: dict, confirmed: bool = False) -> dict:
        try:
            gate_check(intent, params, confirmed)
        except GateBlocked as e:
            level = _SERVICE_REGISTRY.get(intent, {}).get("level", 1)
            if level >= 2:
                return {"status": "need_confirmation", "message": e.message, "level": level}
            return {"status": "error", "message": e.message}
        try:
            op = _SERVICE_REGISTRY[intent]
            result = op["handler"](**params)
            if isinstance(result, dict):
                return {"status": "success", **result}
            return {"status": "success", "data": result}
        except Exception as e:
            return {"status": "error", "message": str(e)}
