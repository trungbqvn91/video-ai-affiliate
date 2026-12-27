"""TY LE VIDEO GAN DAY RA DON cua tung san pham (chi so S2, tiktok-scraper/reviews/KIEM-CHOT-CHUYEN-DOI-2026-12-18.md:
S2 >= 50% thi 71% video sau co don, S2 < 20% chi 23%). Chi doc Kalodata qua cau noi; moi SP ton 1 luot mo chi tiet.
Dung: python -X utf8 ra_don.py <product_id>... [--ngay 7]
Gap CAPTCHA/LOGIN/PAUSED/*_CAP thi dung, khong thu lai."""
import datetime
import json
import os
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")


def tach(args):
    ngay = int(args[args.index("--ngay") + 1]) if "--ngay" in args else 7
    return [a for a in args if len(a) > 15 and a.isdigit()], ngay


def video(pid, tu, den):
    body = {"country": "VN", "id": pid, "startDate": tu, "endDate": den, "authority": True, "cateIds": [],
            "pageNo": 1, "pageSize": 100, "sort": [{"field": "revenue", "type": "DESC"}]}
    f = os.path.join(tempfile.gettempdir(), f"ra_don_{os.getpid()}.json")
    with open(f, "w", encoding="utf-8") as g:
        json.dump(body, g)
    r = subprocess.run(["node", "D:/CLAUDE/tiktok-scraper/local-bridge/goi.mjs", "kalodata", "product/detail/video/queryList", "@" + f,
                        "--app=video-factory"], capture_output=True, text=True, encoding="utf-8", timeout=170)
    os.remove(f)
    d = json.loads(r.stdout)
    if not d.get("ok", True):
        sys.exit(f"DUNG: {d.get('error')} {str(d.get('detail'))[:150]}")
    x = d.get("data", d)
    while isinstance(x, dict):
        x = x.get("data") if "data" in x else x.get("list", [])
    return x or []


def so(v):
    s = str(v or "0").replace(",", ".").strip()
    he = {"k": 1e3, "m": 1e6, "n": 1e3}.get(s[-1:].lower(), 1)
    try:
        return float("".join(c for c in s if c.isdigit() or c == ".") or 0) * he
    except ValueError:
        return 0.0


if __name__ == "__main__":
    pids, ngay = tach(sys.argv[1:])
    den = datetime.date.today() - datetime.timedelta(days=1)
    tu = den - datetime.timedelta(days=ngay - 1)
    print(f"cua so {tu} .. {den} (toi da 100 video doanh thu cao nhat)")
    for pid in pids:
        ds = video(pid, str(tu), str(den))
        moi = [v for v in ds if str(v.get("create_time", ""))[:10].replace("/", "-") >= str(tu)]
        tl = lambda a: f"{sum(so(v.get('sale')) >= 1 for v in a) / len(a):.0%}" if a else "-"
        print(f"{pid}  S2={tl(ds):>4} ({len(ds)} video) | chi video moi dang: {tl(moi):>4} ({len(moi)})", flush=True)
