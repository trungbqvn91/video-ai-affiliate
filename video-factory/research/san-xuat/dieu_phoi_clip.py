"""DIEU PHOI CLIP (18/12/2026): tu lay tai khoan free con tin dung, chay song song, tu cuu clip da tru tien.
Dung: python -X utf8 dieu_phoi_clip.py <run>[,<run2>,...] [--song-song 4] [--thu] [sp1:A sp2:C ...]
  Nhieu run (dau phay) = MOT hang chung, tai khoan nao ranh lam viec do (25/12). Neu viec cu the thi chi 1 run.
  Khong neu viec = moi anh neo da qua chot (spN/neo/_nguon.json) ma chua co clip.  --thu = chi in phan viec, khong tao.
Luat giu nguyen: Flow chan 'bat thuong' (ma 3) thi DUNG CA LUOT; bi tu choi (ma 4) khong thu tai khoan khac;
da tru tin dung thi CUU, khong tao lai. Moi tai khoan moi luc chi 1 clip, nghi 10-20 giay giua cac clip.
Ma thoat: 0 du clip; 1 con thieu; 3 bi chan."""
import argparse
import csv
import json
import os
import queue
import random
import re
import subprocess
import sys
import threading
import time

sys.stdout.reconfigure(encoding="utf-8")
H = os.path.dirname(os.path.abspath(__file__))
DRV = r"D:\CLAUDE\web-playbooks\sites\google-flow\driver"
sys.path.insert(0, DRV)
import kho_flow  # noqa: E402
SO_LENH = r"D:\CLAUDE\video-factory\fashion-pipeline\so_lenh.py"
sys.path.insert(0, os.path.dirname(SO_LENH))
import so_lenh  # noqa: E402

CAN = 12  # Omni 1.2 Flash 720p 4 s
env = dict(os.environ, OMNI_MODEL="Omni 1.2 Flash", OMNI_GIAY="4", PYTHONIOENCODING="utf-8", KHO_GIU_MO="1")

ap = argparse.ArgumentParser()
ap.add_argument("run")
ap.add_argument("viec", nargs="*")
ap.add_argument("--song-song", type=int, default=4)
ap.add_argument("--thu", action="store_true")
a = ap.parse_args()
RUNS = [os.path.abspath(r) for r in a.run.split(",") if r]
if a.viec and len(RUNS) > 1:
    sys.exit("neu viec cu the thi chi truyen 1 run")


def nguon(sp):  # sp = duong dan day du <run>/spN
    p = os.path.join(sp, "neo", "_nguon.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


def co_clip(sp, ten):
    return os.path.exists(os.path.join(sp, "clips", ten + ".mp4"))


def so_dong_tru(sp, ten):  # so lan da tru tien cho clip nay (dong cu cua lan truoc khong tinh)
    p = os.path.join(sp, "so-tin-dung-free.csv")
    return sum(r["viec"] == ten for r in csv.DictReader(open(p, encoding="utf-8"))) if os.path.exists(p) else 0


def nhan(sp, ten):
    r, s = os.path.split(sp)
    return f"{s}:{ten}" if len(RUNS) == 1 else f"{os.path.basename(r)}/{s}:{ten}"


if a.viec:
    viec = [(os.path.join(RUNS[0], v.split(":")[0]), v.split(":")[1]) for v in a.viec]
    xau = [nhan(s, t) for s, t in viec if nguon(s).get(t, {}).get("muc") in (None, "FAIL")]
    if xau:
        sys.exit("anh neo chua qua chot kiem: " + " ".join(xau))
else:
    viec = [(s, t) for R in RUNS for s in (os.path.join(R, x) for x in sorted(os.listdir(R))) if os.path.isdir(os.path.join(s, "neo"))
            for t, v in sorted(nguon(s).items()) if v.get("muc") != "FAIL"]
if not a.thu and so_lenh.tim(RUNS):  # lan truoc bi tat giua chung: lay lai clip da bam, khong tao trung
    subprocess.run([sys.executable, "-X", "utf8", SO_LENH, *RUNS])
viec = [v for v in viec if not co_clip(*v)]
TREO = [v for v in viec if so_lenh.do_dang(*v)]
viec = [v for v in viec if v not in TREO]
if TREO:
    print("BO QUA, lenh do dang chua ro:", " ".join(nhan(*v) for v in TREO), flush=True)
tks = [t for t in kho_flow.doc(kho_flow.KHO, {})["tai_khoan"] if kho_flow.dung_ngay(t) and t.get("project")]
if any(t["goi"] != "free" for t in tks):  # Chrome Pro dang mo = co viec khac (tao anh) dang dung -> tranh
    mo = kho_flow.dang_mo()
    tks = [t for t in tks if t["goi"] == "free" or t["cong"] not in mo]
# tai khoan sap reset con tin dung truoc, roi toi tai khoan chua bat dau
tks = sorted((t for t in tks if not kho_flow.con_lai(t["ho_so"])[2] and kho_flow.con_lai(t["ho_so"])[0] >= CAN),
             key=lambda t: (kho_flow.con_lai(t["ho_so"])[1] is None, str(kho_flow.con_lai(t["ho_so"])[1])))
suc = sum(kho_flow.con_lai(t["ho_so"])[0] // CAN for t in tks)
print(f"{len(viec)} clip can tao | {len(tks)} tai khoan con tin dung (~{suc} clip)", flush=True)
if a.thu or not viec:
    for v in viec:
        print("  ", nhan(*v))
    sys.exit(0)

q = queue.Queue()
for v in viec:
    q.put((v, 0))
kho_tk = queue.Queue()
for t in tks:
    kho_tk.put(t["ho_so"])
dung = threading.Event()  # Flow chan -> dung ca luot
loi = {}
da_dung = set()  # tai khoan da mo Chrome -> dong het khi xong


def lenh(args, timeout):
    try:
        p = subprocess.run([sys.executable, "-X", "utf8", *args], env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except subprocess.TimeoutExpired:
        return 1, "qua gio"


def tho(so):
    time.sleep(so * 7)  # khong gui don cung mot luc
    acc = None
    while not dung.is_set():
        try:
            (sp, ten), lan = q.get(timeout=5)
        except queue.Empty:
            return
        if acc is None or kho_flow.con_lai(acc)[0] < CAN:
            try:
                acc = kho_tk.get_nowait()
            except queue.Empty:
                q.put(((sp, ten), lan))  # tra viec cho luong con tai khoan; truoc day luong nay rut sach hang (19/12)
                return
        d, ma_viec = sp, nhan(sp, ten)
        da_dung.add(acc)
        t0 = time.time()
        truoc = so_dong_tru(sp, ten)
        rc, ra = lenh([os.path.join(DRV, "kho_flow.py"), "--model", "omni", "--acc", acc, "--id", ten, "--run", d,
                       "--start", os.path.join(d, "neo", ten + ".png"),
                       "--prompt-file", os.path.join(d, "prompts", ten + ".txt")], 1200)
        print(time.strftime("%H:%M:%S"), ma_viec, acc, "ma", rc, f"{time.time() - t0:.0f} s", flush=True)
        if not co_clip(sp, ten) and so_lenh.do_dang(d, ten):  # da bam Tao: tim dung clip theo ma
            r2, ra2 = lenh([SO_LENH, d], 900)
            print("  cuu theo ma", ma_viec, "ma", r2, flush=True)
        if co_clip(sp, ten):
            pass
        elif so_lenh.do_dang(d, ten):
            loi[ma_viec] = f"DA BAM tren {acc}, chua ro ket qua (khong tao lai)"
        elif rc == 3:
            dung.set()
            loi[ma_viec] = "Flow chan bat thuong"
        elif rc == 4:
            loi[ma_viec] = "bi tu choi: viet lai loi lenh"
        elif rc == 5 or so_dong_tru(sp, ten) > truoc:
            for _ in range(2):
                r2, ra2 = lenh([os.path.join(H, "cuu_clip.py"), acc, ten, d], 600)
                if r2 == 0:
                    break
                time.sleep(30)
            print("  cuu", ma_viec, "ma", r2, flush=True)
            if r2:
                loi[ma_viec] = f"DA TRU tin dung tren {acc}, cuu chua duoc (khong tao lai)"
        else:
            print("  ", ra[-200:], flush=True)
            m = re.search(r"tài khoản còn (\d+) tín dụng", ra)
            if m:
                # 23/12: so ghi sai (acc16/17 so ghi 50, that con 2) -> ghi so du that, doi tai khoan, KHONG tinh la 1 lan loi clip
                kho_flow.ghi_so_du(acc, so_du=int(m.group(1)))
                acc = None
                q.put(((sp, ten), lan))
                continue
            acc = None  # tai khoan nay co van de: bo, thu tai khoan khac
            if lan < 2:
                q.put(((sp, ten), lan + 1))
            else:
                loi[ma_viec] = f"loi {lan + 1} lan"
        time.sleep(random.uniform(10, 20))


def ram_trong_mb():
    import ctypes

    class M(ctypes.Structure):
        _fields_ = [("dai", ctypes.c_ulong), ("tai", ctypes.c_ulong)] + [(x, ctypes.c_ulonglong) for x in "tong trong pt pd vt vd ve".split()]
    m = M()
    m.dai = ctypes.sizeof(M)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.trong // 2**20


# 25/12: 3 tai khoan + quet video chi con ~1 GB trong -> moi Chrome tinh 700 MB, thieu RAM thi chay it luong hon
so_luong = max(1, min(a.song_song, ram_trong_mb() // 700))
print(f"chay {so_luong} luong (RAM trong {ram_trong_mb()} MB)", flush=True)
ts = [threading.Thread(target=tho, args=(i,)) for i in range(so_luong)]
for t in ts:
    t.start()
for t in ts:
    t.join()
cong = {t["ho_so"]: t["cong"] for t in tks}
if da_dung:  # dong_chrome_flow tu choi cong dang co tien trinh khac giu khoa
    lenh([os.path.join(DRV, "dong_chrome_flow.py"), *(str(cong[x]) for x in sorted(da_dung))], 300)
thieu = [nhan(s, t) for s, t in viec if not co_clip(s, t)]
print(f"XONG {len(viec) - len(thieu)}/{len(viec)} clip", flush=True)
for v in thieu:
    print("  thieu", v, "-", loi.get(v, "chua chay"))
sys.exit(3 if dung.is_set() else (1 if thieu else 0))
