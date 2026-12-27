"""THU LAI san pham cua cac viec 'tam-giu' tren dien thoai (18/12/2026, Trung: luc nao thay SP thi dang luon).
Moi ID duoc tim tren CA HAI tai khoan (de biet loi do tai khoan hay do san pham). Tai khoan DICH cua viec thay SP
-> viec ve 'cho' de hang_doi.py chuan-bi dang tiep. Khong them SP, khong dang gi. Chay: python -X utf8 thu_sp_giu.py"""
import json
import os
import subprocess
import sys
import time

import uiautomator2 as u2

import an_toan

sys.stdout.reconfigure(encoding="utf-8")
H = os.path.dirname(os.path.abspath(__file__))
F = os.path.join(H, "hang_doi.json")
TT = os.path.join(H, "tiktok", "dang_tiktok_dt.py")
ANH = os.path.join(H, "hang-doi-anh", "thu-sp")
TAI_KHOAN = ("kenh_chinh1", "kenh_chinh2")

ds = json.load(open(F, encoding="utf-8"))
giu = [j for j in ds if j["tt"] == "tam-giu" and j["nen"] == "tiktok"]
if not giu and len(sys.argv) < 2:
    sys.exit("khong co viec tam-giu")
ids = sys.argv[1:] or sorted({j["pid"] for j in giu})  # truyen ID = thu SP truoc khi lam anh (chi kenh_chinh1)
if sys.argv[1:]:
    TAI_KHOAN = tuple(os.environ.get("TK", "kenh_chinh1").split(","))  # 20/12: thu nhieu kenh
    giu = [next(j for j in ds if j["nen"] == "tiktok")]
d = u2.connect()
kq = {}


def chay(*a):
    r = subprocess.run([sys.executable, "-X", "utf8", TT, *a], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    print((r.stdout or "").strip().splitlines()[-1:], flush=True)
    return r.returncode


for tk in TAI_KHOAN:
    anh = os.path.join(ANH, tk)
    mau = giu[0]  # video + caption bat ky chi de toi duoc o tim san pham, KHONG dang
    if chay("chuan-bi", "--video", mau["video"], "--caption", mau["caption"], "--san-pham", ids[0], "--tai-khoan", tk, "--anh", anh):
        print(tk, "khong toi duoc o tim san pham")
        continue
    if chay("gan-sp", "--anh", anh, "--ten-hien-thi", "thu", "--link-pid", ids[0], "--san-pham", ids[0]) != 5:
        print(tk, "gan-sp khong dung o buoc xem anh")
        continue
    for pid in ids:
        e = d(className="android.widget.EditText")
        e.click()
        time.sleep(1)
        d.send_keys(pid, clear=True)
        time.sleep(1)
        d.press("enter")
        time.sleep(12)
        d.screenshot(os.path.join(anh, pid + ".png"))
        # man ket qua la web nhung, khong doc duoc chu -> thay SP khi co nut 'Them' mau do o cot phai
        im = d.screenshot().convert("RGB")
        do = sum(an_toan.mau_do(im.getpixel((x, y))) for x in range(780, 1000, 20) for y in range(380, 1100, 10))
        kq[(tk, pid)] = "THAY" if do > 40 else "KHONG THAY"
        print(tk, pid, kq[(tk, pid)], os.path.join(anh, pid + ".png"), flush=True)
for j in ([] if sys.argv[1:] else giu):
    if kq.get((j["tk"], j["pid"])) == "THAY":
        j["tt"], j["ghi"] = "cho", "thay lai SP " + time.strftime("%H:%M")
        print("ve hang cho: #", j["id"])
json.dump(ds, open(F, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump({f"{t} {p}": v for (t, p), v in kq.items()}, open(os.path.join(ANH, "ket-qua.json"), "w", encoding="utf-8"), indent=1)
