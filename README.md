# LIM — Lightweight Interface for AI Modules

**给 Python 函数装上 AI 大门保安，自动暴露为 MCP Server。**

```python
from lim import service, serve

@service(name="get_price", description="查询股票价格", level=1)
def get_price(symbol: str):
    return api.fetch_price(symbol)

serve()  # 启动 MCP Server，接任何 MCP 客户端
```

## 为什么需要 LIM

AI Agent 爆发时代，每个传统服务都需要一个"AI 大门保安"：

- **安全**：三道代码关卡（协议校验 → Intent 白名单 → 安全等级），代码级不可绕性，LLM 无法 bypass
- **零改造**：一行 `@service` 装饰器，原函数零改动
- **协议兼容**：自动暴露为标准 MCP Server，接 Claude Desktop / Cursor / Continue.dev / 任意 MCP 客户端
- **极轻**：单文件 ~300 行，`pip install lim` 秒装

## 安装

```bash
pip install lim
```

或从源码安装：
```bash
git clone https://github.com/alchaincyf/lim
cd lim
pip install -e .
```

## 快速开始

### 1. 给函数装保安

```python
from lim import service

@service(name="send_notice", description="发送系统通知", level=2)
def send_notice(user_id: str, message: str):
    """参数 schema 自动从函数签名+类型注解提取"""
    return database.send_notification(user_id, message)

@service(name="delete_user", description="删除用户", level=3)
def delete_user(user_id: str):
    return database.delete_user(user_id)
```

### 2. 启动 MCP Server

```python
from lim import serve

serve()  # 默认 SSE 模式 :8000
# serve(transport="stdio")  # 接 Claude Desktop
```

### 3. 或嵌入调用（不启动服务）

```python
from lim import Gateway

gw = Gateway()
result = gw.route("send_notice", {"user_id": "123", "message": "hello"})
result = gw.route("delete_user", {"user_id": "123"}, confirmed=True)  # L3 需确认
```

## 安全等级

| 等级 | 含义 | 行为 | 示例 |
|------|------|------|------|
| L1 | 读操作 | 直接放行 | 查询、搜索、获取列表 |
| L2 | 写操作 | 需要 `_confirmed=True` | 发送、创建、更新 |
| L3 | 删操作 | 需要 `_confirmed=True` | 删除、清空、销毁 |

L2/L3 操作在 MCP 调用时可以通过在参数中传入 `_confirmed=True` 来确认执行。

## 架构

```
外部 AI Agent
    │  MCP 协议
    ▼
┌─────────────────────────┐
│  LIM 安全门              │
│  ┌───────────────────┐  │
│  │ 关卡1: 协议校验    │  │  ← JSON 格式、必填字段
│  │ 关卡2: Intent白名单│  │  ← 未注册的操作直接拒绝
│  │ 关卡3: 安全等级    │  │  ← L1 放行 / L2 需确认 / L3 双重确认
│  └───────────────────┘  │
│         ▼               │
│  已注册 Service 执行     │
└─────────────────────────┘
         ▼
  你的业务逻辑
```

## 项目结构

```
lim/
├── lim.py          # 核心 (~300行, 单文件)
├── setup.py        # pip install
├── README.md       # 本文件
└── hupu_project/
    └── lim_service.py   # 示例: 虎扑舆情爬虫
```

## 与 MCP 的关系

LIM **不重新发明协议**。它利用了 MCP（Model Context Protocol）作为暴露层——MCP 是公路，LIM 是公路上的保安亭。MCP 管通路，LIM 管安全。

当前 MCP 生态：月下载 9700 万次、9652 个 Server、OpenAI/Google 全面采纳。
