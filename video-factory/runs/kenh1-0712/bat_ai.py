"""Bat nhan 'Noi dung do AI tao' o man mo ta TikTok va kiem lai (07/12). Dung: python -X utf8 bat_ai.py <thu muc anh>
Thoat 0 khi nhan AI da BAT (da dong bang), khac 0 neu khong chac."""
import re
import sys
import time

import uiautomator2 as u2

sys.stdout.reconfigure(encoding="utf-8")
d = u2.connect()
if d(text="Tùy chọn khác").exists(timeout=2):
    d(text="Tùy chọn khác").click()
elif d(text="Xem thêm").exists(timeout=2):  # 23/12: giao dien man dang moi ('Lien ket', 'Xem them'), nhan AI nam trong 'Xem them'
    d(text="Xem thêm").click()
else:
    sys.exit("khong thay 'Tuy chon khac' / 'Xem them' o man mo ta")
time.sleep(3)


def y_dong():
    # 24/12: linhlamai co them muc 'Len lich dang'/'Khai bao...' nen cong tac AI nam y~2208 thay vi 2060 -> do theo chu
    try:
        b = d(text="Nội dung do AI tạo").info["bounds"]
        return (b["top"] + b["bottom"]) // 2
    except Exception:
        return 2060


Y = y_dong()


def trang_thai():
    x = d.dump_hierarchy()
    i = x.find("Nội dung do AI tạo")
    if i < 0:
        return None
    m = re.search(r'checked="(true|false)"', x[i:i + 1500])
    if m:
        return m.group(1)
    # 23/12 giao dien moi: khong doc duoc checked -> xem mau cong tac (xanh ngoc = BAT, xam = TAT), tranh bam mu lam TAT nhan
    im = d.screenshot().convert("RGB")
    r, g, b = im.getpixel((900, Y))  # BAT: ranh xanh ngoc (32,213,236) ben trai num trang
    if g > 170 and b > 170 and r < 120:
        return "true"
    r, g, b = im.getpixel((955, Y))  # TAT: num trang ben trai, ranh xam ben phai
    return "false" if abs(r - g) < 25 and abs(g - b) < 25 and r < 235 else None


tt = trang_thai()
print("truoc:", tt)
if tt != "true":
    d.click(925, Y)
    time.sleep(2)
    tt = trang_thai()
    print("sau:", tt)
d.screenshot(sys.argv[1] + r"\nhan-ai.png")
if tt != "true":
    sys.exit("KHONG xac nhan duoc nhan AI BAT - xem nhan-ai.png")
# ngon ngu video: kenh_chinh2 mac dinh 'Nhat' -> doi sang Tieng Viet (07/12)
x = d.dump_hierarchy()
i = x.find("Chọn ngôn ngữ của video")
if i >= 0 and "Tiếng Việt" not in x[i:i + 800]:
    print("ngon ngu hien tai KHONG phai Tieng Viet -> doi")
    d(text="Chọn ngôn ngữ của video").click()
    time.sleep(3)
    for _ in range(15):
        if d(text="Tiếng Việt").exists(timeout=1):
            break
        d.swipe(540, 1900, 540, 1100, 0.4)
        time.sleep(0.8)
    else:
        sys.exit("khong thay Tieng Viet trong danh sach ngon ngu")
    d(text="Tiếng Việt").click()
    time.sleep(2)
    d.screenshot(sys.argv[1] + r"\ngon-ngu.png")
d.click(1003, 817)
time.sleep(1.5)
print("OK nhan AI BAT")
