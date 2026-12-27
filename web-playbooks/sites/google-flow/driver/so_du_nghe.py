"""DOC SO DU FLOW bang cach NGHE goi du lieu trang tu nhan (batchexecute rpcid nzlxg) - CHI DOC, khong bam gi, khong ton tin dung.
(Kich ban win 04/12/2026, Trung cho phep chon ky thuat toi uu.) Thay duoc cho viec bam avatar khi menu khong mo (acc6/9/10).
Dung: python -X utf8 so_du_nghe.py acc10 [acc7 ...] | --tat-ca
Kiem 04/12: so dau cua goi = so du tren giao dien (acc8=1, acc7=2). "moc" = phan tu thoi gian trong goi, Y NGHIA CHUA XAC NHAN
(nghi la luc cap lai tin dung) - chua dung de quyet dinh. Dang goi cua Google, co the doi khong bao truoc -> khong thay thi bao loi."""
import datetime as dt
import json
import os
import re
import subprocess
import sys
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from dong_chrome_flow import dang_mo, khoa_dang_giu  # noqa: E402

VF = r"D:\CLAUDE\video-factory"


def tach(than):
    """Tra (so_du, moc: datetime|None) tu than batchexecute, hoac None."""
    for m in re.finditer(r'\["wrb\.fr","nzlxg","((?:[^"\\]|\\.)*)"', than):
        x = json.loads(json.loads('"' + m.group(1) + '"'))
        if isinstance(x, list) and x and isinstance(x[0], int):
            t = x[-1]
            return x[0], dt.datetime.fromtimestamp(t[0]) if isinstance(t, list) and t and isinstance(t[0], int) else None
    return None


def doc(t):
    port, acc = t["cong"], t["ho_so"]
    f_khoa = os.path.join(VF, ".flow.lock" if port == 9333 else f".flow-{port}.lock")
    ly = khoa_dang_giu(port)
    if ly:
        return None, ly
    with open(f_khoa, "w") as fh:
        fh.write(f"{os.getpid()} {dt.datetime.now().isoformat(timespec='seconds')}")
    mo_san, kq = port in dang_mo(), []
    try:
        if not mo_san:
            prof = os.path.join(os.path.expanduser("~"), ".flow-profiles", acc)
            subprocess.run(["powershell", "-NoProfile", "-File", os.path.join(HERE, "start_chrome_flow.ps1"), "-Profile", prof, "-Port", str(port)],
                           stdout=subprocess.DEVNULL)

        def nghe(r):
            if urlparse(r.url).path.endswith("/data/batchexecute") and "nzlxg" in parse_qs(urlparse(r.url).query).get("rpcids", [""])[0]:
                try:
                    v = tach(r.text())
                    if v:
                        kq.append(v)
                except Exception:
                    pass

        with sync_playwright() as pw:
            b = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=60000)
            pg = b.contexts[0].new_page()
            pg.on("response", nghe)
            try:
                pg.goto(t["project"], wait_until="domcontentloaded", timeout=90000)
                for _ in range(40):
                    if kq:
                        break
                    pg.wait_for_timeout(500)
            finally:
                pg.close()
    finally:
        os.remove(f_khoa)
        if not mo_san:
            subprocess.run([sys.executable, "-X", "utf8", os.path.join(HERE, "dong_chrome_flow.py"), str(port)], stdout=subprocess.DEVNULL)
    return (kq[-1], None) if kq else (None, "khong nghe duoc goi so du")


def main():
    ds = json.load(open(os.path.join(os.path.dirname(HERE), "tai-khoan.json"), encoding="utf-8"))["tai_khoan"]
    chon = [t for t in ds if t.get("project") and (t["ho_so"] in sys.argv[1:] or ("--tat-ca" in sys.argv and t["goi"] == "free"))]
    if not chon:
        sys.exit(__doc__)
    loi = 0
    for t in chon:
        try:
            v, ly = doc(t)
        except Exception as e:
            v, ly = None, f"{type(e).__name__}: {str(e).splitlines()[0][:120]}"
        if v:
            print(t["ho_so"], "| con", v[0], "| moc", v[1].strftime("%d/%m %H:%M") if v[1] else "-", "| doc luc", dt.datetime.now().strftime("%H:%M"), flush=True)
        else:
            loi += 1
            print(t["ho_so"], "| LOI:", ly, flush=True)
    return 1 if loi else 0


if __name__ == "__main__":
    sys.exit(main())
