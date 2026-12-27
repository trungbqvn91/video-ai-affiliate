"""Động cơ 'extension': gửi lô tới extension Auto Flow qua web-playbooks/.../ext_bridge.py và nhặt clip từ thư mục Tải xuống.
Không gắn vào tab Flow. Cửa sổ Chrome phải hiển thị."""
import base64, json, mimetypes, os, sys, time

sys.path.insert(0, r"D:\CLAUDE\web-playbooks\sites\google-flow\driver")
from ext_bridge import ext_eval, show_window  # noqa: E402

DOWNLOADS = os.path.join(os.path.expanduser("~"), "Downloads")

HOOK = r"""(()=>{window.__log=window.__log||[];if(!window.__hook){window.__hook=1;chrome.runtime.onMessage.addListener(m=>{
 if(['ACTION_LOG','PROMPT_GROUP_STATUS'].includes(m.type))window.__log.push({t:Date.now(),type:m.type,d:m.data})});}return Date.now()})()"""


def data_url(path):
    mt = mimetypes.guess_type(path)[0] or "image/png"
    return f"data:{mt};base64," + base64.b64encode(open(path, "rb").read()).decode()


def submit(group, folder, prompt, secs, image_paths, names, model="Omni", ratio="9:16"):
    """Gửi 1 việc dạng Thành phần. Trả mốc thời gian (ms, đồng hồ trình duyệt) để lọc nhật ký."""
    show_window()
    ext_eval(HOOK)
    payload = {"prompt": prompt, "mode": "componentsToVideo", "aspectRatio": ratio, "model": model, "videoOption": f"{secs}s",
               "outputCount": 1, "maxRetries": 1, "autoDownloadResourceQuality": "720", "autoChangeFileName": True,
               "folderName": folder, "promptIndex": 1, "totalPrompts": 1,
               "images": [{"base64": data_url(p), "name": n} for p, n in zip(image_paths, names)]}
    js = ("(async()=>{const t0=Date.now();"
          f"await chrome.runtime.sendMessage({{type:'SET_FOLDER_NAME',folderName:{json.dumps(folder)},prefix:'',autoChangeFileName:true}});"
          "const [tab]=await chrome.tabs.query({url:'*://flow.google.com/*'});"
          f"const r=await chrome.tabs.sendMessage(tab.id,{{type:'AUTO_FILL_FLOW',groupId:{json.dumps(group)},concurrentPrompts:1,promptDelaySecondsMin:0,promptDelaySecondsMax:0,payloads:[{json.dumps(payload)}]}});"
          "return JSON.stringify({t0,r});})()")
    out = json.loads(ext_eval(js))
    if not (out.get("r") or {}).get("success"):
        raise RuntimeError("extension khong nhan lenh: " + json.dumps(out))
    return out["t0"]


def wait(group, t0, timeout=1200):
    """Chờ nhóm xong. Trả dict: ok, file, errors, log. Lỗi chứa 'bất thường' -> blocked=True."""
    t_end = time.time() + timeout
    while time.time() < t_end:
        entries = json.loads(ext_eval(f"JSON.stringify((window.__log||[]).filter(x=>x.t>={int(t0)}))"))
        errs = [x["d"]["message"] for x in entries if x["type"] == "ACTION_LOG" and x["d"].get("level") == "error"]
        text = " | ".join(str(x["d"].get("message", x["d"])) for x in entries if x["type"] == "ACTION_LOG")
        blocked = any(k in text.lower() for k in ("bất thường", "unusual", "something went wrong"))
        status = None
        for x in entries:
            if x["type"] == "PROMPT_GROUP_STATUS" and x["d"].get("id") == group:
                status = x["d"].get("status")
        up_fail = "Failed to upload" in text
        if blocked or errs or status in ("error", "cancelled"):
            return {"ok": False, "blocked": blocked, "errors": errs or [status or "blocked"], "log": text[-600:], "upload_failed": up_fail}
        if status == "completed" and "downloaded to" in text:
            rel = text.split("downloaded to ")[-1].split(" |")[0].strip()
            return {"ok": True, "file": os.path.join(DOWNLOADS, rel.replace("/", os.sep)), "upload_failed": up_fail, "log": text[-300:]}
        time.sleep(10)
    return {"ok": False, "blocked": False, "errors": ["timeout"], "log": ""}
