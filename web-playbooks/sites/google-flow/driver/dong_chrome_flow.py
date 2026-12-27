"""Dong SACH Chrome cua ho so Flow (Trung cho phep 30/11/2026, tranh mo qua nhieu cua so).

Dung:  python -X utf8 dong_chrome_flow.py                 # chi liet ke
       python -X utf8 dong_chrome_flow.py 9334 9336       # dong cac cong neu ro

Chot an toan: chi cong 9333-9399 (tru 9340 la Muse); tien trinh phai dung ho so duoi ~/.flow-profiles*
(khong dong Chrome thuong cua nguoi dung, khong dong ho so TikTok); tai khoan dang giu khoa (tien trinh con song) thi TU CHOI.
Dong bang lenh Browser.close qua CDP, khong dung taskkill.
"""
import json
import os
import re
import subprocess
import sys

from playwright.sync_api import sync_playwright

VF = r"D:\CLAUDE\video-factory"
CAM = {9340}


def dang_mo():
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object { $_.CommandLine -match 'remote-debugging-port' "
          "-and $_.CommandLine -notmatch '--type=' } | ForEach-Object { $_.CommandLine }")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, errors="replace").stdout
    kq = {}
    for line in out.splitlines():
        p = re.search(r"--remote-debugging-port=(\d+)", line)
        d = re.search(r"--user-data-dir=\"?(.+?)\"?(?= --|\"? https?:|$)", line)
        if p and d:
            kq[int(p.group(1))] = d.group(1).strip().strip('"')
    return kq


def khoa_dang_giu(port):
    f = os.path.join(VF, ".flow.lock" if port == 9333 else f".flow-{port}.lock")
    if not os.path.exists(f):
        return None
    try:
        pid = int(open(f).read().split()[0])
    except Exception:
        return f"khoa khong doc duoc: {f}"
    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
    return f"tien trinh {pid} dang dung" if str(pid) in out else None


def main():
    mo = dang_mo()
    if len(sys.argv) == 1:
        for p, d in sorted(mo.items()):
            print(p, d, "|", khoa_dang_giu(p) or "ranh")
        return 0
    goc = os.path.normcase(os.path.join(os.path.expanduser("~"), ".flow-profiles"))
    loi = 0
    with sync_playwright() as pw:
        for port in map(int, sys.argv[1:]):
            d = mo.get(port)
            ly_do = None
            if port in CAM or not 9333 <= port <= 9399:
                ly_do = "cong ngoai pham vi cho phep"
            elif d is None:
                ly_do = "khong co Chrome o cong nay"
            elif not os.path.normcase(d).startswith(goc):
                ly_do = f"khong phai ho so Flow: {d}"
            else:
                ly_do = khoa_dang_giu(port)
            if ly_do:
                print(port, "KHONG DONG:", ly_do)
                loi = 1
                continue
            b = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=30000)
            b.new_browser_cdp_session().send("Browser.close")
            print(port, "da dong", d)
    return loi


if __name__ == "__main__":
    sys.exit(main())
