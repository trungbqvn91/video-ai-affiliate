"""CHOT CUOI TRUOC KHI DANG (17/12/2026): kiem_loi (loi+caption) + kiem_video (Gemini xem/nghe thanh pham).
Dung: python -X utf8 kiem_truoc_dang.py <thu muc run> [--sp sp1 sp2] [--can-kich-thuoc sp3] [--bo-video]
Ra bang tom tat; ma thoat 4 neu co loi that. Gemini khong bat het loi hinh -> van phai xem khung hinh.
"""
import argparse
import glob
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

sys.stdout.reconfigure(encoding="utf-8")
H = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("run")
ap.add_argument("--sp", nargs="*")
ap.add_argument("--can-kich-thuoc", nargs="*", default=[])
ap.add_argument("--bo-video", action="store_true")
a = ap.parse_args()

xau = 0
cmd = [sys.executable, "-X", "utf8", os.path.join(H, "kiem_loi.py"), a.run, "--can-kich-thuoc", *a.can_kich_thuoc]
p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
print(p.stdout.strip())
xau += p.returncode == 4

# 25/12: canh quay bi chieu lai trong cung video (kenh1 bi phat 23/12)
from xep_canh import do_lap  # noqa: E402
for f in sorted(glob.glob(os.path.join(a.run, "sp*", "cfg?.json"))):
    sp = os.path.basename(os.path.dirname(f))
    if not a.sp or sp in a.sp:
        g = do_lap(json.load(open(f, encoding="utf-8"))["cuts"])
        if g > 0.3:
            print(f"[LOI] {sp}/v{f[-6]}: canh quay bi LAP {g} giay -> chay lai ghep.py (xep_canh.py)")
            xau += 1

if not a.bo_video:
    ds = [v for v in sorted(glob.glob(os.path.join(a.run, "sp*", "v?-ghep-a.mp4")))
          if not a.sp or os.path.basename(os.path.dirname(v)) in a.sp]
    if not ds:  # 18/12: tung bao SACH khi khong kiem video nao (sai duong dan / sai kieu --sp)
        print("LOI: khong co video nao khop de kiem - kiem lai thu muc va --sp (cach nhau bang dau cach)")
        sys.exit(4)

    def goi(v):
        kj = v + ".kiem.json"
        if not os.path.exists(kj) or os.path.getmtime(kj) < os.path.getmtime(v):
            try:
                subprocess.run([sys.executable, "-X", "utf8", os.path.join(H, "kiem_video.py"), v] + (["--model", os.environ["KIEM_MODEL"]] if os.environ.get("KIEM_MODEL") else []), capture_output=True, timeout=600)
            except subprocess.TimeoutExpired:
                pass

    with ThreadPoolExecutor(3) as ex:
        list(ex.map(goi, ds))
    for v in ds:
        sp = os.path.basename(os.path.dirname(v))
        kj = v + ".kiem.json"
        if os.path.exists(kj) and os.path.getmtime(kj) < os.path.getmtime(v):
            os.remove(kj)  # ket qua cua ban video cu: khong dung
        try:
            d = json.load(open(kj, encoding="utf-8"))
        except Exception:
            print(f"[LOI] {sp}/{os.path.basename(v)}: CHUA KIEM (khong co ket qua Gemini)")
            xau += 1
            continue
        van = []
        for k in ("cho_doc_sai", "logo_bao_bi_bi_ve_sai", "tay_ngon_bat_thuong", "vat_the_xuat_hien_bien_mat_vo_ly", "tieng_bup_hoac_cat_cut", "can_sua"):
            if d.get(k):
                van.append(f"{k}={d[k]}")
        if d.get("bieu_tuong_ngoi_sao_goc_phai_duoi"):
            van.append("con bieu tuong sao Gemini")
        if d.get("co_giong_la_ngoai_loi_doc"):
            van.append("co giong la ngoai loi doc")
        if d.get("tong_the_dang_duoc") is False:
            van.append("Gemini: KHONG dang duoc")
        muc = "LOI" if van else "OK "
        xau += bool(van)
        print(f"[{muc}] {sp}/{os.path.basename(v)} hook={d.get('hook_2_giay_dau_1_10')} giong={d.get('giong_tu_nhien_1_10')} " + "; ".join(van))
print("\nTONG:", "CO LOI - xem lai truoc khi dang" if xau else "SACH")
sys.exit(4 if xau else 0)

