"""
LIM Desktop — 后台浏览器代理 (v0.2)

共享浏览器模式：用户 + AI 共用同一个浏览器窗口。
- 非无头模式启动（用户可见可交互）
- 独立 Profile（~/.lim/profile），登录态持久化
- AI 通过 CDP 操控，用户看得见在做什么
- Stop 自动清理所有孤儿进程

用法:
    python -m lim.desktop start      # 启动共享浏览器
    python -m lim.desktop status     # 查看状态
    python -m lim.desktop stop       # 关闭浏览器（含孤儿进程清理）
"""
import os, sys, json, time, signal, subprocess, socket, atexit, requests
from pathlib import Path

# ── 常量 ──────────────────────────────────────────────────
LIM_DIR = Path.home() / ".lim"
PROFILE_DIR = LIM_DIR / "profile"
PORT_FILE = LIM_DIR / "desktop_port.json"


# ── 端口工具 ──────────────────────────────────────────────
def find_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def find_edge():
    candidates = [
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


# ── 端口文件（含 PID 追踪） ──────────────────────────────
def read_port_data():
    if PORT_FILE.exists():
        try:
            return json.loads(PORT_FILE.read_text())
        except:
            pass
    return None


def write_port_data(port, pids):
    PORT_FILE.write_text(json.dumps({
        "port": port,
        "pids": pids,
        "pid": os.getpid(),       # 本进程 PID（方便调试定位）
        "timestamp": time.time(),
        "profile": str(PROFILE_DIR),
    }, indent=2))


def clear_port_data():
    if PORT_FILE.exists():
        PORT_FILE.unlink()


def is_browser_alive(port):
    try:
        r = requests.get(f"http://127.0.0.1:{port}/json/version", timeout=2)
        return r.status_code == 200
    except:
        return False


# ── 进程清理 ──────────────────────────────────────────────
def kill_process_tree(pid):
    """用 taskkill 杀掉进程树（Windows 原生，不需要 psutil）"""
    try:
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(pid)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=5
        )
        return True
    except:
        return False


def find_orphan_edges():
    """
    查找可能残留的 LIM Edge 孤儿进程：
    - Edge 进程
    - 启动目录含 ~/.lim/profile（LIM 专用 profile）
    - 无主窗口标题（headless 或无窗口模式）
    """
    try:
        import psutil
        orphans = []
        for proc in psutil.process_iter(["pid", "name", "cmdline", "create_time"]):
            try:
                if proc.info["name"] and "msedge" in proc.info["name"].lower():
                    cmdline = " ".join(proc.info.get("cmdline") or [])
                    # 匹配 LIM profile 路径
                    if str(PROFILE_DIR) in cmdline:
                        orphans.append(proc.info["pid"])
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        return orphans
    except ImportError:
        # 没有 psutil，用 wmic 兜底
        try:
            result = subprocess.run(
                ['wmic', 'process', 'where', f'name="msedge.exe"', 'get', 'processid,commandline'],
                capture_output=True, text=True, timeout=10
            )
            orphans = []
            for line in result.stdout.splitlines():
                line = line.strip()
                if str(PROFILE_DIR) in line and line:
                    parts = line.rsplit(None, 1)
                    if parts and parts[-1].isdigit():
                        orphans.append(int(parts[-1]))
            return orphans
        except:
            return []


def cleanup_all():
    """完整清理：跟踪 PID + 孤儿 Edge 进程"""
    data = read_port_data()
    killed = []

    # 1. 清理跟踪列表中的 PID
    tracked_pids = set(data.get("pids", [])) if data else set()
    for pid in tracked_pids:
        if kill_process_tree(pid):
            killed.append(pid)

    # 2. 查找并清理孤儿 Edge（LIM profile 相关的）
    orphans = find_orphan_edges()
    for pid in orphans:
        if pid not in tracked_pids:  # 避免重复
            if kill_process_tree(pid):
                killed.append(pid)

    # 3. 清除端口文件
    clear_port_data()

    return killed


# ── 核心逻辑 ──────────────────────────────────────────────
def start_daemon():
    print("[LIM Desktop] 启动共享浏览器...")

    # 确保 profile 目录存在
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    print(f"  📁 Profile: {PROFILE_DIR}")

    edge_path = find_edge()
    if not edge_path:
        print("  ❌ 未找到 Edge 浏览器")
        return False

    port = find_free_port()
    print(f"  📌 调试端口: {port}")

    # 启动非无头 Edge，带独立 Profile
    # 用户可见可交互，AI 通过 CDP 操控
    proc = subprocess.Popen(
        [edge_path,
         f"--remote-debugging-port={port}",
         f"--user-data-dir={PROFILE_DIR}",
         "--no-first-run",
         "--no-default-browser-check",
         "--window-size=1200,800",
         "about:blank"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    # 等待就绪
    print("  ⏳ 等待浏览器就绪...")
    for i in range(20):
        time.sleep(1)
        try:
            r = requests.get(f"http://127.0.0.1:{port}/json/version", timeout=2)
            if r.status_code == 200:
                browser = r.json().get("Browser", "?")
                print(f"  ✅ Edge 已就绪 ({browser})")
                print(f"  📝 端口: {port}")
                print(f"  🖥️  窗口: 可见（非无头模式）")
                print(f"  🔑 状态: 首次启动需登录网站，之后 AI 共享登录态")

                # 记录 PID（含进程树）
                pids = [proc.pid]
                write_port_data(port, pids)

                # 注册退出清理
                atexit.register(cleanup_all)
                return True
        except:
            pass

    print("  ❌ Edge 启动超时")
    return False


def stop_daemon():
    print("[LIM Desktop] 停止共享浏览器...")
    killed = cleanup_all()
    if killed:
        print(f"  ✅ 已清理 {len(killed)} 个进程: {killed}")
    else:
        print("  ⏭ 未发现运行中的 LIM 浏览器进程")


def status_daemon():
    data = read_port_data()
    if not data:
        print("[LIM Desktop] 状态: 未运行")
        return

    port = data.get("port")
    alive = is_browser_alive(port)

    if alive:
        try:
            r = requests.get(f"http://127.0.0.1:{port}/json/version", timeout=2)
            browser = r.json().get("Browser", "?")
            print(f"[LIM Desktop] 状态: ✅ 运行中")
            print(f"  端口: {port}")
            print(f"  浏览器: {browser}")
            print(f"  Profile: {data.get('profile', '?')}")
            print(f"  跟踪 PID: {data.get('pids', [])}")
        except:
            print(f"[LIM Desktop] 状态: ⚠️ 端口文件存在但无响应")
            print(f"  端口: {port}")
            clear_port_data()
    else:
        print(f"[LIM Desktop] 状态: ⚠️ 端口文件存在但浏览器未响应")
        print(f"  端口: {port}")
        print("  运行 `stop` 清理残留状态")


# ── 入口 ──────────────────────────────────────────────────
def main():
    args = sys.argv[1:]

    if not args or args[0] == "start":
        data = read_port_data()
        if data and is_browser_alive(data.get("port", 0)):
            print("[LIM Desktop] 已经有运行中的实例")
            status_daemon()
            return
        if start_daemon():
            print()
            print("  按 Ctrl+C 停止代理 (或另开终端运行 stop)")
            try:
                while True:
                    time.sleep(10)
            except KeyboardInterrupt:
                print()
                stop_daemon()

    elif args[0] == "stop":
        stop_daemon()

    elif args[0] == "status":
        status_daemon()

    elif args[0] == "restart":
        stop_daemon()
        time.sleep(2)
        start_daemon()

    else:
        print("用法: python -m lim.desktop [start|stop|status|restart]")


if __name__ == "__main__":
    main()
