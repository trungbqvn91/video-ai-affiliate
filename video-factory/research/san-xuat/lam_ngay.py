"""CHAY CA NGAY (18/12/2026). Thu muc run co: ngay.json {"sp1":"<product_id>",...}, spN/exp/specs.json, spN/ref, spN/prompts,
<product_id>/listing, to_anh.py, kich.py, giong.py, ghep.py, captions.py.

  python -X utf8 lam_ngay.py <run> anh      tao anh (moi SP mot du an TRONG, khong lan anh cu) + chot kiem + to anh
  python -X utf8 lam_ngay.py <run> chon sp1:A4,B2,C2,D2,E3 sp2:...   chon anh neo + cat bieu tuong
  python -X utf8 lam_ngay.py <run> clip     dieu phoi tai khoan free (song song, tu cuu)
  python -X utf8 lam_ngay.py <run> video    giong + ghep + caption + to soi spN_soi.jpg
  python -X utf8 lam_ngay.py <run> kiem     chot truoc khi dang
Khong tu dang: dang qua research/da-kenh-affiliate/dien-thoai/hang_doi.py sau khi xem."""
import json
import os
import subprocess
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
H = os.path.dirname(os.path.abspath(__file__))
VF = os.path.dirname(os.path.dirname(H))
KBW = os.path.join(VF, "research", "kich-ban-win")
GATE_PY = r"D:\CLAUDE\web-playbooks\tools\clip-gate\.venv\Scripts\python.exe"
PRO_PORT = os.environ.get("FLOW_PRO_PORT", "9333")
CAT = "crop=trunc(iw*634/720/2)*2:trunc(ih*1126/1280/2)*2:trunc(iw*43/720):0,scale=720:1280"

RUN, buoc, them = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3:]
SP = json.load(open(os.path.join(RUN, "ngay.json"), encoding="utf-8"))


def chay(args, py=sys.executable, **kw):
    return subprocess.run([py, "-X", "utf8", *args], **kw).returncode


def dong_tab(url):
    """Dong tab cua du an vua xong (18/12: 9 SP de lai 12 tab, Trung nhac)."""
    goc = f"http://127.0.0.1:{PRO_PORT}/json"
    tabs = json.load(urllib.request.urlopen(goc))
    if not any(t["type"] == "page" and t["url"] == "about:blank" for t in tabs):  # 18/12: dong tab cuoi cung thi Chrome thoat, SP sau ECONNREFUSED
        urllib.request.urlopen(urllib.request.Request(goc + "/new?about:blank", method="PUT"))
    for t in tabs:
        if t["type"] == "page" and t["url"].split("?")[0] == url:
            urllib.request.urlopen(goc + "/close/" + t["id"])


def du_an_trong():
    """Du an moi tren tai khoan Pro: khong co anh cu de cong cu tai nhat nham (loi 18/12)."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctx = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PRO_PORT}", timeout=30000).contexts[0]
        pg = ctx.new_page()
        pg.set_viewport_size({"width": 1284, "height": 805})
        pg.goto("https://flow.google.com/", timeout=60000)
        pg.wait_for_timeout(7000)
        b = pg.locator(".cdk-overlay-container").get_by_text("Skip", exact=True)
        if pg.locator(".walkthrough-text").count() and b.count():
            b.first.click()
            pg.wait_for_timeout(1500)
        if not pg.get_by_text("Dự án mới", exact=False).count():
            pg.get_by_text("Dự án", exact=True).first.click()
            pg.wait_for_timeout(3000)
        pg.get_by_text("Dự án mới", exact=False).first.click()
        pg.wait_for_url("**/project/**", timeout=60000)
        url = pg.url.split("?")[0]
        pg.close()
        return url


if buoc == "anh":
    if PRO_PORT == "9333":  # dung tai khoan khac thi khong mo acc1 (ton RAM; 9333 con bi app Dieu-hanh giu, 24/12)
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        r"D:\CLAUDE\web-playbooks\sites\google-flow\driver\start_chrome_flow.ps1"])
    hong = []
    for sp, pid in SP.items():
        if them and sp not in them:  # anh sp1 sp2: chi lam lai SP neu ten
            continue
        d = os.path.join(RUN, sp)
        specs = json.load(open(os.path.join(d, "exp", "specs.json"), encoding="utf-8"))
        if any(not os.path.exists(os.path.join(d, "exp", s["name"] + "1.png")) for s in specs):
            url = du_an_trong()
            print("==", sp, "du an anh:", url, flush=True)
            env = dict(os.environ, VF_R=d, FLOW_CDP_PORT=PRO_PORT, FLOW_PROJECT_URL=url)
            if chay([os.path.join(VF, "exp_images.py")], env=env, cwd=VF):
                hong.append(sp + " tao anh")
                dong_tab(url)
                continue
            dong_tab(url)
        if chay([os.path.join(KBW, "kiem_anh.py"), d, "--listing", os.path.join(RUN, pid, "listing"), "--ai"], py=GATE_PY):
            hong.append(sp + " chot anh")
        chay([os.path.join(RUN, "to_anh.py"), sp])
    chay([r"D:\CLAUDE\web-playbooks\sites\google-flow\driver\dong_chrome_flow.py", PRO_PORT])  # xong anh thi tat trinh duyet
    print("LOI:", ", ".join(hong) if hong else "khong")
    sys.exit(1 if hong else 0)
elif buoc == "chon":
    for x in them:
        sp, ds = x.split(":")
        ds = ds.split(",")
        if chay([os.path.join(RUN, "to_anh.py"), sp, *ds]):
            sys.exit(f"{sp}: chon that bai")
        for u in ds:  # cat bieu tuong Gemini
            p = os.path.join(RUN, sp, "neo", u[:-1] + ".png")
            t = p[:-4] + "_t.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", p, "-vf", CAT, t], check=True)
            os.replace(t, p)
elif buoc == "clip":
    sys.exit(chay([os.path.join(H, "dieu_phoi_clip.py"), RUN, *them]))
elif buoc == "video":
    for s in ("captions.py", "giong.py", "ghep.py"):
        if (s != "captions.py" or os.path.exists(os.path.join(RUN, s))) and chay([os.path.join(RUN, s)], cwd=RUN):  # tao_run da ghi caption san (26/12)
            sys.exit(s + " loi")
    for sp in SP:
        hang = []
        for k in "ABC":
            v = os.path.join(RUN, sp, f"v{k}-ghep-a.mp4")
            if os.path.exists(v):
                o = os.path.join(RUN, f"{sp}_v{k}_s.jpg")
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", v, "-vf", "fps=1,scale=180:320,tile=8x2",
                                "-frames:v", "1", o], check=True)
                hang += ["-i", o]
        if len(hang) == 6:
            subprocess.run(["ffmpeg", "-v", "error", "-y", *hang, "-filter_complex", "vstack=inputs=3",
                            os.path.join(RUN, sp + "_soi.jpg")], check=True)
        print("to soi", sp, len(hang) // 2, "video")
elif buoc == "kiem":
    sys.exit(chay([os.path.join(KBW, "kiem_truoc_dang.py"), RUN, *them]))
else:
    sys.exit(__doc__)
