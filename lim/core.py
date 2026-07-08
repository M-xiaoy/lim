"""
LIM core — 能力注册中心

@service 装饰器 + _SERVICE_REGISTRY + 参数推断
"""

__version__ = "0.2.0"

import inspect
from typing import Any, Callable, Optional

# ════════════════════════════════════════════════════════════════
# 能力注册中心 (Registry)
# ════════════════════════════════════════════════════════════════

_SERVICE_REGISTRY: dict[str, dict] = {}


def service(
    name: Optional[str] = None,
    description: str = "",
    level: int = 1,
    parameters: Optional[dict] = None,
):
    """
    装饰器：将函数注册为 AI 可调用的 Service。

    Args:
        name:        服务名（默认使用函数名）
        description: 自然语言描述（供 AI 理解用途）
        level:       安全等级 (1=读/2=写/3=删)
        parameters:  参数 Schema（默认从函数签名+类型注解自动提取）
    """
    def decorator(fn: Callable) -> Callable:
        nonlocal name, parameters
        service_name = name or fn.__name__
        if parameters is None:
            parameters = _extract_params(fn)
        if service_name in _SERVICE_REGISTRY:
            raise ValueError(f"Service '{service_name}' 已注册")
        _SERVICE_REGISTRY[service_name] = {
            "name": service_name,
            "description": description or (fn.__doc__ or "").strip(),
            "level": level,
            "parameters": parameters,
            "handler": fn,
        }
        return fn
    return decorator


def _extract_params(fn: Callable) -> dict:
    """从函数签名自动提取参数 Schema"""
    sig = inspect.signature(fn)
    params: dict = {}
    for p_name, p_param in sig.parameters.items():
        if p_name in ("self", "cls", "context", "ctx"):
            continue
        entry: dict = {"type": _resolve_type(p_param)}
        if p_param.default is not inspect.Parameter.empty:
            entry["optional"] = True
            entry["default"] = p_param.default
        else:
            entry["optional"] = False
        params[p_name] = entry
    return params


_TYPE_MAP = {str: "string", int: "integer", float: "number", bool: "boolean", list: "array", dict: "object"}


def _resolve_type(param: inspect.Parameter) -> str:
    if param.annotation is not inspect.Parameter.empty:
        origin = getattr(param.annotation, "__origin__", param.annotation)
        if origin in _TYPE_MAP:
            return _TYPE_MAP[origin]
    if param.default is not inspect.Parameter.empty:
        return _TYPE_MAP.get(type(param.default), "string")
    return "string"


def list_services() -> dict:
    """返回所有已注册 Service 的元数据（不含 handler）"""
    return {name: {k: v for k, v in info.items() if k != "handler"} for name, info in _SERVICE_REGISTRY.items()}
