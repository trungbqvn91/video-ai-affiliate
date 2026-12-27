"""CHON SP MOI THEO 3 NHOM (Trung chot 26/12/2026) de so nguon nao ra don hon.

Dung: python -X utf8 chon_ket_hop.py [--hang 500] [--ads runs/chon-ads-<ngay>.json]
  ca hai   : co trong Hub (--hang hang dau, du lieu moi nhat) VA trong danh sach Kalodata; xep theo tong thu hang hai ben
  hub      : chi o Hub; xep DUNG theo hang cua Hub, khong loc them
  kalodata : chi o Kalodata; xep theo so video moi chay ads ra don, roi so don (thu tu cua chon_ads.py)
Ty le video gan day ra don (S2) va so video ads duoc CHAM VA GHI cho ca ba nhom, KHONG dung de loai.
Cua bat buoc (gio hang, con hang, danh gia, kich thuoc) khao sat sau; rot thi lay SP ke TRONG CUNG NHOM.
Diem luu dan vao runs/s2-<ngay>.json: bi dung giua chung thi chay lai la tiep."""
import argparse
import datetime as dt
import json
import os
import sys

VF = r"D:\CLAUDE\video-factory"
sys.path.insert(0, os.path.join(VF, "research", "kich-ban-win"))
from quet_video_sp import hub, khoa_hub  # noqa: E402
from chon_ads import CAM_NGANH, CAM_TU, da_lam, so as so_ads  # noqa: E402
from ra_don import video, so  # noqa: E402

NGAY = dt.date.today().isoformat()


def cham(pid, tu, den, moc):
    ds = video(pid, tu, den)
    ads = [v for v in ds if v.get("ad") == 1 and so(v.get("sale")) >= 1
           and str(v.get("publish_date") or v.get("create_time") or "")[:10].replace("-", "/") >= moc]
    return {"video": len(ds), "s2": sum(so(v.get("sale")) >= 1 for v in ds) / len(ds) if ds else 0.0, "ads_moi": len(ads),
            "co_co_ads": any("ad" in v for v in ds)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hang", type=int, default=500)
    ap.add_argument("--ads", default=os.path.join(VF, "runs", "chon-ads-%s.json" % NGAY))
    a = ap.parse_args()
    k, rows, ngay_hub = khoa_hub(), [], None
    for off in range(0, a.hang, 200):
        r = hub("/api/top/win", k, limit=min(200, a.hang - off), offset=off)
        rows += r.get("rows") or []
        ngay_hub = r.get("seller_date")
    da = da_lam()
    uv = {}
    for x in rows:
        pid, ten = str(x["product_id"]), x.get("name") or ""
        if pid not in da and str(x.get("category_l1_id")) not in CAM_NGANH and not CAM_TU.search(ten):
            uv[pid] = {"pid": pid, "ten": ten, "hang_hub": x["rank"], "nganh": x.get("category_l1"), "gia": x.get("price_min_vnd"), "kalo": False}
    n_hub = len(uv)
    ds_ads = json.load(open(a.ads, encoding="utf-8"))
    thu_tu_kalo = [g["pid"] for g in ds_ads]
    for g in ds_ads:
        if g["pid"] in uv:
            uv[g["pid"]]["kalo"] = True
        elif g["pid"] not in da:
            uv[g["pid"]] = {"pid": g["pid"], "ten": g["ten"], "hang_hub": None, "nganh": g.get("nganh"), "gia": g.get("gia"), "kalo": True}
    print(f"Hub du lieu {ngay_hub}: {len(rows)} hang -> {n_hub} SP hop le | tong ung vien sau khi gop Kalodata: {len(uv)}", flush=True)
    den = dt.date.today() - dt.timedelta(days=1)
    tu, moc = str(den - dt.timedelta(days=6)), (dt.date.today() - dt.timedelta(days=14)).strftime("%Y/%m/%d")
    luu = os.path.join(VF, "runs", "s2-%s.json" % NGAY)
    diem = json.load(open(luu, encoding="utf-8")) if os.path.exists(luu) else {}
    # Kalodata truoc (it, dang co co ads), roi Hub theo hang
    thu_tu = sorted(uv.values(), key=lambda g: (not g["kalo"], g["hang_hub"] or 0))
    for i, g in enumerate(thu_tu, 1):
        if g["pid"] not in diem:
            diem[g["pid"]] = cham(g["pid"], tu, str(den), moc)
            json.dump(diem, open(luu, "w", encoding="utf-8"))
        if i % 25 == 0:
            print(f"da cham {i}/{len(thu_tu)}", flush=True)
    for g in thu_tu:
        g.update(diem[g["pid"]], ngay_chon=NGAY, ngay_hub=ngay_hub)
    o_hub = sorted((g for g in uv.values() if g["hang_hub"]), key=lambda g: g["hang_hub"])
    o_kalo = [uv[p] for p in thu_tu_kalo if p in uv]
    vt_hub = {g["pid"]: i for i, g in enumerate(o_hub)}
    vt_kalo = {g["pid"]: i for i, g in enumerate(o_kalo)}
    nhom = {"ca hai": sorted((g for g in o_hub if g["kalo"]), key=lambda g: (vt_hub[g["pid"]] + vt_kalo[g["pid"]], vt_kalo[g["pid"]])),
            "hub": [g for g in o_hub if not g["kalo"]],
            "kalodata": [g for g in o_kalo if not g["hang_hub"]]}
    for ten_nhom, ds in nhom.items():
        for i, g in enumerate(ds, 1):
            g["nguon"], g["hang_nhom"] = ten_nhom, i
    ra = os.path.join(VF, "runs", "chon-ket-hop-%s.json" % NGAY)
    xep = [g for ds in nhom.values() for g in ds]
    json.dump(xep, open(ra, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n" + " | ".join(f"{t} {len(ds)}" for t, ds in nhom.items()))
    for t, ds in nhom.items():
        print(f"\n== {t.upper()}")
        for g in ds[:10]:
            print(f"{g['hang_nhom']:>2} hub={g['hang_hub'] or '-':>4} S2={g['s2']:>4.0%} ({g['video']:>3} video) ads={g['ads_moi']:>2}  {g['pid']}  {g['ten'][:55]}")
    print("\nghi", ra)


if __name__ == "__main__":
    main()
