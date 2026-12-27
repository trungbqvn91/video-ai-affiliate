"""KHAO SAT SP truoc khi tao anh (Trung chot 19/12/2026).
Dung: python -X utf8 khao_sat_sp.py <thu muc run> <product_id> [...]   (dien thoai dang cam, kenh_chinh1)
Moi SP: thu gan gio theo ID -> mo trang chi tiet -> chup gallery, mo ta, lua chon vao <run>/khao-sat/<pid>-*.png.
Cong cu CHI chup; nguoi/Claude doc anh va ghi ket luan vao <run>/khao-sat/ket-luan.md (4 muc: gan gio, D x R x C,
diem danh gia + loi khach che, ton kho). Thieu muc nao thi loai SP TRUOC khi tao anh. Khong them SP, khong dang."""
import os
import subprocess
import sys
import time

import uiautomator2 as u2
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
H = os.path.dirname(os.path.abspath(__file__))
DT = os.path.join(H, "..", "da-kenh-affiliate", "dien-thoai")
RA = os.path.join(os.path.abspath(sys.argv[1]), "khao-sat")
os.makedirs(RA, exist_ok=True)
d = u2.connect()


def ghep(ims, cot, ten):
    w, h = 432, 960
    c = Image.new("RGB", (w * cot, h * ((len(ims) + cot - 1) // cot)), "white")
    for i, im in enumerate(ims):
        c.paste(im.resize((w, h)), (w * (i % cot), h * (i // cot)))
    c.save(os.path.join(RA, ten))


def dong_voucher():  # bang 'Voucher sap het han' tu bat, che anh va mo ta (19/12)
    for _ in range(3):
        if not d(textContains="Voucher c").exists:
            return
        d.press("back")
        time.sleep(1.5)


def chup_trang(pid):
    time.sleep(3)
    dong_voucher()
    anh = []
    for _ in range(8):
        anh.append(d.screenshot())
        d.swipe(900, 700, 150, 700, 0.15)
        time.sleep(1.0)
    ghep(anh, 4, pid + "-anh.png")
    mo_ta, mo_rong = [], False
    for _ in range(14):
        if not mo_rong:  # nut 'Xem them' CUA MO TA nam giua man; nut cua danh gia nam ben phai
            for i in range(d(text="Xem thêm").count):
                k = d(text="Xem thêm")[i].info["bounds"]
                if 350 < (k["left"] + k["right"]) / 2 < 750 and k["bottom"] < 2150:
                    d.click((k["left"] + k["right"]) // 2, (k["top"] + k["bottom"]) // 2)
                    mo_rong = True
                    time.sleep(2)
                    break
        mo_ta.append(d.screenshot())
        if mo_rong and d(textContains="Có thể bạn cũng thích").exists:
            break
        d.swipe(540, 1500, 540, 700, 0.3)  # khong vuot tu 1800: keo nham bang hoa hong len
        time.sleep(1.0)
    ghep(mo_ta, 5, pid + "-mota.png")
    o = d(textContains="lựa chọn")
    for _ in range(14):
        if o.exists:
            break
        d.swipe(540, 700, 540, 1900, 0.1)
        time.sleep(0.8)
    if o.exists:
        o.click()
        time.sleep(3)
        ghep([d.screenshot()], 1, pid + "-luachon.png")
        d.press("back")


for pid in sys.argv[2:]:
    r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(DT, "thu_sp_giu.py"), pid], cwd=DT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    thay = f"kenh_chinh1 {pid} THAY" in r.stdout
    print(pid, "GAN GIO: THAY" if thay else "GAN GIO: KHONG THAY/LOI -> loai hoac thu lai", flush=True)
    if not thay:
        continue
    d.screenshot(os.path.join(RA, pid + "-gio.png"))
    d.click(700, 420)  # cham TEN san pham moi mo trang chi tiet (cham anh khong mo)
    time.sleep(8)
    chup_trang(pid)
    d.press("back")
    print(pid, "da chup ->", RA, flush=True)
