"""Tao anh KHUNG DAU/CUOI (Nano Banana, mien phi) tu anh san pham that, de lam khung neo cho video Flow che do 'Khung hinh'.
Dung: python -X utf8 run_son_img.py ... (xem cuoi). Moi anh 4 ung vien -> thu muc exp/."""
import os as _os  # 29/11/2026: phien Review my pham dung ho so acc2 (cong 9334), xem HO-SO-CHROME.md
_os.environ.setdefault("FLOW_CDP_PORT", "9334")
_os.environ.setdefault("FLOW_PROJECT_URL", "https://flow.google.com/project/MA-DU-AN-CUA-BAN")

import sys, os, json
sys.path.insert(0, r"D:\CLAUDE\web-playbooks\sites\google-flow\driver"); sys.path.insert(0, r"D:\CLAUDE\video-factory\fashion-pipeline")
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import Page
Page.set_viewport_size = lambda self, *a, **k: None
from flow_lib import Flow
import make_clip as mc
R = os.environ.get("VF_R", r"D:\CLAUDE\video-factory\runs\beskin-so-sanh"); E = os.path.join(R, "exp"); os.makedirs(E, exist_ok=True)
def _open_settings(self):
    for _ in range(30):  # trang moi mo chua ve xong chip thiet lap
        try:
            el = self.chip()
            break
        except RuntimeError:
            self.pg.wait_for_timeout(1000)
    else:
        el = self.chip()
    try: el.click(timeout=4000)
    except Exception: el.evaluate("e => e.click()")
    self.pg.wait_for_timeout(900)
Flow.open_settings = _open_settings
SPECS = json.load(open(os.path.join(E, "specs.json"), encoding="utf-8"))
only = sys.argv[1:] 
import re
def _srcs(self):
    L=self.pg.evaluate("() => [...document.querySelectorAll('img')].filter(i=>i.currentSrc.includes('/asb/') && i.getBoundingClientRect().left>180 && i.naturalWidth>=200).map(i=>i.currentSrc)")
    return [re.sub(r'=s[0-9a-z-]+$','',u) for u in L]
def _dl(self, srcs, out_prefix):
    paths=[]
    for i,u in enumerate(srcs,1):
        for lan in range(3):
            try:
                data=self.ctx.request.get(u+'=s0', timeout=90000).body(); break
            except Exception as e:  # KHONG in loi goc: nhat ky cua Playwright co cookie dang nhap
                data=None; print("tai anh loi lan", lan+1, type(e).__name__, flush=True)
        if data is None: raise RuntimeError(f"khong tai duoc anh {i}")
        p=f"{out_prefix}{i}.png"; open(p,'wb').write(data); paths.append(p)
    return paths
Flow.image_srcs=_srcs; Flow.download_images=_dl
f = Flow()
try:
    for s in SPECS:
        if only and s["name"] not in only: continue
        if os.path.exists(os.path.join(E, s["name"] + "1.png")): print("co san", s["name"]); continue
        f.ensure_project(); mc.fit_window(f.pg, 1284, 805); mc.dismiss_noise(f.pg); mc.fit_window(f.pg, 1284, 805)
        f.set_kind("Hình ảnh"); f.set_count(4)
        for r in s["refs"]: f.attach_ref(os.path.join(R, r))
        f.type_prompt(s["prompt"])
        before = set(f.image_srcs()); f.generate(expect_cost=0)
        new = f.wait_images(before, 4, timeout=240)
        files = f.download_images(new, os.path.join(E, s["name"]))
        print(s["name"], files)
finally:
    f.close()
