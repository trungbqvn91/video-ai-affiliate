"""KIEM LOI/CAPTION TRUOC KHI DANG (17/12/2026) - bat cac loi tung bi phat hoac Trung nhac.
Dung: python -X utf8 kiem_loi.py <thu muc run co kich.py + spN/dang/capK.txt> [--do-gia-dung spN spM ...]
   --can-kich-thuoc spN ...  : SP do gia dung/noi that/do choi -> bat buoc co kich thuoc DxRxC trong caption
Doc: kich.py (bien V = {(sp,k): (the, [(loi, chu, canh)...])}) va spN/dang/cap?.txt. Ma thoat 0 sach, 4 co loi.
"""
import argparse
import glob
import importlib.util
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

# (ten, regex, muc) - muc LOI = chan dang, CANH = xem lai
LUAT = [
    ("gia chinh xac", r"\d[\d.,]*\s*(k\b|nghìn|ngàn|đồng|vnđ|vnd|đ\b|₫)|giá\s*(chỉ|còn|rẻ)\s*\d", "LOI"),
    ("so 1 / tot nhat / re nhat", r"số\s*1|số\s*một|tốt nhất|rẻ nhất|đỉnh nhất|nhất thị trường|hàng đầu|duy nhất", "LOI"),
    ("shop ghi / theo shop", r"shop\s*ghi|theo\s*shop|shop\s*nói|nhà\s*bán\s*ghi", "LOI"),
    ("cam ket y te / chua benh", r"chữa|trị\s|điều trị|khỏi\s*hẳn|cam kết|đảm bảo\s*(hiệu|khỏi)|100%", "LOI"),
    ("nhac nhan AI", r"(?-i:\bAI\b)|trí tuệ nhân tạo", "CANH"),
    ("keu goi mua gap/ep", r"mua\s*ngay\s*kẻo|hết\s*hàng\s*đến\s*nơi|chốt\s*đơn\s*gấp", "CANH"),
]
KICH_THUOC = re.compile(r"\d+([.,]\d+)?\s*(x|×)\s*\d+([.,]\d+)?(\s*(x|×)\s*\d+([.,]\d+)?)?\s*(cm|mm)|\d+\s*(cm|mm)", re.I)


def nap_kich(p):
    sp = importlib.util.spec_from_file_location("kich", p)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return getattr(m, "V", {})


ap = argparse.ArgumentParser()
ap.add_argument("run")
ap.add_argument("--can-kich-thuoc", nargs="*", default=[])
a = ap.parse_args()

loi = canh = 0
van = []  # (nguon, sp, k, text)
kp = os.path.join(a.run, "kich.py")
if os.path.exists(kp):
    for (sp, k), (_the, canhs) in nap_kich(kp).items():
        for ln, chu, _c in canhs:
            van.append(("loi", sp, k, ln + " " + " ".join(chu)))
for f in glob.glob(os.path.join(a.run, "sp*", "dang", "cap?.txt")):
    sp = os.path.basename(os.path.dirname(os.path.dirname(f)))
    k = os.path.basename(f)[3]
    van.append(("cap", sp, k, open(f, encoding="utf-8").read()))

for nguon, sp, k, t in sorted(van):
    for ten, rx, muc in LUAT:
        m = re.search(rx, t, re.I)
        if m:
            print(f"[{muc}] {sp}-{k} ({nguon}): {ten} -> '{m.group(0)}'")
            loi += muc == "LOI"
            canh += muc == "CANH"

# cung SP: caption 3 video khong duoc giong nhau; do gia dung can kich thuoc
caps = {}
for nguon, sp, k, t in van:
    if nguon == "cap":
        caps.setdefault(sp, {})[k] = t
for sp, d in caps.items():
    pre = {t.split("#")[0].strip() for t in d.values()}
    if len(pre) < len(d):
        print(f"[CANH] {sp}: caption trung phan van ban giua cac video")
        canh += 1
    if sp in a.can_kich_thuoc and not any(KICH_THUOC.search(t) for t in d.values()):
        print(f"[LOI] {sp}: do gia dung/noi that/do choi nhung caption khong ghi kich thuoc")
        loi += 1
    for k, t in d.items():
        if len(t) > 150 and "#" not in t[:100]:
            pass
        if t.count("#") > 8:
            print(f"[CANH] {sp}-{k}: qua nhieu hashtag ({t.count('#')})")
            canh += 1

print(f"\nKet qua: {loi} loi, {canh} canh bao, {len(van)} doan van ban da quet")
sys.exit(4 if loi else 0)
