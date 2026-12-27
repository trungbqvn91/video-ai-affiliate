"""Doi tai khoan TikTok dang mo tren Poco (khong dang gi). Dung: python -X utf8 doi_tk.py <tai_khoan> [...]"""
import sys

import uiautomator2 as u2

import tk_tiktok

sys.stdout.reconfigure(encoding="utf-8")
d = u2.connect()
d.app_start(tk_tiktok.PKG, stop=True)
import time
time.sleep(10)
loi = 0
for tk in sys.argv[1:]:
    dat, ghi_chu = tk_tiktok.chuyen(d, tk.lstrip("@"))
    print(tk, "OK" if dat else "LOI", ghi_chu, flush=True)
    loi += not dat
sys.exit(2 if loi else 0)
