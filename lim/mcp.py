"""
LIM MCP Server — serve() 暴露层

将所有已注册的 Service 暴露为 MCP Tool。
"""

from typing import Any
from lim.core import _SERVICE_REGISTRY, list_services
from lim.gate import gate_check


def _build_mcp_description(op: dict) -> str:
    level = op["level"]
    tags = {1: "[L1\u00b7\u8bfb\u00b7\u76f4\u63a5\u653e\u884c]", 2: "[L2\u00b7\u5199\u00b7\u9700\u786e\u8ba4]", 3: "[L3\u00b7\u5220\u00b7\u9700\u53cc\u91cd\u786e\u8ba4]"}
    tag = tags.get(level, "[L1]")
    return f"{tag} {op['description']}"


def serve(host: str = "127.0.0.1", port: int = 8000, transport: str = "sse") -> None:
    """
    启动 MCP Server，将所有已注册的 Service 暴露为 MCP Tool。

    Args:
        host:      SSE 模式监听地址
        port:      SSE 模式监听端口
        transport: 传输协议 ("stdio" | "sse")
    """
    from mcp.server.fastmcp import FastMCP

    if not _SERVICE_REGISTRY:
        print("[LIM] \u26a0\ufe0f  \u672a\u6ce8\u518c\u4efb\u4f55 Service\uff0c\u542f\u52a8\u7a7a\u670d\u52a1")

    server = FastMCP(
        "LIM Gateway",
        instructions=(
            "\u901a\u8fc7 LIM \u5b89\u5168\u7f51\u5173\u8c03\u7528\u7684\u5de5\u5177\u3002"
            "\u90e8\u5206\u5de5\u5177\u9700\u8981\u5b89\u5168\u786e\u8ba4\uff0c\u8bf7\u5728\u53c2\u6570\u4e2d\u4f20\u5165 _confirmed=True \u786e\u8ba4\u6267\u884c\u3002"
        ),
        host=host,
        port=port,
    )

    for intent, op in _SERVICE_REGISTRY.items():
        fn = op["handler"]
        level = op["level"]
        desc = op["description"]

        def _make_wrapper(fn=fn, intent=intent, level=level, desc=desc):
            def wrapper(**params: Any) -> dict:
                confirmed = params.pop("_confirmed", False)
                try:
                    gate_check(intent, params, confirmed)
                except Exception as e:
                    if level >= 2:
                        return {
                            "status": "need_confirmation",
                            "message": str(e),
                            "level": level,
                            "_hint": "\u5982\u9700\u786e\u8ba4\u8bf7\u4f20\u5165 _confirmed=True",
                        }
                    return {"status": "error", "message": str(e)}
                try:
                    result = fn(**params)
                    if isinstance(result, dict):
                        return {"status": "success", **result}
                    return {"status": "success", "data": result}
                except Exception as e:
                    return {"status": "error", "message": str(e)}

            wrapper.__name__ = intent
            wrapper.__qualname__ = f"LIM.{intent}"
            return wrapper

        server.add_tool(_make_wrapper(), name=intent, description=_build_mcp_description(op))
        print(f"[LIM] \u2713 Service \u6ce8\u518c: {intent} ({'L' + str(level)}) \u2014 {desc}")

    print(f"[LIM] MCP Server \u542f\u52a8 | transport={transport} | {host}:{port}")
    server.run(transport=transport)
