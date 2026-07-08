# LIM — Lightweight Interface for AI Modules

<div align="center">

**给 Python 函数装上 AI 大门保安，自动暴露为 MCP Server。**

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![MCP](https://img.shields.io/badge/MCP-1.0%2B-orange)](https://modelcontextprotocol.io)

```python
from lim import service, serve

@service(name="get_price", description="查询股票价格", level=1)
def get_price(symbol: str):
    return api.fetch_price(symbol)

serve()  # 启动 MCP Server
```

</div>

---

## 为什么需要 LIM

AI 能调用工具的今天，每个 Python 函数都有可能被 LLM 调用。LIM 在函数和 AI 之间装了道**代码级安全门**——不是 prompt 约束，不是运行时检测，是编译时不可绕过的三道关卡。

- **安全**：协议校验 → Intent 白名单 → 安全等级（L1 读 / L2 写 / L3 删），LLM 无法 bypass
- **零改造**：一行 `@service` 装饰器，原函数零改动
- **标准协议**：自动暴露为 MCP Server，接 Claude Desktop / Cursor / Continue.dev
- **极轻**：核心 ~250 行，`pip install lim` 秒装

---

## 安装

```bash
# 方式一：PyPI（推荐）
pip install lim-gateway

# 带浏览器通道（CDP）：
pip install lim-gateway[cdp]

# 方式二：直接从 GitHub
pip install git+https://github.com/M-xiaoy/lim.git

# 带 CDP（GitHub）：
pip install "lim[cdp] @ git+https://github.com/M-xiaoy/lim.git"
```

---

## 快速开始

### 服务端场景：给函数装保安

```python
from lim import service

@service(name="search_doc", description="搜索文档", level=1)
def search_doc(query: str, top_k: int = 5):
    """参数 schema 自动从函数签名提取"""
    return database.search(query, top_k)

@service(name="send_notice", description="发送通知", level=2)
def send_notice(user_id: str, message: str):
    return database.send_notification(user_id, message)

@service(name="delete_user", description="删除用户", level=3)
def delete_user(user_id: str):
    return database.delete_user(user_id)
```

### 启动 MCP Server

```python
from lim import serve

serve()  # 默认 SSE 模式 :8000
# serve(transport="stdio")  # 接 Claude Desktop
```

### 或嵌入调用

```python
from lim import Gateway

gw = Gateway()
result = gw.route("search_doc", {"query": "climate"})
result = gw.route("delete_user", {"user_id": "123"}, confirmed=True)  # L3 需确认
```

---

## 浏览器通道（CDP 插件）

没有 API 的网页？通过 CDP 操作浏览器，同样走 LIM 安全门。

```python
from lim_cdp import cdp_navigate, cdp_snapshot, cdp_execute

# 结构化页面理解
snap = cdp_snapshot(session_id="my_session")
# → {title, page_type, is_logged_in, actions: [...], obstacles: [...]}

# 一句话操作
result = cdp_execute(goal="搜索AI工具", session_id="my_session")
# → {status: "searched", query: "AI工具", snapshot_after: {...}}
```

| Service | 等级 | 用途 |
|---------|------|------|
| `cdp_navigate` | L1 | 导航到 URL |
| `cdp_snapshot` | **L1** | **结构化页面地图（理解页面的入口）** |
| `cdp_execute` | **L2** | **一句话自然语言操作** |
| `cdp_read` | L1 | 读取页面纯文本 |
| `cdp_screenshot` | L1 | 截图 |
| `cdp_click` | L2 | 点击元素 |
| `cdp_input` | L2 | 输入文本 |

浏览器自动 headless 静默运行，端口自动分配。

---

## 安全等级

| 等级 | 行为 | MCP 调用方式 | 示例 |
|------|------|-------------|------|
| L1 | 直接放行 | 直接调用 | 查询、搜索 |
| L2 | 需确认 | `_confirmed=True` | 发送、创建 |
| L3 | 需双重确认 | `_confirmed=True` | 删除、清空 |

代码关卡在 LLM 调用之前执行，不受 prompt 注入影响。

---

## 架构

```
AI Agent
   │  MCP 协议
   ▼
┌─────────────────────────┐
│  LIM 安全门              │
│  ┌───────────────────┐  │
│  │ 关卡1: 协议校验    │  │
│  │ 关卡2: Intent白名单│  │
│  │ 关卡3: 安全等级    │  │
│  └───────────────────┘  │
│         ▼               │
│  已注册 Service 执行     │
└─────────────────────────┘
         │
    ┌────┴────┐
    ▼         ▼
 业务函数    CDP 浏览器通道
            (headless / 自动端口)
```

---

## 项目结构

```
lim/                        # 核心包
├── __init__.py              # 导出: service, serve, Gateway, ...
├── core.py                  # @service 装饰器, 注册中心
├── gate.py                  # GateBlocked, gate_check, Gateway
├── mcp.py                   # serve() → MCP Server
├── cdp.py                   # CDP 浏览器通道（CdpSession + 7个@service）
└── desktop.py               # 共享浏览器代理（start/stop/status）

lim_cdp.py                  # CLI 入口（from lim.cdp import *）
lim_desktop.py              # CLI 入口（from lim.desktop import *）
setup.py                    # pip install lim / lim[cdp]
```

---

## 与 MCP 的关系

LIM **不重新发明协议**。它利用 MCP（Model Context Protocol）作为暴露层——MCP 是公路，LIM 是公路上的保安亭。MCP 管通路，LIM 管安全。

---

## License

MIT
