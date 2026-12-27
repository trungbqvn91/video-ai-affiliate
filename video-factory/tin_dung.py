"""KIEM SOAT TIN DUNG FLOW (17/12/2026, Trung: dung free truoc, dung het truoc khi reset, chi cham Pro khi free that su khong du).
Dung: python -X utf8 tin_dung.py [--sp 5] [--clip-sp 5.5] [--gio-lam 09:00]
In: kha dung ngay, se hoi lai luc nao, tin dung SE MAT neu khong dung (tai khoan da bat dau chu ky), va de xuat
so tin dung Pro can cho dot lam sap toi. Chi doc (goi kho_flow.py --trang-thai), khong tao gi.
CHAY LAI truoc khi bam Pro va moi khi sang dot clip moi (17/12: acc6/acc13 co 50 tin dung nhan roi ma toi van dung Pro)."""
import argparse
import csv
import datetime as dt
import glob
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser()
ap.add_argument("--sp", type=int, default=5, help="so san pham dot lam sap toi")
ap.add_argument("--clip-sp", type=float, default=5.5, help="so clip moi san pham")
ap.add_argument("--gia", type=int, default=12, help="tin dung moi clip free (Omni Flash 4 s)")
ap.add_argument("--gio-lam", default="", help="gio bat dau dot lam (HH:MM, mac dinh: ngay)")
a = ap.parse_args()
KHO = r"D:\CLAUDE\web-playbooks\sites\google-flow\driver\kho_flow.py"
VF = os.path.dirname(os.path.abspath(__file__))
now = dt.datetime.now()
t_lam = now
if a.gio_lam:
    h, m = map(int, a.gio_lam.split(":"))
    t_lam = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if t_lam < now:
        t_lam += dt.timedelta(days=1)

out = subprocess.run([sys.executable, "-X", "utf8", KHO, "--trang-thai"], capture_output=True, text=True,
                     encoding="utf-8", errors="replace").stdout
ds = []
for ln in out.splitlines():
    m = re.match(r"(acc\d+) (\d+) (\S+) \| .*?con (\d+) \| reset (.+?) \|", ln)
    if not m:
        continue
    acc, port, mail, con, rs = m.groups()
    rt = None
    r = re.match(r"(\d+)/(\d+) (\d+):(\d+)", rs)
    if r:
        d, mo, h, mi = map(int, r.groups())
        rt = dt.datetime(now.year, mo, d, h, mi)
    ds.append({"acc": acc, "mail": mail, "con": int(con), "reset": rt})
if not ds:
    sys.exit("khong doc duoc kho_flow --trang-thai:\n" + out[:400])

print(f"== Tin dung Flow free luc {now:%d/%m %H:%M} (1 clip = {a.gia} tin dung)")
mat = 0
nguon = 0
for d in sorted(ds, key=lambda x: (x["reset"] or dt.datetime.max)):
    clip = d["con"] // a.gia
    if d["reset"] is None:
        ghi = "chu ky CHUA bat dau -> khong het han, giu duoc"
        nguon += d["con"]
    else:
        gio = (d["reset"] - now).total_seconds() / 3600
        if d["reset"] <= t_lam:
            nguon += 50
        elif d["con"] >= a.gia:
            nguon += d["con"]
        if gio <= 0:
            ghi = "da qua gio reset: se hoi lai 50 khi he thong cap nhat (kiem tra lai)"
        else:
            nguy = d["con"] >= a.gia
            ghi = f"reset sau {gio:.1f} h ({d['reset']:%d/%m %H:%M}); du {d['con']} " + ("SE MAT neu khong dung" if nguy else "(le, bo qua)")
            mat += d["con"] if nguy else 0
    print(f"  {d['acc']:>5} {d['mail']:<24} con {d['con']:>3} ({clip} clip) | {ghi}")

can = int(a.sp * a.clip_sp * a.gia)
print(f"\nNguon free luc {t_lam:%d/%m %H:%M}: ~{nguon} tin dung (~{nguon // a.gia} clip). "
      f"Nhu cau {a.sp} SP x {a.clip_sp} clip = ~{can} tin dung ({int(a.sp * a.clip_sp)} clip).")
thieu = can - nguon
if thieu <= 0:
    print(f"=> DU free (du {-thieu}). KHONG dung Pro cho clip; Pro chi de lam lai khi clip hong.")
else:
    pro = (thieu + 9) // 10 * 10
    print(f"=> THIEU {thieu}. Bu Pro ~{pro} tin dung (~{pro // 10} clip Veo Lite 10/clip) CHI SAU KHI chay het free; "
          "chay lai tin_dung.py truoc khi bam Pro.")
if mat:
    print(f"!! Co {mat} tin dung nguy co MAT truoc reset: dung truoc gio do hoac chap nhan mat.")

cuoi = None
for f in glob.glob(os.path.join(VF, "runs", "**", "so-tin-dung.csv"), recursive=True):
    try:
        rows = list(csv.DictReader(open(f, encoding="utf-8-sig")))
    except OSError:
        continue
    for r in rows:
        if r.get("thoi_diem") and str(r.get("so_du_sau", "")).isdigit() and (cuoi is None or r["thoi_diem"] > cuoi["thoi_diem"]):
            cuoi = r
if cuoi:
    print(f"\nPro (acc1) so du ghi trong so: {cuoi['so_du_sau']} luc {cuoi['thoi_diem']} ({cuoi['viec']}).")
