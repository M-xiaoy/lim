"""
LIM Demo — 浏览器通道能力展示
演示 cdp_snapshot (页面理解) + cdp_execute (一句话操作)

用法:
    python examples/lim_demo.py
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import json

from lim_cdp import CdpSession, cdp_snapshot, cdp_execute

session = CdpSession.start()

# ── 1. 导航到公开页面 ──
print("=" * 60)
print("  LIM CDP Demo — 浏览器通道能力展示")
print("=" * 60)

session.navigate("https://en.wikipedia.org/wiki/Python_(programming_language)")
print("\n[1/4] 导航到 Wikipedia (Python 词条)")
snap = cdp_snapshot(session_id="default")
print(f"  标题: {snap.get('title','?')}")
print(f"  页面类型: {snap.get('page_type','?')}")
print(f"  已登录: {snap.get('is_logged_in')}")
print(f"  障碍: {snap.get('obstacles')}")

# ── 2. 结构化页面地图 ──
print("\n[2/4] 页面结构化快照:")
print(f"  可操作元素: {len(snap.get('actions',[]))} 个")
# 显示不同类型的元素
for a in snap.get('actions',[])[:5]:
    print(f"    <{a.get('tag','?')}> \"{a.get('text','')[:35]}\"")
# 统计按钮/链接/输入
actions = snap.get('actions',[])
links = [a for a in actions if a.get('tag') == 'a']
btns = [a for a in actions if a.get('tag') == 'button']
inputs = [a for a in actions if a.get('tag') in ('input','textarea')]
print(f"    其中: {len(links)} 链接, {len(btns)} 按钮, {len(inputs)} 输入框")

# ── 3. 搜索执行 ──
print("\n[3/4] 一句话操作测试")
session.navigate("https://www.baidu.com")
r = cdp_execute(goal="搜索Python教程", session_id="default")
print(f"  目标: 搜索Python教程")
print(f"  状态: {r.get('status','?')}")
after = r.get("snapshot_after", {})
if after:
    title = after.get('title','')[:50]
    content = after.get('main_content','')[:150]
    print(f"  结果页: {title}")
    print(f"  内容: {content}")

# ── 4. 截图 ──
png = session.screenshot()
shot_path = os.path.join(os.path.dirname(__file__), "..", "demo_baidu.png")
with open(shot_path, "wb") as f:
    f.write(png)
print(f"\n[4/4] 📸 百度搜索截图: demo_baidu.png ({len(png)} bytes)")

session.close()
print("\n✅ Demo 完成")
