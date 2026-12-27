"""KHO TAI KHOAN FLOW: tu chon 1 tai khoan thuong con tin dung, khoa, tao 1 clip Veo 3.1 Lite, dong trinh duyet. (Trung duyet 30/11/2026)

Dung:  python -X utf8 kho_flow.py --start <anh> --prompt-file <loi.txt> --id <ma> --run <thu muc runs/...> [--acc acc6]
       python -X utf8 kho_flow.py --trang-thai
Luat: chi tai khoan goi 'free' (tai khoan Pro chua ho tro o day); Trung 30/11: khong dung moc 21h, dung het tin dung truoc gio reset cua tung tai khoan
(reset = 24 gio tu LAN TAO DAU; uu tien tai khoan sap reset con tin dung, roi toi tai khoan chua bat dau). Bi Flow chan 'bat thuong' thi DUNG CA LUOT,
khong doi tai khoan de lach; noi dung bi tu choi thi khong thu o tai khoan khac. Tai khoan het tin dung/bi chan nghi 24 gio.
Ma thoat: 0 dat; 2 khong con tai khoan phu hop; 3 bi chan; 4 bi tu choi; 5 da tru tien nhung chua tai duoc (CUU, khong tao lai);
7 can nguoi dung bam hop thoai (cua so Chrome duoc giu mo).
"""
import argparse
import csv
import datetime as dt
import json
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.dirname(HERE)
KHO = os.path.join(SITE, "tai-khoan.json")
SODU = os.path.join(SITE, "so-du.json")
NGAY = dt.timedelta(hours=24)
sys.path.insert(0, HERE)
from dong_chrome_flow import dang_mo, khoa_dang_giu  # noqa: E402


def doc(f, md):
    return json.load(open(f, encoding="utf-8")) if os.path.exists(f) else md


def ghi_so_du(acc, **kw):
    import time
    khoa = SODU + ".khoa"  # nhieu clip chay song song: khoa de khong mat cap nhat
    for _ in range(200):
        try:
            os.close(os.open(khoa, os.O_CREAT | os.O_EXCL))
            break
        except FileExistsError:
            if time.time() - os.path.getmtime(khoa) > 30:
                os.remove(khoa)
            time.sleep(0.1)
    try:
        _ghi_so_du(acc, **kw)
    finally:
        if os.path.exists(khoa):
            os.remove(khoa)


def _ghi_so_du(acc, **kw):
    s = doc(SODU, {})
    x = s.setdefault(acc, {})
    nay = dt.datetime.now()
    x.update(kw, luc=nay.isoformat(timespec="minutes"))
    bd = x.get("bat_dau")
    if kw.get("so_du") is not None and (not bd or nay - dt.datetime.fromisoformat(bd) >= NGAY):
        x["bat_dau"] = nay.isoformat(timespec="minutes")  # lan tao dau cua chu ky moi
    tam = SODU + ".tam"
    json.dump(s, open(tam, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tam, SODU)


def con_lai(acc):
    """(tin dung con, gio reset | None, ly do bo qua | None)"""
    x = doc(SODU, {}).get(acc) or {}
    nay = dt.datetime.now()
    if x.get("chan") and nay - dt.datetime.fromisoformat(x["luc"]) < NGAY:
        return 0, None, "bi chan trong 24 gio qua"
    bd = x.get("bat_dau")
    if not bd or nay - dt.datetime.fromisoformat(bd) >= NGAY:
        return 50, None, None
    n = x.get("so_du", 50)
    return n, dt.datetime.fromisoformat(bd) + NGAY, None if n >= int(os.environ.get("KHO_TOI_THIEU", "10")) else f"con {n} tin dung"  # 02/12: dat 7 de dung not tin dung sap het han (4 s Omni 1.1 = 7)


def dung_ngay(t):
    """Tai khoan dung duoc 50 tin dung/ngay: free, hoac Pro co "ngay": true + "project_clip" rieng (25/12 do that: 50/ngay cua Pro la RIENG tung tai khoan
    va tru TRUOC quy 1.000 chung gia dinh). Voi Pro, so-du.json chi giu phan ngay (tu dem 50 tru dan), KHONG phai so du hien tren Flow."""
    return t["goi"] == "free" or bool(t.get("ngay"))


def so_dong(so, ma):
    return [x for x in csv.DictReader(open(so, encoding="utf-8")) if x["viec"] == ma] if os.path.exists(so) else []


def drv(ten, *args, **kw):
    return subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, ten), *args], **kw).returncode


def main():
    ap = argparse.ArgumentParser()
    for t in ("--start", "--prompt-file", "--id", "--run", "--acc"):
        ap.add_argument(t)
    ap.add_argument("--trang-thai", action="store_true")
    ap.add_argument("--model", choices=["lite", "omni"], default="lite")  # omni = Omni 1.2 Flash 720p 8 s, 24 tin dung
    a = ap.parse_args()
    ds = doc(KHO, {})["tai_khoan"]
    if a.trang_thai:
        tong = 0
        for t in ds:
            if not dung_ngay(t):
                continue
            n, r, ly = con_lai(t["ho_so"])
            tong += n
            print(t["ho_so"], t["cong"], t["ten"], "| du an:", "co" if t.get("project") else "chua", "| con", n,
                  "| reset", r.strftime("%d/%m %H:%M") if r else "chua bat dau", "|", ly or "")
        print("TONG", tong, "tin dung")
        return 0
    if not (a.start and a.prompt_file and a.id and a.run):
        ap.error("can --start --prompt-file --id --run")
    start, run = os.path.abspath(a.start), os.path.abspath(a.run)
    if os.path.exists(os.path.join(run, "clips", a.id + ".mp4")):
        print("da co clip", a.id)
        return 0
    prompt = open(a.prompt_file, encoding="utf-8-sig").read().strip()
    ds = sorted(ds, key=lambda t: con_lai(t["ho_so"])[1] or dt.datetime.max)
    for t in ds:
        acc, port = t["ho_so"], t["cong"]
        if not dung_ngay(t) or (a.acc and acc != a.acc):
            continue
        ly = con_lai(acc)[2] or khoa_dang_giu(port)
        giay = int(os.environ.get("OMNI_GIAY", "8"))
        if os.environ.get("OMNI_MODEL", "Omni 1.1 Flash") == "Omni 1.1 Flash":
            can = {4: 7, 6: 10, 8: 12, 10: 15}.get(giay, 15)  # do 01/12: 4 s = 7, 8 s = 12 (6 va 10 s uoc luong du)
        else:
            can = 3 * giay  # Omni 1.2 720p: 3 tin dung/giay
        if not ly and a.model == "omni" and con_lai(acc)[0] < can:
            ly = f"khong du {can} tin dung cho omni"
        if ly:
            print(acc, "bo qua:", ly)
            continue
        if port not in dang_mo():
            prof = os.path.join(os.path.expanduser("~"), ".flow-profiles", acc)
            subprocess.run(["powershell", "-NoProfile", "-File", os.path.join(HERE, "start_chrome_flow.ps1"),
                            "-Profile", prof, "-Port", str(port)])
        giu_mo = False
        try:
            if not t.get("project"):
                drv("mo_du_an.py", acc, timeout=180)
                t = next(x for x in doc(KHO, {})["tai_khoan"] if x["ho_so"] == acc)
                if not t.get("project"):
                    print(acc, "CHUA tao duoc du an (co the can nguoi dung bam dieu khoan) -> giu cua so mo")
                    giu_mo = True
                    return 7
            print(f"== dung {acc} ({t['ten']})", flush=True)
            env = dict(os.environ, FLOW_CDP_PORT=str(port), FLOW_PROJECT_URL=t.get("project_clip") or t["project"], FLOW_GOI="free", PYTHONUTF8="1")
            truoc, con_ngay = len(so_dong(os.path.join(run, "so-tin-dung-free.csv"), a.id)), con_lai(acc)[0]
            rc = drv("make_clip_omni.py" if a.model == "omni" else "make_clip_lite.py", "--start", start, "--prompt", prompt, "--id", a.id, "--run", run,
                     "--project-url", t.get("project_clip") or t["project"], "--max-cost", "24" if a.model == "omni" else "10", env=env, timeout=900)
            so = os.path.join(run, "so-tin-dung-free.csv")
            r = so_dong(so, a.id)
            if t["goi"] == "free" and r:
                ghi_so_du(acc, so_du=int(r[-1]["so_du_sau"]), chan=False)
            elif t["goi"] != "free" and len(r) > truoc:
                ghi_so_du(acc, so_du=con_ngay - int(r[-1]["tin_dung"]), chan=False)
            elif t["goi"] != "free" and rc == 5:  # da bam ma chua ro: coi nhu da tru, de khong lan sang quy chung
                ghi_so_du(acc, so_du=con_ngay - can)
            if rc == 6:
                if a.model == "lite":
                    ghi_so_du(acc, so_du=0)
                continue
            if rc == 3:
                ghi_so_du(acc, chan=True)
                print(acc, "BI CHAN -> DUNG ca luot, khong doi tai khoan")
                return 3
            giu_mo = rc == 7
            return rc
        finally:
            if not giu_mo and not os.environ.get("KHO_GIU_MO"):  # 25/12: dieu_phoi_clip giu Chrome mo giua cac clip, tu dong khi xong
                drv("dong_chrome_flow.py", str(port))
    print("khong con tai khoan phu hop")
    return 2


if __name__ == "__main__":
    sys.exit(main())
