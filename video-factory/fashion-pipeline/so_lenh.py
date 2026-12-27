"""SO LENH: chong mat clip khi may tat / tien trinh chet dot ngot (25/12/2026, Trung yeu cau).

make_clip.py ghi <run>/lenh/<id>.json xuong dia TRUOC khi bam Tao (tt = 'da-bam'). May chu Flow van dung clip du may da tat.
Chay lai: nghe goi du lieu cua trang du an (batchexecute rpcid Zzl0ze; chi doc, khong bam gi), khop dung clip theo
CAU LENH + GIO TAO, tai theo ma. Khong doan 'clip moi nhat', khong chup man hinh, khong tao lai.

Dung:  python -X utf8 so_lenh.py <runs/ten-run> [...]     # cuu moi lenh dang do trong run (ca spN ben trong)
       python -X utf8 so_lenh.py --tat-ca [--thu]         # moi run; --thu = chi liet ke
Ma thoat: 0 = khong con lenh do dang; 1 = con lenh chua ro (KHONG duoc tao lai).
tt: da-bam -> xong | tu-choi | chan | khong-tao (Flow khong nhan lenh, khong tru tien: duoc phep tao lai).
Goi Zzl0ze la dang rieng cua Google, co the doi: khong doc duoc thi giu nguyen 'da-bam' va bao, khong suy dien."""
import csv
import datetime as dt
import glob
import json
import os
import re
import subprocess
import sys
import time

FACTORY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRV = r"D:\CLAUDE\web-playbooks\sites\google-flow\driver"
XONG = 3  # trang thai clip da dung xong trong goi Zzl0ze


def _tep(run, ma):
    return os.path.join(run, "lenh", ma + ".json")


def _clip(run, ma):
    return os.path.join(run, "clips", ma + ".mp4")


def doc(run, ma):
    try:
        return json.load(open(_tep(run, ma), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ghi(run, ma, **kw):
    x = dict(doc(run, ma), **kw)
    p = _tep(run, ma)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tam", "w", encoding="utf-8") as fh:
        json.dump(x, fh, ensure_ascii=False, indent=1)
        fh.flush()
        os.fsync(fh.fileno())  # mat dien ngay sau do van con
    os.replace(p + ".tam", p)


def do_dang(run, ma):
    return doc(run, ma).get("tt") == "da-bam" and not os.path.exists(_clip(run, ma))


def _ngan(run):
    return os.sep.join(os.path.normpath(run).split(os.sep)[-2:])


def _gon(s):
    return re.sub(r"\s+", " ", s or "").strip()


def tach_clip(than):
    """Than goi Zzl0ze -> [{ma, trang, prompt, luc, xong, co}] cac VIDEO; None neu khong doc duoc."""
    m = re.search(r'\["wrb\.fr","Zzl0ze","((?:[^"\\]|\\.)*)"', than)
    if not m:
        return None
    x = json.loads(json.loads('"' + m.group(1) + '"'))
    ra = []
    for it in x[2] or []:
        try:
            tt = it[5]
            if not isinstance(tt[1], str) or "_i2v_" not in json.dumps(tt[6]) and "_t2v_" not in json.dumps(tt[6]):
                continue
            ra.append({"ma": it[0], "trang": it[2], "prompt": _gon(tt[1]), "luc": tt[0][0], "xong": tt[8][0] == XONG,
                       "co": tt[13] if len(tt) > 13 and isinstance(tt[13], int) else None})
        except (IndexError, TypeError):
            continue
    return ra


def khop(ds, x):
    """Clip dau tien co dung cau lenh, tao sau luc bam (cho lech dong ho 2 phut)."""
    bam = dt.datetime.fromisoformat(x["bam_luc"]).timestamp()
    hop = [c for c in ds if c["prompt"] == _gon(x["prompt"]) and c["luc"] >= bam - 120]
    return min(hop, key=lambda c: c["luc"]) if hop else None


def nghe_du_an(ctx, du_an):
    """Mo tab phu vao trang du an, nghe goi du lieu (chi doc). Tra (danh sach clip | None, so du | None)."""
    from urllib.parse import parse_qs, urlparse
    if DRV not in sys.path:
        sys.path.insert(0, DRV)
    import so_du_nghe
    nghe = {}

    def bat(r):
        rid = parse_qs(urlparse(r.url).query).get("rpcids", [""])[0] if "batchexecute" in r.url else ""
        try:
            if rid == "Zzl0ze":
                nghe["ds"] = tach_clip(r.text())
            elif rid == "nzlxg":
                nghe["du"] = so_du_nghe.tach(r.text())
        except Exception as e:  # noqa: BLE001
            print("  khong doc duoc goi", rid, type(e).__name__)

    pg = ctx.new_page()
    pg.on("response", bat)
    try:
        pg.goto(du_an, wait_until="domcontentloaded", timeout=90000)
        for _ in range(60):
            if nghe.get("ds") is not None and nghe.get("du"):
                break
            pg.wait_for_timeout(500)
    finally:
        pg.close()
    return nghe.get("ds"), (nghe.get("du") or [None])[0]


def _tai(ctx, du_an, c, out):
    """Mo thang trang cua DUNG clip theo ma, bam nut tai cua Flow."""
    os.environ.setdefault("FLOW_PROJECT_URL", du_an)
    import make_clip as mc
    from flow_lib import Flow
    pg = ctx.new_page()
    try:
        mc.fit_window(pg, 1284, 805)
        pg.goto(du_an.rstrip("/") + "/edit/" + c["trang"], wait_until="domcontentloaded", timeout=90000)
        pg.locator("button").filter(has_text=re.compile(r"^\s*download\s*$")).first.wait_for(state="visible", timeout=30000)
        if c["trang"] not in pg.url:
            print("  Flow chuyen sang trang khac, khong tai")
            return False
        f = Flow.__new__(Flow)  # chi muon thao tac nut, khong mo ket noi rieng
        f.pg, f.ctx = pg, ctx
        os.makedirs(os.path.dirname(out), exist_ok=True)
        mc.download_best(f, out)
        if c["co"] and os.path.getsize(out) != c["co"]:
            print("  luu y: dung luong", os.path.getsize(out), "khac goc", c["co"], "(ban nang do phan giai)")
        return True
    except Exception as e:  # noqa: BLE001
        print("  loi tai:", type(e).__name__, str(e)[:120])
        return False
    finally:
        pg.close()


def _chot_so(run, ma, x, so_du):
    """Bo sung so tin dung neu tien trinh chet truoc khi ghi, va so du cua kho tai khoan free."""
    ten = "so-tin-dung-free.csv" if x["goi"] == "free" else "so-tin-dung.csv"
    p = os.path.join(run, ten)
    cu = list(csv.DictReader(open(p, encoding="utf-8"))) if os.path.exists(p) else []
    if any(r["viec"] == ma and r["thoi_diem"] >= x["bam_luc"] for r in cu):
        return
    with open(p, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if not cu:
            w.writerow(["thoi_diem", "viec", "tin_dung", "so_du_truoc", "so_du_sau"])
        w.writerow([x["bam_luc"], ma, x["gia"], x["so_du_truoc"], x["so_du_truoc"] - x["gia"] if so_du is None else so_du])


def cuu(port, viec):
    """viec: [(run, ma, lenh)] cung mot cong. Mo dung ho so, nghe, khop, tai. Tra so lenh con chua ro."""
    sys.path.insert(0, DRV)
    from playwright.sync_api import sync_playwright

    import kho_flow
    from dong_chrome_flow import dang_mo, khoa_dang_giu

    tk = next((t for t in kho_flow.doc(kho_flow.KHO, {})["tai_khoan"] if t["cong"] == port), {})
    acc = tk.get("ho_so")
    ly = khoa_dang_giu(port) or (None if acc else "cong khong co trong tai-khoan.json")
    if ly:
        print(port, "BO QUA:", ly, flush=True)
        return len(viec)
    khoa = os.path.join(FACTORY, ".flow.lock" if port == 9333 else f".flow-{port}.lock")
    with open(khoa, "w") as fh:
        fh.write(f"{os.getpid()} {dt.datetime.now().isoformat(timespec='seconds')}")
    mo_san, con = port in dang_mo(), list(viec)
    try:
        if not mo_san:
            subprocess.run(["powershell", "-NoProfile", "-File", os.path.join(DRV, "start_chrome_flow.ps1"), "-Profile",
                            os.path.join(os.path.expanduser("~"), ".flow-profiles", acc), "-Port", str(port)], stdout=subprocess.DEVNULL)
        with sync_playwright() as pw:
            ctx = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=60000).contexts[0]
            for du_an in {x["project"] for _, _, x in viec}:
                han = time.time() + 300  # clip dang dung do: cho toi da 6 phut
                while True:
                    ds, du = nghe_du_an(ctx, du_an)
                    cho = False
                    for v in [v for v in con if v[2]["project"] == du_an] if ds is not None else []:
                        run, ma, x = v
                        c = khop(ds, x)
                        if c and c["xong"]:
                            if _tai(ctx, du_an, c, _clip(run, ma)):
                                _chot_so(run, ma, x, du)
                                ghi(run, ma, tt="xong", ma_clip=c["ma"], cuu_luc=dt.datetime.now().isoformat(timespec="seconds"))
                                print("DA CUU", _ngan(run), ma, acc, c["ma"][:8], flush=True)
                                con.remove(v)
                            else:
                                print("  thay clip nhung tai loi:", ma, c["ma"][:8], flush=True)
                                cho = True
                        elif c:
                            cho = True
                        elif time.time() - dt.datetime.fromisoformat(x["bam_luc"]).timestamp() < 180:
                            cho = True  # vua bam: danh sach co the chua cap nhat
                        elif du is not None and du >= x["so_du_truoc"]:
                            ghi(run, ma, tt="khong-tao")
                            print("KHONG TAO (so du khong giam, duoc phep tao lai)", _ngan(run), ma, acc, flush=True)
                            con.remove(v)
                    if tk.get("goi") == "free" and du is not None:
                        kw = {} if kho_flow.con_lai(acc)[1] or du >= 50 else {"bat_dau": min(x["bam_luc"] for _, _, x in viec)[:16]}
                        if du < 50:
                            kho_flow.ghi_so_du(acc, so_du=du, **kw)
                    if not cho and ds is not None or time.time() > han:
                        break
                    time.sleep(15)
    finally:
        os.remove(khoa)
        if not mo_san:
            subprocess.run([sys.executable, "-X", "utf8", os.path.join(DRV, "dong_chrome_flow.py"), str(port)], stdout=subprocess.DEVNULL)
    for run, ma, _ in con:
        print("CHUA RO (khong tao lai):", _ngan(run), ma, acc, flush=True)
    return len(con)


def tim(goc):
    """Moi lenh do dang trong cac thu muc run."""
    ra = []
    for g in goc:
        for p in glob.glob(os.path.join(g, "lenh", "*.json")) + glob.glob(os.path.join(g, "*", "lenh", "*.json")):
            run, ma = os.path.dirname(os.path.dirname(p)), os.path.splitext(os.path.basename(p))[0]
            if do_dang(run, ma):
                ra.append((run, ma, doc(run, ma)))
    return ra


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    goc = [os.path.abspath(g) for g in sys.argv[1:] if not g.startswith("--")]
    if "--tat-ca" in sys.argv:
        goc = [d for d in glob.glob(os.path.join(FACTORY, "runs", "*")) if os.path.isdir(d)]
    if not goc:
        sys.exit(__doc__)
    viec = tim(goc)
    print(len(viec), "lenh do dang", flush=True)
    for run, ma, x in viec:
        print("  ", _ngan(run), ma, "bam", x["bam_luc"], "cong", x["cong"], flush=True)
    if "--thu" in sys.argv or not viec:
        return 0
    con = 0
    for port in sorted({x["cong"] for _, _, x in viec}):
        try:
            con += cuu(port, [v for v in viec if v[2]["cong"] == port])
        except Exception as e:  # noqa: BLE001  mot tai khoan loi khong duoc chan tai khoan khac
            con += 1
            print("LOI cong", port, type(e).__name__, str(e)[:150], flush=True)
    return 1 if con else 0


if __name__ == "__main__":
    sys.exit(main())
