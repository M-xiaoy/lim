# Changelog

## 0.2.0 (2026-07-08)

### CDP / Desktop 子模块化

- `cdp.py` 和 `desktop.py` 拆入 `lim/` 包内，作为子模块
- 根级 `lim_cdp.py` / `lim_desktop.py` 改为 CLI 入口（thin wrapper）
- `pip install lim[cdp]` 带全部浏览器能力

### 项目独立

- 代码从 `映记` 项目迁出，独立 GitHub 仓库
- `setup.py` 元信息修复（url → M-xiaoy/lim）

---

## 0.1.0 (2026-07-08)

### 初始版本

- **核心**: `@service` 装饰器 + `_SERVICE_REGISTRY` + 参数自动推断
- **安全门**: 三道代码关卡（协议校验 / Intent 白名单 / L1-L3 安全等级）
- **Gateway**: 嵌入式路由，支持 `_confirmed=True` 确认模式
- **MCP Server**: 标准协议暴露，支持 SSE 和 stdio 传输

### CDP 浏览器通道

- **理解层** (L1): `cdp_snapshot` — 结构化页面地图（页面类型/登录态/可交互元素/障碍）
- **策略层** (L2): `cdp_execute` — 一句话操作（搜索/导航/点击/阅读）
- **基础操作**: 导航、点击、输入、读文本、截图
- **会话管理**: 多会话并行，5 分钟超时自动清理
- **浏览器管理**: headless 静默运行，自动端口分配，优先复用已有浏览器
