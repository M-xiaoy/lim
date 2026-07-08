"""
LIM — Lightweight Interface for AI Modules

给 Python 函数装上 AI 大门保安，自动暴露为 MCP Server。
"""

from lim.core import service, list_services, _SERVICE_REGISTRY, __version__
from lim.gate import GateBlocked, gate_check, Gateway
from lim.mcp import serve

__all__ = [
    "service",
    "serve",
    "Gateway",
    "list_services",
    "GateBlocked",
    "__version__",
]
