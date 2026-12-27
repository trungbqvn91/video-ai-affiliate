"""23/12: tim vi tri nut 'Them' trong hop 'Them san pham?' thay cho toa do co dinh.
Hop nay khac nhau theo kenh/SP (kenh_chinh1 muc Thi truong: 2 nut, thap; kenh_chinh2: 3 nut, 'Them' o y~1255)
-> da bam truot 2 lan ngay 23/12. Cach tim: do cac duong ke ngang mau xam nhat trong vung trang cua hop;
nut 'Them' nam giua duong ke 1 va duong ke 2.
Thu: python -X utf8 nut_xac_nhan.py <anh.png>"""
import sys


def tim_y_them(img):
    """img: PIL.Image chup man hinh (1080 x ~2400). Tra y tam nut 'Them' hoac None."""
    im = img.convert("RGB")
    w, h = im.size
    x = int(w * 0.165)  # sat mep trai trong hop (hop ~x 155-925): tranh chu o giua cat ngang cot do
    px = im.load()

    def trang(y):
        r, g, b = px[x, y]
        return r > 243 and g > 243 and b > 243  # 26/12: diem vien sat duong ke = 245

    def ke(y):
        r, g, b = px[x, y]
        return 200 <= r <= 243 and abs(r - g) < 8 and abs(g - b) < 8

    # vung trang lien tuc dai nhat o nua giua man hinh = than hop thoai
    tot, bat_dau, dai = None, None, 0
    y = int(h * 0.3)
    while y < int(h * 0.8):
        if trang(y) or ke(y):
            y0 = y
            while y < int(h * 0.8) and (trang(y) or ke(y)):
                y += 1
            if y - y0 > dai:
                dai, bat_dau = y - y0, y0
        y += 1
    if not bat_dau or dai < 300 or dai > h * 0.45:
        return None
    # tren va duoi hop phai la nen toi (lop phu xam) -> khong nham voi trang trang binh thuong
    if max(px[x, bat_dau - 6]) > 190 or max(px[x, min(h - 1, bat_dau + dai + 6)]) > 190:
        return None
    ket, y = [], bat_dau
    while y < bat_dau + dai:
        if ke(y) and trang(y - 3) and trang(y + 4):
            ket.append(y)
            y += 10
        y += 1
    if len(ket) < 2:
        return None
    return (ket[0] + ket[1]) // 2


def tim_nut_them_do(img, x=881):
    """23/12: danh sach ket qua tim theo ID: tra list y tam cac nut 'Them' do (hong) tren cot x.
    SP het hang / 'Khong co san' khong co nut do (chi icon kinh lup) -> list rong."""
    im = img.convert("RGB")
    w, h = im.size
    px = im.load()

    def do(y):
        r, g, b = px[x - 90, y]
        return r > 220 and 20 < g < 90 and 50 < b < 120

    ra, y = [], int(h * 0.12)
    while y < int(h * 0.9):
        if do(y):
            y0 = y
            while y < h and do(y):
                y += 1
            if 50 <= y - y0 <= 120:
                ra.append((y0 + y) // 2)
        y += 1
    return ra


if __name__ == "__main__":
    from PIL import Image
    print(tim_y_them(Image.open(sys.argv[1])))
