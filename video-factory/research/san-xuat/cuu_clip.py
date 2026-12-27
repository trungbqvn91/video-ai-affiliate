"""CUU clip da tru tin dung nhung tai loi (KHONG tao lai): mo du an cua tai khoan, mo clip MOI NHAT, tai ve.
Dung: python -X utf8 cuu_clip.py <acc> <ten clip> <thu muc spN>
Sau khi cuu PHAI xem khung hinh: du an co the con clip cu."""
import json
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
acc, ten, spd = sys.argv[1], sys.argv[2], os.path.abspath(sys.argv[3])
SITE = r"D:\CLAUDE\web-playbooks\sites\google-flow"
t = next(x for x in json.load(open(os.path.join(SITE, "tai-khoan.json"), encoding="utf-8"))["tai_khoan"] if x["ho_so"] == acc)
port = str(t["cong"])
out = os.path.join(spd, "clips", ten + ".mp4")
subprocess.run(["powershell", "-NoProfile", "-File", os.path.join(SITE, "driver", "start_chrome_flow.ps1"),
                "-Profile", os.path.join(os.path.expanduser("~"), ".flow-profiles", acc), "-Port", port])
os.environ.update(FLOW_CDP_PORT=port, FLOW_PROJECT_URL=t.get("project_clip") or t["project"], FLOW_GOI="free")
sys.path.insert(0, os.path.join(SITE, "driver"))
sys.path.insert(0, r"D:\CLAUDE\video-factory\fashion-pipeline")
from playwright.sync_api import Page  # noqa: E402

Page.set_viewport_size = lambda self, *a, **k: None
from flow_lib import Flow  # noqa: E402
import make_clip as mc  # noqa: E402

f = Flow()
rc = 1
try:
    mc.fit_window(f.pg, 1284, 805)
    f.PROJECT_URL = t.get("project_clip") or t["project"]
    f.ensure_project()
    mc.dismiss_noise(f.pg)
    mc.fit_window(f.pg, 1284, 805)
    for _ in range(20):  # luoi o video ve cham
        f.scroll_top()
        tiles = f.video_tile_ids()
        if tiles:
            break
        f.pg.wait_for_timeout(1500)
    if tiles and f._click_tile(tiles[0]):
        try:
            mc.download_best(f, out)
            print("da cuu:", out)
            rc = 0
        except Exception as e:
            print("LOI tai:", type(e).__name__)
    else:
        print("khong mo duoc clip moi nhat")
finally:
    f.close()
    subprocess.run([sys.executable, "-X", "utf8", os.path.join(SITE, "driver", "dong_chrome_flow.py"), port])
sys.exit(rc)
