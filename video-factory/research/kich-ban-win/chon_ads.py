"""CHON SAN PHAM THEO VIDEO MOI DANG CO CHAY ADS RA DON (Trung chot 26/12/2026).

Dung: python -X utf8 chon_ads.py [--trang 10] [--moi 14] [--ra <file.json>]
Luong: Kalodata video/queryList 7 ngay (xep theo doanh thu) -> giu video co ads, moi dang (<= --moi ngay), co ban
 -> video/enrich lay ma SP -> gop theo SP -> xep TU CAO XUONG THAP theo so video moi chay ads ra don roi tong don.
Khong dat san diem/so video/hoa hong: cu xet tu tren xuong toi khi het tin dung. Chi bo: SP da lam, nganh cam, tu khoa cam.
Du lieu Hub chi de lay ten/nganh/gia/hoa hong (doc het ~3.300 SP, khong chi 200 dau)."""
import argparse
import datetime as dt
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

VF = r"D:\CLAUDE\video-factory"
sys.path.insert(0, os.path.join(VF, "research", "kich-ban-win"))
sys.stdout.reconfigure(encoding="utf-8")
from quet_video_sp import hub, khoa_hub  # noqa: E402

CAM_NGANH = {"604206", "700645"}  # Trung 26/12: chi con do choi + suc khoe (25/12: khong phan biet nganh ngach)
CAM_TU = re.compile(r"bình sữa|núm vú|sữa (bột|công thức)|thực phẩm chức năng|thuốc|trị |giảm cân|tăng cân|bao cao su|nâng ngực|"
                    r"đồ chơi|tẩy mốc|thông tắc|xịt họng|chữa", re.I)


def goi(duong, body):
    f = os.path.join(tempfile.gettempdir(), "chon_ads_body.json")
    json.dump(body, open(f, "w", encoding="utf-8"))
    r = subprocess.run(["node", "D:/CLAUDE/tiktok-scraper/local-bridge/goi.mjs", "kalodata", duong, "@" + f, "--app=video-factory"],
                       capture_output=True, text=True, encoding="utf-8")
    try:
        d = json.loads(r.stdout)
    except ValueError:
        sys.exit("cau noi loi: " + (r.stdout or r.stderr)[:200])
    if not d.get("ok"):  # CAPTCHA / LOGIN / het tran: dung, khong thu lai
        sys.exit("cau noi tu choi: " + r.stdout[:300])
    return d["data"].get("data") or []


def da_lam():
    da = set()
    for f in glob.glob(os.path.join(VF, "runs", "**", "*.py"), recursive=True) + glob.glob(os.path.join(VF, "runs", "**", "sp*.json"), recursive=True) \
            + glob.glob(os.path.join(VF, "runs", "**", "ngay.json"), recursive=True):
        try:
            da |= set(re.findall(r"17\d{17}", open(f, encoding="utf-8", errors="ignore").read(400000)))
        except OSError:
            pass
    da |= {os.path.basename(p) for p in glob.glob(os.path.join(VF, "kho-clip-san-pham", "*"))}
    hd = os.path.join(VF, "research", "da-kenh-affiliate", "dien-thoai", "hang_doi.json")
    da |= set(re.findall(r"17\d{17}", open(hd, encoding="utf-8").read()))
    return da


def hub_tat_ca():
    k, ra, off = khoa_hub(), {}, 0
    while True:
        r = hub("/api/top/win", k, limit=200, offset=off)
        for x in r.get("rows") or []:
            ra[str(x["product_id"])] = x
        off += 200
        if off >= (r.get("total") or 0):
            return ra


def so(s):
    m = re.match(r"₫?([\d.,]+)\s*(k|tr|tỉ)?", str(s or ""))
    if not m:
        return 0.0
    return float(m.group(1).replace(".", "").replace(",", ".")) * {"k": 1e3, "tr": 1e6, "tỉ": 1e9, None: 1}[m.group(2)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trang", type=int, default=10)
    ap.add_argument("--moi", type=int, default=14)
    ap.add_argument("--ra", default=os.path.join(VF, "runs", "chon-ads-%s.json" % dt.date.today().isoformat()))
    a = ap.parse_args()
    den = dt.date.today() - dt.timedelta(days=2)  # du lieu tre ~1-2 ngay
    body = {"country": "VN", "startDate": str(den - dt.timedelta(days=6)), "endDate": str(den), "cateIds": [], "showCateIds": [],
            "pageSize": 50, "sort": [{"field": "revenue", "type": "DESC"}]}
    moc = (dt.date.today() - dt.timedelta(days=a.moi)).strftime("%Y/%m/%d")
    vids, tong = [], 0
    for p in range(1, a.trang + 1):
        rows = goi("video/queryList", {**body, "pageNo": p})
        tong += len(rows)
        vids += [v for v in rows if v.get("ad") == 1 and str(v.get("publish_date", ""))[:10] >= moc and so(v.get("sale")) > 0]
        if len(rows) < 50:
            break
    sp_cua = {}
    for i in range(0, len(vids), 50):
        for x in goi("video/enrich", {**{k: body[k] for k in ("country", "startDate", "endDate")},
                                      "ids": [v["id"] for v in vids[i:i + 50]]}):
            if x.get("product_id"):
                sp_cua[x["id"]] = str(x["product_id"])
    gom = {}
    for v in vids:
        pid = sp_cua.get(v["id"])
        if pid:
            g = gom.setdefault(pid, {"pid": pid, "video": 0, "don": 0, "ai": 0, "mau": []})
            g["video"] += 1
            g["don"] += int(so(v.get("sale")))
            g["ai"] += 1 if v.get("ai_video") == 1 else 0
            g["mau"].append({k: v.get(k) for k in ("id", "handle", "publish_date", "sale", "views", "ad_view_ratio", "description")})
    h, da = hub_tat_ca(), da_lam()
    ds = []
    for g in gom.values():
        x = h.get(g["pid"]) or {}
        ten = x.get("name") or (g["mau"][0].get("description") or "")[:90]
        if g["pid"] in da or str(x.get("category_l1_id")) in CAM_NGANH or CAM_TU.search(ten):
            continue
        g.update(ten=ten, trong_hub=bool(x), nganh=x.get("category_l1"), gia=x.get("price_min_vnd"), anh=x.get("image_url"),
                 hoa_hong=x.get("creator_commission_rate") or x.get("natural_commission_rate"))
        ds.append(g)
    ds.sort(key=lambda g: (-g["video"], -g["don"]))
    json.dump(ds, open(a.ra, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"xem {tong} video doanh thu cao -> {len(vids)} video moi (<= {a.moi} ngay) co ads, co ban -> {len(gom)} SP -> "
          f"con {len(ds)} SP sau khi bo da lam / nganh cam (Hub {len(h)} SP)\n")
    for i, g in enumerate(ds[:40], 1):
        print(f"{i:>2} {g['video']:>3} video {g['don']:>6} don  {'hub' if g['trong_hub'] else '   '}  {g['pid']}  {g['ten'][:62]}")
    print("\nghi", a.ra)


if __name__ == "__main__":
    main()
