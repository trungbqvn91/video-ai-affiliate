"""CHOT KIEM ANH NEO (17/12/2026, Trung: kiem soat o buoc TAO ANH vi anh mien phi, clip moi ton tin dung).
Chay NGAY SAU exp_images.py, TRUOC khi chon anh / tao clip:
  <venv clip-gate>\\python.exe -X utf8 kiem_anh.py <thu muc spN> --listing <thu muc anh listing> [--listing ...] [--ai]
Doc spN/exp/<Canh><so>.png (4 ung vien moi canh), spN/ref/*.png (anh tham chieu), ghi spN/exp/gate.json.
Kiem (tu dong, khong ton tin dung):
  1. MOI    : anh phai sinh SAU spN/exp/specs.json (bat loi lay nham anh cu trong project, vd anh Ayukiki 17/12)
  2. KHONG TRUNG: khong giong anh nao trong cac exp/neo cu (dHash) va khong giong chinh anh tham chieu
  3. KHONG PHAI ANH NGUOI KHAC: khop dac trung ORB+RANSAC voi anh listing -> neu khop dien tich lon = copy (loi 16/12)
  4. (--ai) nguoi duyet doc lap (Gemini): dung san pham, chu/logo bi AI be, ngon tay, vat chay mat, anh quang cao
Ket qua moi ung vien: PASS / WARN / FAIL (+ ly do). to_anh.py chi cho chon anh PASS/WARN."""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys

import cv2
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser()
ap.add_argument("sp_dir")
ap.add_argument("--listing", action="append", default=[], help="thu muc anh listing (anh*.jpg), lap duoc")
ap.add_argument("--ai", action="store_true", help="them buoc nguoi duyet Gemini (1 lan goi/canh)")
ap.add_argument("--cu", action="append", default=[], help="them thu muc anh cu de doi chieu trung")
a = ap.parse_args()
SP = os.path.abspath(a.sp_dir)
EXP = os.path.join(SP, "exp")
ORB = cv2.ORB_create(2500)
BF = cv2.BFMatcher(cv2.NORM_HAMMING)


def doc(p):
    try:
        b = np.fromfile(p, dtype=np.uint8)
        return cv2.imdecode(b, cv2.IMREAD_COLOR) if b.size else None
    except (OSError, cv2.error):
        return None


def dhash(im, n=16):
    g = cv2.resize(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (n + 1, n), interpolation=cv2.INTER_AREA)
    return (g[:, 1:] > g[:, :-1]).flatten()


def ham(x, y):
    return int(np.count_nonzero(x != y))


def feats(im):
    h, w = im.shape[:2]
    s = 960 / max(h, w)
    if s < 1:
        im = cv2.resize(im, (int(w * s), int(h * s)))
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    k, d = ORB.detectAndCompute(g, None)
    return im.shape[:2], k, d, g


def khop(f_cand, f_list):
    """Tra (so diem khop dung, ti le khung ung vien bi anh listing phu, tuong quan diem anh sau khi can chinh).
    Ban SAO that (ke ca cat/zoom/lam mo nen): tuong quan cao. Anh AI ve lai cung san pham: tuong quan thap."""
    (hc, wc), kc, dc, gc = f_cand
    (hl, wl), kl, dl, gl = f_list
    if dc is None or dl is None or len(kc) < 20 or len(kl) < 20:
        return 0, 0.0, 0.0
    ms = [m for m, n in (p for p in BF.knnMatch(dl, dc, k=2) if len(p) == 2) if m.distance < 0.72 * n.distance]
    if len(ms) < 12:
        return 0, 0.0, 0.0
    src = np.float32([kl[m.queryIdx].pt for m in ms]).reshape(-1, 1, 2)
    dst = np.float32([kc[m.trainIdx].pt for m in ms]).reshape(-1, 1, 2)
    H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
    if H is None:
        return 0, 0.0, 0.0
    inl = int(mask.sum())
    warp = cv2.warpPerspective(gl, H, (wc, hc))
    ph = cv2.warpPerspective(np.full((hl, wl), 255, np.uint8), H, (wc, hc))
    vung = ph > 250
    cover = float(vung.mean())
    if cover < 0.05:
        return inl, cover, 0.0
    x = cv2.GaussianBlur(warp, (0, 0), 2)[vung].astype(np.float32)
    y = cv2.GaussianBlur(gc, (0, 0), 2)[vung].astype(np.float32)
    if x.std() < 1 or y.std() < 1:
        return inl, cover, 0.0
    return inl, cover, float(np.corrcoef(x, y)[0, 1])

def hoi_gemini(lenh, anh):
    """Goi thang API Gemini (khong qua CLI vi CLI tu y goi cong cu). Khoa lay tu bien GEMINI_API_KEY, khong in ra."""
    import base64
    import urllib.request
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    parts = [{"text": lenh}] + [{"inline_data": {"mime_type": "image/png", "data": base64.b64encode(open(p, "rb").read()).decode()}} for p in anh]
    body = json.dumps({"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}).encode()
    import time
    models = os.environ.get("KIEM_MODELS", "gemini-3.5-flash-lite,gemini-3.5-flash").split(",")
    for lan, nghi in enumerate((0, 5, 20, 40)):  # lan le dung model du phong
        time.sleep(nghi)
        model = models[lan % len(models)]
        try:
            rq = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                        data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key})
            d = json.load(urllib.request.urlopen(rq, timeout=120))
            return json.loads(d["candidates"][0]["content"]["parts"][0]["text"])
        except Exception as e:  # 429/503/mang: nghi roi thu lai
            print("  AI loi:", model, str(e)[:100])
    return None

# ---- chuan bi du lieu doi chieu
specs = os.path.join(EXP, "specs.json")
t0 = os.path.getmtime(specs) if os.path.exists(specs) else 0
LUC = {s["name"]: s["luc"] for s in json.load(open(specs, encoding="utf-8")) if s.get("luc")} if os.path.exists(specs) else {}  # luc doi loi lenh TUNG CANH
cands = sorted(f for f in glob.glob(os.path.join(EXP, "*.png")) if os.path.basename(f)[:-4][-1:].isdigit())
if not cands:
    sys.exit("khong co ung vien nao trong " + EXP)
listing = []
for d in a.listing:
    for f in sorted(glob.glob(os.path.join(d, "anh*.jpg")) + glob.glob(os.path.join(d, "*.webp")) + glob.glob(os.path.join(d, "s*.webp"))):
        im = doc(f)
        if im is not None:
            listing.append((os.path.basename(f), feats(im)))
refs = [(os.path.basename(f), dhash(doc(f))) for f in sorted(glob.glob(os.path.join(SP, "ref", "*.png")))]
vao = os.path.dirname(os.path.dirname(SP))  # .../runs
cu_dirs = [os.path.join(vao, "**", "exp", "*.png"), os.path.join(vao, "**", "neo", "*.png")] + [os.path.join(d, "*.png") for d in a.cu]
cu = []
# nho dhash anh cu theo duong dan + gio sua + dung luong (doc lai 4.200 anh moi lan mat ~4 phut, 24/12)
NHO_F = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_dhash_cu.json")
try:
    NHO = json.load(open(NHO_F, encoding="utf-8"))
except (OSError, ValueError):
    NHO = {}
n_moi = 0
for pat in cu_dirs:
    for f in glob.glob(pat, recursive=True):
        if os.path.abspath(f).startswith(EXP) or os.path.getmtime(f) >= t0:
            continue  # chi so voi anh sinh TRUOC lan chay nay
        st = os.stat(f)
        khoa = os.path.abspath(f)
        dau = f"{st.st_mtime_ns}-{st.st_size}"
        if NHO.get(khoa, ["", ""])[0] != dau:
            im = doc(f)
            NHO[khoa] = [dau, "" if im is None else np.packbits(dhash(im)).tobytes().hex()]
            n_moi += 1
        if NHO[khoa][1]:
            cu.append((f, np.unpackbits(np.frombuffer(bytes.fromhex(NHO[khoa][1]), np.uint8))[:256].astype(bool)))
if n_moi:
    tam = f"{NHO_F}.{os.getpid()}"  # 2 lan kiem chay cung luc khong ghi do tep
    json.dump(NHO, open(tam, "w", encoding="utf-8"))
    os.replace(tam, NHO_F)
print(f"{len(cands)} ung vien | {len(listing)} anh listing | {len(cu)} anh cu doi chieu | {len(refs)} anh tham chieu")

kq = {}
for f in cands:
    ten = os.path.basename(f)[:-4]
    im = doc(f)
    lydo, muc = [], "PASS"
    if im is None:
        kq[ten] = {"muc": "FAIL", "ly_do": ["khong doc duoc"]}
        continue
    if os.path.getmtime(f) < LUC.get(os.path.basename(f)[:-5], t0):
        muc = "FAIL"; lydo.append("ANH CU: sinh truoc specs.json (lay nham anh project cu?)")
    h = dhash(im)
    for p, hc in cu:
        if ham(h, hc) <= 24:
            muc = "FAIL"; lydo.append(f"TRUNG anh cu {p}"); break
    for n, hr in refs:
        if ham(h, hr) <= 12:
            muc = "FAIL"; lydo.append(f"GIONG anh tham chieu {n} (chep lai?)"); break
    fc = feats(im)
    tot = (0, 0.0, 0.0, "")
    for n, fl in listing:
        inl, dt, cr = khop(fc, fl)
        if inl >= 15 and (cr, inl) > (tot[2], tot[0]):
            tot = (inl, dt, cr, n)
    inl, cov, cr, ten_l = tot
    if inl >= 15 and cov >= 0.12 and cr >= 0.80:
        muc = "FAIL"; lydo.append(f"COPY ANH LISTING {ten_l}: {inl} diem khop, phu {cov:.0%} khung, tuong quan {cr:.2f}")
    elif inl >= 15 and cov >= 0.12 and cr >= 0.60:
        if muc == "PASS":
            muc = "WARN"
        lydo.append(f"nghi lan anh listing {ten_l}: {inl} diem khop, phu {cov:.0%}, tuong quan {cr:.2f} (xem tay)")
    kq[ten] = {"muc": muc, "ly_do": lydo, "listing_max": [ten_l, inl, round(cov, 3), round(cr, 2)]}
# ---- nguoi duyet doc lap (tuy chon)
def hoi_canh(c):
    ok = [t for t in kq if t[:-1] == c and kq[t]["muc"] != "FAIL"]
    if not ok:
        return ok, None
    spec = next((s for s in json.load(open(specs, encoding="utf-8")) if s["name"] == c), {})
    anh = [os.path.join(SP, spec["refs"][0])] if spec.get("refs") else []
    anh += [os.path.join(EXP, t + ".png") for t in ok]
    lenh = ("Ban la nguoi KIEM ANH doc lap. Anh dau la ANH THAM CHIEU san pham that. Cac anh sau la ung vien AI tao cho canh: "
            + spec.get("prompt", "")[-260:] + "\nVoi MOI ung vien (ten: " + ", ".join(ok) + ") tra loi dung dinh dang JSON mot dong: "
            '{"ten":{"dung_sp":true/false,"chu_sai":true/false,"chu_mo_nho":true/false,"ngon_tay_bat_thuong":true/false,"vat_chay_xuyen":true/false,"cut_dau":true/false,'
            '"ghi_chu":"..."}}. dung_sp=hinh dang/mau/nhan khop anh tham chieu; chu_sai=chu/logo doc ra SAI ky tu so voi anh tham chieu; chu_mo_nho=chu chi MO/NHO, hoac dong chu phu RAT NHO (fine print) bi be - dieu nay binh thuong voi anh AI nen KHONG tinh la chu_sai. chu_sai CHI khi TEN THUONG HIEU, ten san pham hoac chu tieu de LON doc ra sai ky tu so voi anh tham chieu,'
            "tren san pham/nen KHAC voi anh tham chieu (vd ten thuong hieu doc ra sai chinh ta nhu GEROIA thay vi REROIA), be, doc khong ra. Hay DOC TUNG CHU thuong hieu tren san pham va so tung ky tu voi anh tham chieu. "
            "cut_dau=true khi trong anh co NGUOI MAU (thay than/vai/nguc cua mot nguoi dung hoac ngoi truoc may) ma dau hoac mat bi cat ra ngoai khung, bi che mat hoac khong co dau; "
            "KHONG tinh khi chi thay ban tay, canh tay, dui cua nguoi cam may. "
            "Chi in JSON, khong giai thich.")
    return ok, hoi_gemini(lenh, anh)


if a.ai:
    from concurrent.futures import ThreadPoolExecutor
    canh = sorted({t[:-1] for t in kq})
    with ThreadPoolExecutor(3) as ex:
        tra = dict(zip(canh, ex.map(hoi_canh, canh)))
    for c in canh:
        ok, js = tra[c]
        if not ok:
            continue
        if js is None:
            print("canh", c, "AI CHUA KIEM -> ha xuong WARN, phai xem tay chu/logo")
            for t in ok:
                kq[t]["muc"] = "WARN"
                kq[t]["ly_do"].append("AI CHUA KIEM (xem tay chu/logo)")
            continue
        if isinstance(js, list):  # model hay tra danh sach: [{"A1":{..}}, ...] hoac [{"ten":"A1",..}]
            gop = {}
            for x in js:
                if isinstance(x, dict):
                    if x.get("ten") in kq:
                        gop[x["ten"]] = x
                    else:
                        gop.update({k: v for k, v in x.items() if k in kq})
            js = gop
        spec_c = next((s for s in json.load(open(specs, encoding="utf-8")) if s["name"] == c), {})
        co_nguoi = "ref/nguoi.png" in spec_c.get("refs", [])  # 25/12: canh chi co tay (POV) hay bi bao nham cut_dau
        for t, v in js.items():
            if t not in kq or not isinstance(v, dict):
                continue
            xau = [k for k in ("chu_sai", "chu_mo_nho", "ngon_tay_bat_thuong", "vat_chay_xuyen", "cut_dau") if v.get(k)]
            if v.get("dung_sp") is False or "chu_sai" in xau or ("cut_dau" in xau and co_nguoi):  # chu/logo sai = loi 'san pham khong nhat quan'
                kq[t]["muc"] = "FAIL"
            elif xau and kq[t]["muc"] == "PASS":
                kq[t]["muc"] = "WARN"
            if v.get("dung_sp") is False:
                xau.insert(0, "sai san pham")
            if xau:
                kq[t]["ly_do"].append("AI: " + ", ".join(xau) + (" - " + v.get("ghi_chu", "") if v.get("ghi_chu") else ""))
            kq[t]["ai"] = v

json.dump(kq, open(os.path.join(EXP, "gate.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
dem = {"PASS": 0, "WARN": 0, "FAIL": 0}
for t, v in sorted(kq.items()):
    dem[v["muc"]] += 1
    print(f"{t:>4} {v['muc']:<4} {'; '.join(v['ly_do'])}  [max listing {v.get('listing_max')}]")
print(dem, "-> ghi", os.path.join(EXP, "gate.json"))
canh_het = [c for c in sorted({t[:-1] for t in kq}) if not any(kq[t]["muc"] != "FAIL" for t in kq if t[:-1] == c)]
if canh_het:
    print("CANH KHONG CON UNG VIEN DAT (tao lai):", " ".join(canh_het))
    sys.exit(3)










