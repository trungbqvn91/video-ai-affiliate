"""CHON SAN PHAM DE LAM BANG AI (17/12/2026, Trung: chon SP DE LAM AI, bao bi nhieu chu la khong phu hop).
Dung: python -X utf8 chon_sp.py [--top 12] [--toi-da-video 25] [--nganh 601450 ...] [--khong-ai]
Luong: Hub /api/top/win -> bo SP da lam + nganh cam (do choi) + tu khoa cam quang cao -> dem video/KOC (seller_video_links)
 -> Gemini xem anh chinh va cham 'DE LAM AI' (chu tren bao bi, hinh dang, thao tac tay) -> xep hang.
Chi doc Hub + 1 goi Gemini moi 8 SP; khong ton tin dung Flow."""
import argparse
import base64
import glob
import json
import math
import os
import re
import sys
import urllib.request

VF = r"D:\CLAUDE\video-factory"
sys.path.insert(0, os.path.join(VF, "research", "kich-ban-win"))
sys.stdout.reconfigure(encoding="utf-8")
from quet_video_sp import hub, khoa_hub  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--top", type=int, default=12)
ap.add_argument("--toi-da-video", type=int, default=25)
ap.add_argument("--nganh", action="append", default=[])
ap.add_argument("--gia-max", type=int, default=400000)
ap.add_argument("--khong-ai", action="store_true")
ap.add_argument("--xet", type=int, default=45, help="so SP dem video truoc khi cham AI")
a = ap.parse_args()

CAM_NGANH = {"604206", "700645"}  # Trung 26/12: chi con do choi + suc khoe (25/12: khong phan biet nganh ngach)
CAM_TU = re.compile(r"bình sữa|núm vú|sữa (bột|công thức)|thực phẩm chức năng|thuốc|trị |giảm cân|tăng cân|bao cao su|nâng ngực|"
                    r"đồ chơi|tẩy mốc|thông tắc|xịt họng|chữa", re.I)

da = set()
for f in glob.glob(os.path.join(VF, "runs", "**", "*.py"), recursive=True) + glob.glob(os.path.join(VF, "runs", "**", "*.json"), recursive=True):
    if re.match(r"(chon-ads|chon-ket-hop|s2-)", os.path.basename(f)):  # 26/12: danh sach moi LIET KE, chua phai da lam
        continue
    try:
        da |= set(re.findall(r"17\d{17}", open(f, encoding="utf-8", errors="ignore").read(400000)))
    except OSError:
        pass
da |= {os.path.basename(p) for p in glob.glob(os.path.join(VF, "kho-clip-san-pham", "*"))}
da |= {d for d in (os.path.basename(p) for p in glob.glob(os.path.join(VF, "runs", "*", "17*"))) if d.isdigit()}

k = khoa_hub()
rows = hub("/api/top/win", k, limit=200).get("rows") or []


def usd(s):
    m = re.match(r"\$([\d.]+)(K?)", str(s or ""))
    return float(m.group(1)) * (1000 if m and m.group(2) else 1) if m else 0.0


cands = []
for r in rows:
    pid = str(r["product_id"])
    if pid in da or str(r.get("category_l1_id")) in CAM_NGANH or CAM_TU.search(r.get("name") or ""):
        continue
    if int(r.get("price_min_vnd") or 0) > a.gia_max:
        continue
    if a.nganh and str(r.get("category_l1_id")) not in a.nganh:
        continue
    cands.append(r)
print(f"Hub: {len(rows)} SP | con {len(cands)} sau khi bo da lam / nganh cam / tu khoa cam")

xs = []
for r in cands[: a.xet]:
    lk = hub("/api/top/rows", k, table="seller_video_links", product_id=str(r["product_id"]), limit=200).get("rows", [])
    nv, nk = len(lk), len({x["creator_id"] for x in lk})
    if nv > a.toi_da_video or nv == 0:
        continue
    r["_nv"], r["_nk"] = nv, nk
    r["_diem0"] = usd(r.get("gmv_max_display")) / math.sqrt(nv)
    xs.append(r)
xs.sort(key=lambda r: -r["_diem0"])
xs = xs[:32]
print(f"{len(xs)} SP it video (<= {a.toi_da_video}) de cham")


def hoi(parts):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    body = json.dumps({"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}).encode()
    for lan in range(4):
      try:
        rq = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
                                    data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key})
        d = json.load(urllib.request.urlopen(rq, timeout=180))
        return json.loads(d["candidates"][0]["content"]["parts"][0]["text"])
      except Exception as e:
        print("AI loi (thu lai):", str(e)[:100])
        import time
        time.sleep(20)
    return None


if not a.khong_ai:
    for i in range(0, len(xs), 8):
        lo = xs[i: i + 8]
        parts = [{"text": "Ban danh gia SAN PHAM co DE LAM VIDEO POV bang AI tao anh/clip hay khong. Truoc moi anh co dong 'SP <stt> | ma | ten' "
                          "cho biet anh do la san pham nao. Voi moi anh tra ve dung 1 phan tu cua mang JSON: "
                          '{"stt":1,"ma":"6 so cuoi cua ma","chu_bao_bi":"it|vua|nhieu","hinh_dang_don_gian":true/false,"thao_tac_tay":"de|kho","diem":1-5,"ly_do":"..."}. '
                          "chu_bao_bi = luong chu tren bao bi/nhan (AI hay be chu: nhieu chu = KHO). thao_tac_tay = tay co the cam/mo/boi/xit san pham "
                          "tu nhien khong. diem 5 = rat de (bao bi tron, it chu, hinh dang ro), 1 = rat kho (nhieu chu nho, chi tiet phuc tap, "
                          "dac biet nhu quan ao nhieu hoa van, may moc phuc tap). Chi in mang JSON."}]
        for stt, r in enumerate(lo, 1):  # 25/12: khong gan nhan thi Gemini tu dem, lech diem sang SP khac
            parts.append({"text": f"SP {stt} | {str(r['product_id'])[-6:]} | {(r.get('name') or '')[:80]}"})
            try:
                img = urllib.request.urlopen(urllib.request.Request(r["image_url"], headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
                parts.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(img).decode()}})
            except Exception:
                parts.append({"text": "(khong tai duoc anh)"})
        kq = hoi(parts) or []
        theo_ma = {str(r["product_id"])[-6:]: r for r in lo}
        for x in kq if isinstance(kq, list) else []:
            if isinstance(x, dict) and str(x.get("ma")) in theo_ma:  # khong khop ma -> de "?" chu khong gan bua
                theo_ma[str(x["ma"])]["_ai"] = x
for r in xs:
    ai = r.get("_ai") or {}
    diem = ai.get("diem", 3)
    r["_diem"] = r["_diem0"] * (diem / 3) ** 2 * (0.4 if ai.get("chu_bao_bi") == "nhieu" else 1.0)
xs.sort(key=lambda r: -r["_diem"])
print(f"\n{'#':>2} {'diemAI':>6} {'chu':>5} {'video':>5} {'KOC':>3} {'GMV':>7} {'gia':>8}  product_id  | ten")
for i, r in enumerate(xs[: a.top], 1):
    ai = r.get("_ai") or {}
    print(f"{i:>2} {ai.get('diem', '?'):>6} {ai.get('chu_bao_bi', '?'):>5} {r['_nv']:>5} {r['_nk']:>3} {str(r.get('gmv_max_display')):>7} "
          f"{int(r.get('price_min_vnd') or 0):>8}  {r['product_id']} | {(r.get('name') or '')[:58]}")
    if ai.get("ly_do"):
        print(f"{'':>10}-> {ai['ly_do'][:110]}")

