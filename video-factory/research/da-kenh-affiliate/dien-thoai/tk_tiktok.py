"""Nhan/doi tai khoan TikTok tren Poco (26/12/2026). Dung chung cho dang_tiktok_dt.py va doi_tk.py.

TikTok luc lag hien "user<so>" thay ten kenh; moi kenh co 1 ma user co dinh (Trung 26/12: luu CA HAI dang).
So luu o ten_kenh.json: {kenh: {"ma": [ten + ma user], "hien_thi": ten hien thi tren dau ho so}}.
ten hien thi duoc ghi khi doc duoc dung ten kenh; gap user<so> la ma chua biet ma ten hien thi khop
DUY NHAT kenh can tim thi nhan va ghi them ma vao so."""
import json
import os
import re
import time
import xml.etree.ElementTree as ET

PKG = "com.ss.android.ugc.trill"
F = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ten_kenh.json")


def _so():
    return json.load(open(F, encoding="utf-8")) if os.path.exists(F) else {}


def _luu(so):
    json.dump(so, open(F + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(F + ".tmp", F)


def _nut(d):
    # doc bang XML that (26/12): regex "<node [^>]*>" vo khi chu tren man co dau ">"
    for n in ET.fromstring(d.dump_hierarchy().encode("utf-8")).iter("node"):
        yield n.get("text", ""), n.get("content-desc", ""), list(map(int, re.findall(r"\d+", n.get("bounds", "")))), n.get("clickable") == "true"


def _cac_ten(kenh):
    return [t.lower() for t in _so().get(kenh, {}).get("ma", [])] + [kenh.lower()]


def doc_ho_so(d, lan=8):
    """Mo tab Ho so -> (ten sau @, ten hien thi, khung ten hien thi). Khong doc duoc -> ('', '', None)."""
    for _ in range(lan):
        if d(text="Đăng ký TikTok").exists(timeout=1):
            d.click(1008, 157)
            time.sleep(2)
        d.click(972, 2200)
        time.sleep(2.5)
        # the "Tiep tuc chinh sua bai dang nay?" de len dau ho so -> VUOT bo, khong bam nut nao
        if d(textContains="Tiếp tục chỉnh sửa").exists(timeout=1):
            d.swipe(120, 230, 120, 30, 0.1)
            time.sleep(2.5)
        x = list(_nut(d))
        h = next(((t, a) for t, c, a, k in x if t.startswith("@") and len(t) > 1), None)
        if not h:
            continue
        ten = [(t, a) for t, c, a, k in x
               if t and k and not t.startswith("@") and a[0] == h[1][0] and 0 < h[1][1] - a[1] < 200]
        return h[0][1:], (ten[-1][0] if ten else ""), (ten[-1][1] if ten else None)
    return "", "", None


def dung_kenh(kenh, handle, hien_thi):
    """True neu ho so dang mo la kenh can tim; ghi them ten hien thi / ma user vao so."""
    if not handle:
        return False
    so = _so()
    muc = so.setdefault(kenh, {"ma": [], "hien_thi": ""})
    if handle.lower() in _cac_ten(kenh):
        if hien_thi and handle.lower() == kenh.lower() and muc.get("hien_thi") != hien_thi:
            muc["hien_thi"] = hien_thi
            _luu(so)
        return True
    trung = [k for k, v in so.items() if v.get("hien_thi") == hien_thi]
    if re.fullmatch(r"user\d{9,}", handle) and hien_thi and trung == [kenh]:
        muc["ma"].append(handle)
        _luu(so)
        print("ghi them ma moi cho @%s: %s (khop ten hien thi '%s')" % (kenh, handle, hien_thi))
        return True
    return False


def _bang(d, khung):
    """Mo bang 'Chuyen doi tai khoan': bam dung phan tu ten hien thi, khong bam toa do mu."""
    if khung:
        d.click((khung[0] + khung[2]) // 2, (khung[1] + khung[3]) // 2)
    return d(text="Chuyển đổi tài khoản").exists(timeout=8)


def chuyen(d, kenh):
    """Dam bao app dang o dung kenh. Tra ve (True, ghi chu) hoac (False, ly do)."""
    ly_do = "khong doc duoc ho so"
    for lan in range(3):
        if lan:  # lag: khoi dong lai app roi doc lai
            d.app_start(PKG, stop=True)
            time.sleep(10)
        handle, hien_thi, khung = doc_ho_so(d)
        if dung_kenh(kenh, handle, hien_thi):
            return True, "@" + handle
        if not handle:
            continue
        ly_do = "app dang o @%s" % handle
        if not _bang(d, khung):
            ly_do += ", khong mo duoc bang Chuyen doi tai khoan"
            d.press("back")
            continue
        ten = _cac_ten(kenh)
        dong = next((a for t, c, a, k in _nut(d) if k and c.lower() in ten), None)
        if dong is None:
            co = [c for t, c, a, k in _nut(d) if k and c and a[1] > 600]
            d.press("back")
            return False, "khong thay @%s trong bang tai khoan (co: %s) - khong tu dang nhap" % (kenh, co)
        d.click((dong[0] + dong[2]) // 2, (dong[1] + dong[3]) // 2)
        time.sleep(8)
        handle, hien_thi, khung = doc_ho_so(d, 10)
        if dung_kenh(kenh, handle, hien_thi):
            return True, "da chuyen sang @" + handle
        ly_do = "bam chuyen xong app van o @%s" % (handle or "?")
    return False, ly_do
