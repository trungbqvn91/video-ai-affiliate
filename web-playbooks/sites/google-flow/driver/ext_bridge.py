"""Cầu nối tới extension 'Flow Automation – Auto Flow' qua CDP, CHỈ gắn vào trang của extension (không gắn tab Flow).
Dùng:  python ext_bridge.py probe
Hàm: ext_eval(js) chạy JS trong trang extension (có chrome.* API)."""
import asyncio, json, os, sys, urllib.request
import websockets

PORT = int(__import__("os").environ.get("FLOW_CDP_PORT", "9333"))
EXT_ID = "fnmijgmnjpealnnadjpjilaanhhambeb"

def _targets():
    return json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list"))

def ext_page():
    for t in _targets():
        if t["type"] == "page" and t["url"].startswith(f"chrome-extension://{EXT_ID}/"):
            return t
    # chưa có trang extension nào (khung bên cạnh không tự mở): mở trang workflow của extension trong tab nền
    url = f"chrome-extension://{EXT_ID}/src/ui/workflow/index.html"
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/json/new?{url}", method="PUT")
    urllib.request.urlopen(req).read()
    import time; time.sleep(2)
    for t in _targets():
        if t["type"] == "page" and t["url"].startswith(f"chrome-extension://{EXT_ID}/"):
            return t
    raise RuntimeError("khong mo duoc trang extension")

async def _eval(js):
    t = ext_page()
    async with websockets.connect(t["webSocketDebuggerUrl"], max_size=64 * 1024 * 1024) as ws:
        await ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate",
                                  "params": {"expression": js, "awaitPromise": True, "returnByValue": True}}))
        while True:
            m = json.loads(await ws.recv())
            if m.get("id") == 1:
                r = m["result"]
                if "exceptionDetails" in r:
                    raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description", str(r)))
                return r["result"].get("value")

def ext_eval(js):
    return asyncio.run(_eval(js))

def show_window():
    """Đưa cửa sổ Chrome lên màn hình (extension bắt buộc cửa sổ hiển thị; thu nhỏ thì kẹt mỗi bước 4-5 phút)."""
    async def go():
        v = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version"))
        async with websockets.connect(v["webSocketDebuggerUrl"], max_size=None) as ws:
            n = 0
            async def call(m, p=None):
                nonlocal n
                n += 1; i = n
                await ws.send(json.dumps({"id": i, "method": m, "params": p or {}}))
                while True:
                    r = json.loads(await ws.recv())
                    if r.get("id") == i:
                        return r.get("result", r)
            ts = (await call("Target.getTargets"))["targetInfos"]
            t = next(x for x in ts if x["type"] == "page" and x["url"].startswith("https://flow.google.com"))
            w = await call("Browser.getWindowForTarget", {"targetId": t["targetId"]})
            if w["bounds"].get("windowState") == "minimized":
                await call("Browser.setWindowBounds", {"windowId": w["windowId"], "bounds": {"windowState": "normal"}})
            await call("Target.activateTarget", {"targetId": t["targetId"]})
    asyncio.run(go())

if __name__ == "__main__":
    if sys.argv[1:] == ["zoom"]:
        ext_eval("(async()=>{const [t]=await chrome.tabs.query({url:'*://flow.google.com/*'});await chrome.tabs.setZoom(t.id,1);return 1})()")
    elif sys.argv[1:] == ["probe"]:
        print(json.dumps(ext_eval("""(async()=>{
          const tabs=await chrome.tabs.query({url:'*://flow.google.com/*'});
          const st=await chrome.storage.local.get(null);
          return {href:location.href, flowTabs:tabs.map(t=>({id:t.id,url:t.url})),
                  storageKeys:Object.keys(st).slice(0,40)};})()"""), ensure_ascii=False, indent=1))


def reset_zoom():
    """Content script của extension đặt zoom 0,8 mỗi lần tải trang Flow; trả về 1 để vùng bấm của flow_lib không lệch."""
    import subprocess
    subprocess.run([sys.executable, os.path.abspath(__file__), "zoom"], capture_output=True, timeout=60)  # tiến trình riêng: không chạy asyncio trong vòng lặp của Playwright


def patch_flow(f):
    """Bọc f.ensure_project để luôn reset zoom sau khi tải trang."""
    orig = f.ensure_project
    def wrapped(*a, **k):
        r = orig(*a, **k)
        reset_zoom()
        f.pg.wait_for_timeout(1200)
        return r
    f.ensure_project = wrapped
    return f
