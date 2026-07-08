"""
lim_cdp — LIM 的 CDP 浏览器通道插件

给 LIM 装上「操作任意网页」的能力。
Web 开发者不需要配合，你不用等 API——直接通过 CDP 控制浏览器。

用法:
    # 作为 CLI 启动
    python lim_cdp.py serve          # 启动 MCP Server (含 CDP)
    python lim_cdp.py open <url>     # 打开一个页面看看

    # 作为模块导入 (自动注册到 LIM)
    import lim_cdp  # 5 个 CDP service 自动注册到 LIM
    
    # 或手动控制
    from lim_cdp import CdpSession
    session = CdpSession.start()
    session.navigate("https://zhuanlan.zhihu.com/write")
    session.input_text("文章标题")
    session.close()

架构:
    单进程 + CDP 子进程模式
    LIM 主进程 = MCP Server + 安全门
    CDP 子进程 = 浏览器控制 (通过 session 通信)

CDP 基础操作 (7 个):
    cdp_navigate      — 导航到 URL (L1)
    cdp_input         — 输入文本 (L2)
    cdp_click         — 点击元素 (L2)
    cdp_read          — 读取页面文本 (L1)
    cdp_screenshot    — 截图 (L1)
    cdp_snapshot      — 结构化页面地图 (L1)  ← 理解页面的入口
    cdp_execute       — 目标导向执行 (L2)     ← 一句话操作
"""

__version__ = "0.2.0"

import asyncio
import io
import json
import os
import subprocess
import time
import threading
from typing import Optional

from lim import service, Gateway, GateBlocked

# ════════════════════════════════════════════════════════════════
# 后台事件循环 (单例，供 CDP 异步操作使用)
# ════════════════════════════════════════════════════════════════

_loop: asyncio.AbstractEventLoop = None
_loop_thread: threading.Thread = None


def _get_loop() -> asyncio.AbstractEventLoop:
    """获取/创建后台事件循环（守护线程）"""
    global _loop, _loop_thread
    if _loop is None or _loop.is_closed():
        _loop = asyncio.new_event_loop()
        _loop_thread = threading.Thread(
            target=_loop.run_forever,
            daemon=True,
            name="lim-cdp-event-loop",
        )
        _loop_thread.start()
    return _loop


def _run(coro) -> any:
    """在后台事件循环上执行协程并等待结果。线程安全。"""
    loop = _get_loop()
    fut = asyncio.run_coroutine_threadsafe(coro, loop)
    return fut.result(timeout=120)


# ════════════════════════════════════════════════════════════════
# 浏览器发现 & 进程管理
# ════════════════════════════════════════════════════════════════

_HEADLESS = True  # True=无窗口静默  False=正常窗口

# 浏览器启动优先级：Edge > Chrome > 豆包（备胎）
_BROWSER_CANDIDATES = [
    (os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"), "Edge"),
    (os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"), "Edge"),
    (os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"), "Chrome"),
    (os.path.expandvars(r"%LOCALAPPDATA%\doubao\Application\app\Doubao.exe"), "豆包"),
]


def _find_free_port() -> int:
    """找到一个空闲的高位端口"""
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _find_desktop_port() -> int:
    """检查 lim_desktop 是否在运行，是则返回其端口"""
    import json, requests
    port_file = os.path.join(os.environ.get("TEMP", "."), "lim_desktop_port.json")
    if not os.path.exists(port_file):
        return 0
    try:
        data = json.loads(open(port_file).read())
        port = data.get("port", 0)
        if port:
            r = requests.get(f"http://127.0.0.1:{port}/json/version", timeout=2)
            if r.status_code == 200:
                return port
    except:
        pass
    return 0


def _find_or_start_browser() -> tuple:
    """
    检测或启动可用浏览器（CDP 调试模式）。
    返回 (浏览器名称, 端口号)，失败返回 ("", 0)。
    """
    import requests

    # 先检查 lim_desktop 是否在运行（用户显式启动的浏览器优先）
    desktop_port = _find_desktop_port()
    if desktop_port:
        return ("lim_desktop", desktop_port)

    # 再检查常见端口是否有已运行的浏览器
    for check_port in [9222, 9223, 9224]:
        try:
            resp = requests.get(f"http://127.0.0.1:{check_port}/json", timeout=1)
            if resp.status_code == 200:
                pages = resp.json()
                if pages:
                    return ("existing", check_port)
        except Exception:
            pass

    port = _find_free_port()

    for path, name in _BROWSER_CANDIDATES:
        if os.path.exists(path):
            try:
                extra = ["--headless=new"] if _HEADLESS else ["--start-minimized"]
                subprocess.Popen(
                    [path, f"--remote-debugging-port={port}", "--new-window", "about:blank"] + extra,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                deadline = time.time() + 15
                while time.time() < deadline:
                    try:
                        resp = requests.get(f"http://127.0.0.1:{port}/json", timeout=2)
                        if resp.status_code == 200:
                            return (name, port)
                    except Exception:
                        pass
                    time.sleep(1)
            except Exception:
                continue
    return ("", 0)


# ════════════════════════════════════════════════════════════════
# 页面快照 JS — 在浏览器内提取结构化页面信息
# ════════════════════════════════════════════════════════════════

_SNAPSHOT_JS = r"""
(() => {
    const r = (sel) => document.querySelector(sel);
    const ra = (sel) => [...document.querySelectorAll(sel)];

    // 生成简单选择器：优先 id > data-testid > aria-label > tag+text
    function selector(el) {
        if (el.id) return '#' + CSS.escape(el.id);
        const tid = el.getAttribute('data-testid') || el.getAttribute('data-qa');
        if (tid) return '[' + (el.getAttribute('data-testid') ? 'data-testid' : 'data-qa') + '="' + CSS.escape(tid) + '"]';
        const label = el.getAttribute('aria-label') || el.getAttribute('title');
        if (label) return '[' + (el.getAttribute('aria-label') ? 'aria-label' : 'title') + '="' + CSS.escape(label) + '"]';
        const text = (el.textContent || '').trim().slice(0, 30);
        if (text && el.tagName.match(/^(A|BUTTON|INPUT|TEXTAREA|SELECT)$/)) {
            const tag = el.tagName.toLowerCase();
            return '(' + tag + ':contains("' + CSS.escape(text) + '"))';
        }
        let path = '';
        let cur = el;
        while (cur && cur !== document.body) {
            const tag = cur.tagName.toLowerCase();
            let idx = 1;
            let sib = cur.previousElementSibling;
            while (sib) { if (sib.tagName === cur.tagName) idx++; sib = sib.previousElementSibling; }
            const nth = cur.parentElement && ra(cur.parentElement.tagName.toLowerCase() + ' > ' + tag).length > 1 ? ':nth-of-type(' + idx + ')' : '';
            path = tag + nth + (path ? ' > ' + path : '');
            cur = cur.parentElement;
            if (path.length > 80) break;
        }
        return 'CSS:' + path;
    }

    // 页面类型判断
    const url = window.location.href;
    const pageText = document.body?.innerText || '';
    const hasPassword = !!r('input[type="password"]');
    const hasSearch = !!r('input[type="search"], [role="search"], [aria-label*="搜索" i]');
    const hasArticle = !!r('article, [role="main"]');
    const hasLoginBtn = !!ra('button, a').filter(el => /(登录|sign.?in|log.?in)/i.test(el.textContent || '')).length;
    const isLoginUrl = /signin|login|logon|auth/.test(url);

    let pageType = 'unknown';
    if (hasPassword || (isLoginUrl && hasLoginBtn)) pageType = 'login';
    else if (hasSearch) pageType = 'search';
    else if (hasArticle && (pageText.length > 200)) pageType = 'article';
    else pageType = 'page';

    // 是否已登录：有用户头像/昵称区域，且无显式登录表单
    const hasUserArea = !!r('[aria-label*="个人" i], [aria-label*="账户" i], [class*="user" i], [class*="avatar" i]');
    const hasExplicitLoginPrompt = !!r('.login-dialog, [class*="login"], [class*="signin"]');
    const loggedIn = hasUserArea && !hasPassword && hasLoginBtn === false;

    // 可操作元素
    const interactables = ra('button, input, a[href], select, textarea, [role="button"], [role="link"], [role="tab"], [role="option"], [role="checkbox"], [role="switch"]');
    const actions = [];
    const seen = new Set();
    for (const el of interactables) {
        if (el.offsetParent === null) continue;
        const rect = el.getBoundingClientRect();
        if (rect.width < 5 || rect.height < 5) continue;
        const text = (el.textContent || el.getAttribute('aria-label') || el.value || el.placeholder || '').trim().slice(0, 40);
        if (!text && !['input', 'textarea', 'select'].includes(el.tagName.toLowerCase())) continue;
        const key = el.tagName + ':' + text;
        if (seen.has(key)) continue;
        seen.add(key);
        const info = { tag: el.tagName.toLowerCase(), selector: selector(el), text, visible: true };
        if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') {
            info.input_type = el.type || 'text';
            info.placeholder = el.placeholder || '';
        }
        if (el.tagName === 'A' && el.href) info.href = el.href.slice(0, 200);
        actions.push(info);
    }

    // 障碍检测
    const obstacles = [];
    const bodyText = document.body?.innerText || '';
    if (hasExplicitLoginPrompt || (bodyText.includes('登录') && hasPassword)) obstacles.push('login_overlay');
    if (r('#captcha, [class*="captcha"]') || r('iframe[src*="captcha"]')) obstacles.push('captcha');
    if (/cookie|隐私/.test(bodyText) && ra('button').some(b => /接受|同意|accept/i.test(b.textContent || ''))) obstacles.push('cookie_consent');

    // 正文内容
    const main = r('article') || r('[role="main"]') || r('main') || document.body;
    let mainContent = (main?.innerText || '').slice(0, 2000);

    return {
        title: document.title,
        url: url,
        page_type: pageType,
        is_logged_in: loggedIn,
        main_content: mainContent.slice(0, 1000),
        actions: actions.slice(0, 50),
        obstacles: obstacles
    };
})()
"""

# ════════════════════════════════════════════════════════════════
# CdpSession — 一个浏览器页面会话
# ════════════════════════════════════════════════════════════════

class CdpSession:
    """
    一个 CDP 浏览器页面会话。

    封装了：连接调试端口 → 创建页面 → 操作页面 → 关闭。
    每个 session 对应一个浏览器标签页。

    用法:
        session = CdpSession.start()
        session.navigate("https://example.com")
        text = session.read()
        session.input_text("hello")
        session.close()
    """

    def __init__(self, port: int = 0):
        self._port = port
        self._ws = None
        self._msg_id = 0
        self._target_id = None

    @staticmethod
    def start() -> "CdpSession":
        """启动浏览器（如需）+ 创建页面 + 返回可用会话"""
        browser_name, port = _find_or_start_browser()
        if not browser_name:
            raise RuntimeError(
                "没有可用的浏览器。请安装 Edge 或 Chrome。"
                "系统未检测到: Edge, Chrome, 豆包"
            )
        session = CdpSession(port=port)
        _run(session._connect_and_create())
        return session

    async def _connect_and_create(self):
        """连接 CDP 调试端口并创建新页面"""
        import websockets
        import requests

        # 创建新页面
        resp = requests.put(
            f"http://127.0.0.1:{self._port}/json/new?url=about:blank",
            timeout=5,
        )
        if resp.status_code == 200:
            page = resp.json()
            self._target_id = page.get("id")
        else:
            raise RuntimeError("无法创建新页面")

        # 连接 WebSocket
        ws_url = f"ws://127.0.0.1:{self._port}/devtools/page/{self._target_id}"
        self._ws = await websockets.connect(ws_url, max_size=2**20)
        await self._send("Runtime.enable")

    async def _send(self, method: str, params: dict = None) -> dict:
        """发送 CDP 命令并等待响应"""
        self._msg_id += 1
        msg = {"id": self._msg_id, "method": method, "params": params or {}}
        await self._ws.send(json.dumps(msg))
        while True:
            resp = json.loads(await self._ws.recv())
            if resp.get("id") == self._msg_id:
                if "error" in resp:
                    raise RuntimeError(resp["error"].get("message", "CDP error"))
                return resp.get("result", {})
            # 忽略事件消息

    # ─── 5 个基础操作 ───

    def navigate(self, url: str):
        """导航到指定 URL"""
        _run(self._send("Page.enable"))
        _run(self._send("Page.navigate", {"url": url}))
        # 等页面加载
        _run(self._wait_for_page_load())

    async def _wait_for_page_load(self, timeout=15):
        """等待页面加载完成"""
        deadline = time.time() + timeout
        while time.time() < deadline:
            result = await self._send("Runtime.evaluate", {
                "expression": "document.readyState",
                "returnByValue": True,
            })
            state = result.get("result", {}).get("value")
            if state == "complete":
                return
            await asyncio.sleep(0.3)

    def input_text(self, text: str):
        """在聚焦的元素中输入文本（CDP Input.insertText）"""
        _run(self._send("Input.insertText", {"text": text}))

    def click(self, selector_or_text: str = None):
        """
        点击页面元素。
        如果传选择器，用 JS 查找并点击。
        如果不传，点击当前焦点。
        """
        if selector_or_text:
            # 用 JS 查找并点击
            _run(self._send("Runtime.evaluate", {
                "expression": f"""
                (() => {{
                    // 先试试 CSS 选择器
                    let el = document.querySelector({json.dumps(selector_or_text)});
                    if (el) {{ el.click(); return 'clicked_by_selector'; }}
                    // 再试试文本匹配
                    const all = document.querySelectorAll('button, a, [role="button"]');
                    for (const e of all) {{
                        if ((e.textContent || '').trim() === {json.dumps(selector_or_text)}) {{
                            e.click();
                            return 'clicked_by_text';
                        }}
                    }}
                    return 'not_found';
                }})()
                """,
                "returnByValue": True,
            }))
        else:
            # 点击当前鼠标位置（默认点击页面中心）
            _run(self._send("Input.dispatchMouseEvent", {
                "type": "mousePressed",
                "x": 400,
                "y": 300,
                "button": "left",
                "clickCount": 1,
            }))
            _run(self._send("Input.dispatchMouseEvent", {
                "type": "mouseReleased",
                "x": 400,
                "y": 300,
                "button": "left",
                "clickCount": 1,
            }))

    def read(self) -> str:
        """读取当前页面的文本内容"""
        result = _run(self._send("Runtime.evaluate", {
            "expression": "document.body?.innerText || ''",
            "returnByValue": True,
        }))
        return (result.get("result", {}).get("value") or "")[:5000]

    def screenshot(self) -> bytes:
        """截取当前页面截图，返回 PNG 字节"""
        result = _run(self._send("Page.captureScreenshot", {
            "format": "png",
            "fromSurface": True,
        }))
        data = result.get("data", "")
        if data:
            import base64
            return base64.b64decode(data)
        return b""

    def snapshot(self) -> dict:
        """
        页面快照：返回结构化页面信息。
        在浏览器内运行 JS，不走 DOM 解析，不传原始 HTML。

        Returns:
            title:       页面标题
            url:         当前 URL
            page_type:   页面类型 (search/login/article/page/unknown)
            is_logged_in: 是否已登录
            main_content: 正文文本（最多 1000 字）
            actions:     可交互元素列表 [{tag, selector, text, ...}]
            obstacles:   页面障碍列表 [login_overlay, captcha, ...]
        """
        result = _run(self._send("Runtime.evaluate", {
            "expression": _SNAPSHOT_JS,
            "returnByValue": True,
            "awaitPromise": True,
        }))
        return result.get("result", {}).get("value", {})

    def close(self):
        """关闭页面（不关浏览器）"""
        if self._ws:
            _run(self._ws.close())
            self._ws = None
        if self._target_id:
            import requests
            try:
                requests.post(
                    f"http://127.0.0.1:{self._port}/json/close/{self._target_id}",
                    timeout=3,
                )
            except Exception:
                pass

    # ─── 高级组合操作 ───

    def publish_article(self, url: str, title: str, content: str):
        """
        在目标页面发布文章——自动完成导航→检测登录→填入→发布。
        这是 CdpClient 级别的组合操作，不是 @service。
        """
        self.navigate(url)
        # 检测是否要登录（URL 是否包含 /signin /login）
        current_url = _run(self._send("Runtime.evaluate", {
            "expression": "window.location.href",
            "returnByValue": True,
        }))
        url_str = (current_url.get("result", {}).get("value") or "")
        if "signin" in url_str or "login" in url_str:
            return {
                "status": "need_login",
                "message": "页面跳转到登录页，请在浏览器窗口中手动登录",
                "url": url_str,
            }

        # 填入标题 + 内容
        self.input_text(f"{title}\n\n{content}")
        return {"status": "filled", "note": "内容已填入，请检查后发布"}


# ════════════════════════════════════════════════════════════════
# 会话管理器
# ════════════════════════════════════════════════════════════════

_sessions: dict[str, "tuple[CdpSession, float]"] = {}

_SESSION_TIMEOUT = 300  # 5 分钟无操作自动关闭


def _get_session(session_id: str) -> Optional[CdpSession]:
    """获取或创建会话"""
    now = time.time()
    if session_id in _sessions:
        session, _ = _sessions[session_id]
        _sessions[session_id] = (session, now)
        return session
    session = CdpSession.start()
    _sessions[session_id] = (session, now)
    return session


def _cleanup_expired_sessions():
    """清理超时会话"""
    now = time.time()
    expired = [
        sid for sid, (_, ts) in _sessions.items()
        if now - ts > _SESSION_TIMEOUT
    ]
    for sid in expired:
        session, _ = _sessions.pop(sid)
        try:
            session.close()
        except Exception:
            pass
    return len(expired)


def list_sessions() -> list[dict]:
    """列出所有活跃会话"""
    return [
        {
            "id": sid,
            "age_seconds": int(time.time() - ts),
        }
        for sid, (_, ts) in _sessions.items()
    ]


def close_session(session_id: str) -> bool:
    """关闭指定会话"""
    if session_id in _sessions:
        session, _ = _sessions.pop(session_id)
        try:
            session.close()
        except Exception:
            pass
        return True
    return False


# ════════════════════════════════════════════════════════════════
# LIM Service 注册
# ════════════════════════════════════════════════════════════════


@service(
    name="cdp_navigate",
    description="打开浏览器并导航到指定 URL。返回页面标题和当前URL",
    level=1,
)
def cdp_navigate(url: str, session_id: str = "default"):
    """打开浏览器并导航到 URL"""
    session = _get_session(session_id)
    session.navigate(url)
    page_text = session.read()
    first_line = page_text.split("\n")[0][:80] if page_text else ""
    return {
        "status": "navigated",
        "url": url,
        "session_id": session_id,
        "page_title": first_line,
    }


@service(
    name="cdp_input",
    description="在页面当前焦点位置输入文本。通常先调用 cdp_click 聚焦到输入框",
    level=2,
)
def cdp_input(text: str, session_id: str = "default"):
    """输入文本到当前焦点"""
    session = _get_session(session_id)
    session.input_text(text)
    return {
        "status": "input_done",
        "length": len(text),
        "session_id": session_id,
    }


@service(
    name="cdp_click",
    description="点击页面上的元素。可传 CSS 选择器或按钮文本。不传则点击页面中心",
    level=2,
)
def cdp_click(selector: str = None, session_id: str = "default"):
    """点击元素"""
    session = _get_session(session_id)
    session.click(selector)
    return {
        "status": "click_done",
        "selector": selector or "center",
        "session_id": session_id,
    }


@service(
    name="cdp_read",
    description="读取当前页面的文字内容（前 5000 字），用于了解页面状态",
    level=1,
)
def cdp_read(session_id: str = "default"):
    """读取页面文本"""
    session = _get_session(session_id)
    text = session.read()
    return {
        "status": "read_done",
        "content": text[:3000],
        "length": len(text),
        "session_id": session_id,
    }


@service(
    name="cdp_screenshot",
    description="截取当前页面的截图，返回 base64 编码的 PNG 图片",
    level=1,
)
def cdp_screenshot(session_id: str = "default"):
    """截图"""
    session = _get_session(session_id)
    data = session.screenshot()
    if data:
        import base64
        return {
            "status": "screenshot_done",
            "image_base64": base64.b64encode(data).decode(),
            "size_bytes": len(data),
            "session_id": session_id,
        }
    return {"status": "error", "message": "截图失败", "session_id": session_id}


@service(
    name="cdp_snapshot",
    description="页面快照：返回结构化页面信息（类型/登录状态/可交互元素/障碍）。AI用这个理解页面，不够力再走read或screenshot",
    level=1,
)
def cdp_snapshot(session_id: str = "default"):
    """
    页面快照：在浏览器内运行 JS，返回结构化页面地图。
    比 cdp_read 更聪明——不只倒纯文本，而是告诉你页面上有什么、能干什么、被什么挡住了。
    """
    session = _get_session(session_id)
    snap = session.snapshot()
    return {
        "status": "snapshot_done",
        "session_id": session_id,
        **snap,
    }


@service(
    name="cdp_execute",
    description="目标导向执行：说一句话（如'搜索AI工具'），LIM自动拆步骤/判断障碍/执行/验证。不用手动拼navigate+click+input",
    level=2,
)
def cdp_execute(goal: str, session_id: str = "default"):
    """层2 — 策略路由。AI 说一句话，LIM 拆步骤执行"""
    session = _get_session(session_id)
    snap = session.snapshot()
    obstacles = snap.get("obstacles", [])
    actions = snap.get("actions", [])

    if "login_overlay" in obstacles:
        return {"status": "blocked", "reason": "login_required", "message": "页面要求登录", "session_id": session_id}
    if "captcha" in obstacles:
        return {"status": "blocked", "reason": "captcha", "message": "验证码拦截", "session_id": session_id}

    g = goal
    
    # 搜索
    if "搜索" in g or "搜" in g or "search" in g.lower():
        query = g.replace("搜索", "").replace("搜", "").replace("search", "").replace("一下", "").strip()
        inputs = [a for a in actions if a.get("tag") in ("input", "textarea")]
        if not inputs:
            return {"status": "no_input", "message": "页面没有输入框", "snapshot": snap, "session_id": session_id}
        inp = inputs[0]
        session.click(inp["selector"])
        session.input_text(query)
        btns = [a for a in actions if "搜索" in a.get("text","") or "百度一下" in a.get("text","")]
        if btns:
            session.click(btns[0]["selector"])
        after = session.snapshot()
        return {"status": "searched", "query": query, "snapshot_after": after, "session_id": session_id}

    # 点击
    if g.startswith("点") or g.startswith("点击") or g.startswith("按") or g.startswith("打开"):
        target = g.replace("点","").replace("击","").replace("按","").replace("打开","").strip()
        for a in actions:
            if target in a.get("text",""):
                session.click(a["selector"])
                after = session.snapshot()
                return {"status": "clicked", "target": target, "snapshot_after": after, "session_id": session_id}
        return {"status": "not_found", "target": target, "available": [a["text"] for a in actions[:10]], "session_id": session_id}

    # 导航
    if g.startswith("去") or g.startswith("到") or g.startswith("打开网页") or g.startswith("导航"):
        url = g.replace("去","").replace("到","").replace("打开网页","").replace("导航","").replace("到","").strip()
        # 常见中文站点名映射
        _domains = {"百度":"baidu.com", "知乎":"zhihu.com", "小红书":"xiaohongshu.com", "微博":"weibo.com", "b站":"bilibili.com", "bilibili":"bilibili.com", "淘宝":"taobao.com", "京东":"jd.com", "抖音":"douyin.com"}
        for cn, domain in _domains.items():
            if cn in url and domain not in url:
                url = domain
                break
        if not url.startswith("http"):
            url = "https://" + url
        session.navigate(url)
        after = session.snapshot()
        return {"status": "navigated", "url": url, "snapshot_after": after, "session_id": session_id}

    # 阅读
    if "读" in g or "看" in g or "内容" in g or "正文" in g:
        return {"status": "read", "content": snap.get("main_content",""), "page": snap.get("title",""), "session_id": session_id}

    # 无法匹配
    return {"status": "unknown_goal", "goal": goal, "hint": "试试: 搜索XXX / 点击XXX / 去xxx.com / 读正文", "snapshot": snap, "session_id": session_id}


@service(
    name="cdp_session_list",
    description="列出所有活跃的浏览器会话",
    level=1,
)
def cdp_session_list():
    """列出所有会话"""
    _cleanup_expired_sessions()
    sessions = list_sessions()
    return {
        "status": "ok",
        "sessions": sessions,
        "count": len(sessions),
    }


@service(
    name="cdp_session_close",
    description="关闭指定的浏览器会话",
    level=2,
)
def cdp_session_close(session_id: str = "default"):
    """关闭会话"""
    ok = close_session(session_id)
    return {
        "status": "closed" if ok else "not_found",
        "session_id": session_id,
    }


# ════════════════════════════════════════════════════════════════
# CLI 入口
# ════════════════════════════════════════════════════════════════

def serve():
    """启动含 CDP 的 MCP Server"""
    from lim import serve as lim_serve
    print("[lim_cdp] CDP 浏览器通道已注册")
    print(f"[lim_cdp] 寄存器: 9 个 CDP 操作 (基础7+会话2)")
    lim_serve()


def main():
    """CLI 入口"""
    import sys

    args = sys.argv[1:]

    if not args or args[0] == "serve":
        serve()
    elif args[0] == "open" and len(args) >= 2:
        url = args[1]
        session = CdpSession.start()
        session.navigate(url)
        text = session.read()
        print(f"页面标题: {text[:100]}...")
        print("输入 quit 关闭")
        while True:
            try:
                cmd = input("> ").strip()
                if cmd == "quit":
                    break
                elif cmd == "read":
                    print(session.read()[:500])
                elif cmd.startswith("click "):
                    session.click(cmd[6:])
                    print("clicked")
                else:
                    print("命令: read / click <sel> / quit")
            except (EOFError, KeyboardInterrupt):
                break
        session.close()
    elif args[0] == "list":
        sessions = list_sessions()
        for s in sessions:
            print(f"  [{s['id']}] 活跃 {s['age_seconds']}s")
        print(f"共 {len(sessions)} 个会话")
    else:
        print("用法: python lim_cdp.py serve | open <url> | list")


if __name__ == "__main__":
    main()
