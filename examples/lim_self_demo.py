"""
LIM Demo — 自我展示脚本
用 LIM CDP 控制浏览器，演示 LIM 自身的能力。

用法:
    python examples/lim_self_demo.py
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from lim_cdp import CdpSession, cdp_snapshot, cdp_execute
import json

def print_header(text):
    print()
    print("=" * 60)
    print("  " + text)
    print("=" * 60)

def print_json(data):
    print(json.dumps(data, ensure_ascii=False, indent=2)[:800])

# ── 1. 导览页 → 打开 GitHub ──
print_header("1/4 导航到 GitHub — lim 仓库")
session = CdpSession.start()
session.navigate("https://github.com/M-xiaoy/lim")
print("  ✅ 已打开")

snap = cdp_snapshot(session_id="default")
print(f"  页面: {snap.get('title','?')}")
print(f"  README 段落: {snap.get('main_content','?')[:200]}")
print()

# ── 2. 快照理解页面 ──
print_header("2/4 页面快照 — 结构化理解")
print(f"  页面类型: {snap.get('page_type','?')}")
print(f"  登录状态: {snap.get('is_logged_in','?')}")
print(f"  可操作元素: {len(snap.get('actions',[]))} 个")
for a in snap.get('actions',[])[:8]:
    print(f"    <{a.get('tag','?')}> {a.get('text','')[:30]}")
print()

# ── 3. 执行操作 — 搜索 ──
print_header("3/4 一句话执行 — 搜索演示")
r = cdp_execute(goal="搜索cdp", session_id="default")
print(f"  状态: {r.get('status','?')}")
after = r.get("snapshot_after", {})
if after:
    print(f"  结果页: {after.get('title','?')[:60]}")
    print(f"  内容预览: {(after.get('main_content','')[:200])}")
print()

# ── 4. 展示 LIM 的 9 个 Service ──
print_header("4/4 LIM CDP Service 一览")
from lim import list_services
services = list_services()
for name, info in services.items():
    level = info.get("level", "?")
    desc = info.get("description", "")
    print(f"  [{level}] {name}")
    print(f"       {desc[:60]}")

# 截图留念
png = session.screenshot()
screenshot_path = os.path.join(os.path.dirname(__file__), "..", "demo_screenshot.png")
with open(screenshot_path, "wb") as f:
    f.write(png)
print(f"\n  📸 截图保存: demo_screenshot.png ({len(png)} bytes)")

session.close()
print("\n✅ LIM 自演示完成")
