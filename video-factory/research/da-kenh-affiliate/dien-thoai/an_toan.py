"""CHOT AN TOAN dung chung khi dieu khien dien thoai (18/12/2026, Trung duyet).
- kiem(d): thay man MUA HANG / THANH TOAN -> thoat ra (chi bam Back / 'Khong, cam on') va dung, ma 6.
- dong_quang_cao(d): dong bang diem danh / thong bao bang Back, KHONG bao gio bam nut nhan thuong.
- la_nut_do(d, x, y): truoc khi bam theo toa do, xac nhan cho do dung la nut do cua TikTok.
Chay thu: python -X utf8 an_toan.py  (chi doc man hinh hien tai, khong bam)"""
import re
import sys
import time

# chi khop DUNG ca nhan nut (text/content-desc), tranh nham voi chu thuong trong caption
NUT_MUA = ("Mua ngay", "Đặt hàng", "Kích hoạt", "Tiếp tục thanh toán", "Thanh toán", "Đặt hàng ngay", "Mua với voucher")
DAU_QUANG_CAO = ("Điểm danh trong", "Bật thông báo", "để nhận tối đa")
MA_THANH_TOAN = 6


def man_mua(xml):
    """Tra ve nhan nut mua hang thay tren man hinh, hoac None."""
    for m in re.finditer(r'(?:text|content-desc)="([^"]*)"', xml):
        t = m.group(1).strip()
        for n in NUT_MUA:
            if t == n or t.startswith(n + " ") or t.startswith(n + "\n") or t.startswith(n + "&#10;"):
                return t
    return None


def thoat_man_mua(d):
    for _ in range(4):
        x = d.dump_hierarchy()
        if "Không, cảm ơn" in x:
            d(text="Không, cảm ơn").click()
        elif man_mua(x):
            d.press("back")
        else:
            return
        time.sleep(2)


def kiem(d, noi=""):
    nut = man_mua(d.dump_hierarchy())
    if nut:
        thoat_man_mua(d)
        print(f"CHOT AN TOAN: gap man mua hang ('{nut}') {noi} -> da thoat ra, DUNG. Kiem lai bang mat, khong co don nao duoc dat boi script.")
        sys.exit(MA_THANH_TOAN)


def dong_quang_cao(d, toi_da=3):
    """Tra ve so bang da dong."""
    n = 0
    for _ in range(toi_da):
        x = d.dump_hierarchy()
        if not any(k in x for k in DAU_QUANG_CAO):
            break
        d.press("back")
        n += 1
        time.sleep(2)
    if n:
        print(f"da dong {n} bang quang cao (Back)")
    return n


def mau_do(px):
    r, g, b = px[:3]
    return r > 200 and g < 110 and 40 < b < 160


def la_nut_do(d, x, y):
    """Nut 'Them'/'Dang' cua TikTok co nen do hong. Lay mau 2 ben chu (lech trai 90, phai 90)."""
    im = d.screenshot().convert("RGB")
    w, h = im.size
    diem = [(x - 90, y), (x + 90, y), (x - 90, y - 20), (x + 90, y + 20)]
    dat = sum(1 for px, py in diem if 0 <= px < w and 0 <= py < h and mau_do(im.getpixel((px, py))))
    return dat >= 3


if __name__ == "__main__":
    import uiautomator2 as u2
    sys.stdout.reconfigure(encoding="utf-8")
    d = u2.connect()
    x = d.dump_hierarchy()
    print("nut mua hang:", man_mua(x), "| quang cao:", [k for k in DAU_QUANG_CAO if k in x])
    print("tu kiem khop nhan:", man_mua('<a text="Mua ngay"/>'), "|", man_mua('<a content-desc="Kích hoạt&#10;Voucher"/>'), "|", man_mua('<a text="Ai mua ngay đi"/>'))
