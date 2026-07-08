"""
LIM Desktop — 后台浏览器代理

让你的 Edge 带上调试端口，LIM CDP 共享你的登录态。

用法:
    python lim_desktop.py start     # 启动后台 Edge（带调试端口）
    python lim_desktop.py status    # 查看状态
    python lim_desktop.py stop      # 关闭后台 Edge
"""
import os, sys, json, time, signal, subprocess, socket, atexit
from pathlib import Path

PORT_FILE = Path(os.environ.get("TEMP", ".")) / "lim_desktop_port.json"
_DEBUG_PORT = None
_PROCESS = None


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


def read_port_file():
    if PORT_FILE.exists():
        try:
            data = json.loads(PORT_FILE.read_text())
            return data
        except:
            pass
    return None


def write_port_file(port):
    PORT_FILE.write_text(json.dumps({
        "port": port,
        "pid": os.getpid(),
        "timestamp": time.time(),
    }))


def clear_port_file():
    if PORT_FILE.exists():
        PORT_FILE.unlink()


def is_browser_alive(port):
    import requests
    try:
        r = requests.get(f"http://127.0.0.1:{port}/json/version", timeout=2)
        return r.status_code == 200
    except:
        return False


def start_daemon():
    global _DEBUG_PORT, _PROCESS
    
    print("[LIM Desktop] 启动浏览器代理...")
    
    edge_path = find_edge()
    if not edge_path:
        print("  ❌ 未找到 Edge 浏览器")
        return False

    # 找一个空闲端口
    port = find_free_port()
    print(f"  📌 分配端口: {port}")
    
    # 启动 Edge（headless，带调试端口）
    # 注意：如果你的 Edge 正在运行，这会打开一个新的背景标签页
    # 如果想完全共享主窗口的登录态，先关闭 Edge 再启动更好
    _PROCESS = subprocess.Popen(
        [edge_path,
         f"--remote-debugging-port={port}",
         "--headless=new",
         "--no-first-run",
         "about:blank"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    
    # 等待就绪
    import requests
    for i in range(15):
        time.sleep(1)
        try:
            r = requests.get(f"http://127.0.0.1:{port}/json/version", timeout=2)
            if r.status_code == 200:
                browser = r.json().get("Browser", "?")
                print(f"  ✅ Edge 已就绪 ({browser})")
                print(f"  📝 端口: {port}")
                _DEBUG_PORT = port
                write_port_file(port)
                atexit.register(stop_daemon)
                return True
        except:
            pass
    
    print("  ❌ Edge 启动超时")
    return False


def stop_daemon():
    global _PROCESS
    if _PROCESS:
        try:
            _PROCESS.terminate()
            _PROCESS.wait(timeout=5)
            print("  ✅ Edge 已关闭")
        except:
            try:
                _PROCESS.kill()
                print("  ✅ Edge 已强制关闭")
            except:
                pass
        _PROCESS = None
    clear_port_file()


def status():
    data = read_port_file()
    if not data:
        print("[LIM Desktop] 状态: 未运行")
        return
    
    port = data.get("port")
    alive = is_browser_alive(port)
    if alive:
        import requests
        r = requests.get(f"http://127.0.0.1:{port}/json/version", timeout=2)
        browser = r.json().get("Browser", "?")
        print(f"[LIM Desktop] 状态: 运行中")
        print(f"  端口: {port}")
        print(f"  浏览器: {browser}")
        print(f"  进程ID: {data.get('pid')}")
    else:
        print(f"[LIM Desktop] 状态: 端口文件存在但浏览器无响应")
        print(f"  端���: {port}")
        clear_port_file()


def main():
    args = sys.argv[1:]
    
    if not args or args[0] == "start":
        if read_port_file() and is_browser_alive(read_port_file().get("port", 0)):
            print("[LIM Desktop] 已经有运行中的实例")
            status()
            return
        if start_daemon():
            print("[LIM Desktop] 按 Ctrl+C 停止代理")
            try:
                while True:
                    time.sleep(10)
            except KeyboardInterrupt:
                print()
                stop_daemon()
        
    elif args[0] == "stop":
        stop_daemon()
        
    elif args[0] == "status":
        status()
        
    elif args[0] == "restart":
        stop_daemon()
        time.sleep(1)
        start_daemon()
        
    else:
        print("用法: python lim_desktop.py [start|stop|status|restart]")


if __name__ == "__main__":
    main()
