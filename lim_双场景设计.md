# LIM 双场景架构设计

## 现在（单场景）

```
lim.py = @service + gate_check + Gateway + MCP serve
         ↑ 服务端用的，给函数装保安
```

## 目标（双场景）

```
lim/                    # 核心包
├── __init__.py          # from lim import service, serve, Gateway
├── core.py              # @service、gate_check、Gateway、_SERVICE_REGISTRY
├── mcp_server.py        # serve() 暴露 MCP
├── session.py           # 会话管理器（两个场景都需要会话追踪？服务端可能不需要...）

lim_cdp/                # CDP 插件（用户端场景）
├── __init__.py
├── services.py          # 注册 CDP 操作到 LIM
│                        # @service cdp_navigate
│                        # @service cdp_paste  
│                        # @service cdp_publish
├── browser.py           # 浏览器控制（整合现有 doubao/cdp.py）
└── session.py           # 浏览器会话管理
```

## 场景对比

| 维度 | 服务端场景 | 用户端场景 |
|------|-----------|-----------|
| 谁装 LIM | API/服务开发者 | 普通用户 |
| 保安保护什么 | 内部函数/数据库 | 浏览器操作通道 |
| AI 调用什么 | 业务语义操作（查用户/发通知） | 网页操作（打开/填入/点击） |
| 会话管理 | 不需要（无状态） | 需要（浏览器保持打开） |
| 确认方式 | _confirmed=True 参数 | 弹窗/屏幕观察 |
| 安装 | pip install lim | pip install lim[cdp] |

## 关键设计问题

1. **Service 可以跨场景混用吗？** 一个 AI 能不能同时调业务 API 和 CDP？如果可以，安全门的策略需要统一——L1/L2/L3 在不同场景含义一致。
2. **会话管理器放哪一层？** 浏览器需要会话管理，但未来可能有其他有状态插件。可能应该在 Core 层提供一个抽象 SessionManager，CDP 插件实现它。
3. **安装形态**：发两个 pip 包还是一个包的两个 extra？
