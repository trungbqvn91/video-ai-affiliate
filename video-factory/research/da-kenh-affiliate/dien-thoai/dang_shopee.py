"""Dang Shopee Video tren Poco X3 qua uiautomator2 (Kich ban win, 03/12/2026).
Dung:  python -X utf8 dang_shopee.py chuan-bi --tk chinh|kep --video <mp4> --caption <file.txt> --anh <thu muc>
       python -X utf8 dang_shopee.py dang --anh <thu muc>        (bam nut Dang tren man dang dang mo, roi xoa file)
chuan-bi dung TRUOC nut Dang. Khong chup man hinh thu vien (anh ca nhan). Thay captcha -> DUNG, khong tu vuot.
Ma thoat: 0 dat; 2 sai tai khoan / khong chac; 3 captcha; 4 khong thay phan tu."""
import argparse
import io
import json
import os
import re
import subprocess
import sys
import time

import uiautomator2 as u2

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import an_toan  # 18/12: chot an toan

sys.stdout.reconfigure(encoding="utf-8")
PKG = "com.shopee.vn"


def R(ten):
    """id nam o goi chinh hoac plugin (com.shopee.vn.dfpluginshopee16:id/...)"""
    return r".*:id/" + ten


TEN_TK = {"chinh": "shopee_tk1", "kep": "shopee_tk2"}
USER = {"chinh": 0, "kep": 999}
HOP = {"chinh": "android.miui:id/app1", "kep": "android.miui:id/app2"}

ap = argparse.ArgumentParser()
ap.add_argument("buoc", choices=["chuan-bi", "man-dang", "dang"])
ap.add_argument("--tk", choices=["chinh", "kep"])
ap.add_argument("--video")
ap.add_argument("--caption")
ap.add_argument("--anh", required=True)
ap.add_argument("--ten-tk", help="ten dang nhap neu Trung da doi ten")
a = ap.parse_args()
os.makedirs(a.anh, exist_ok=True)
TRANG_THAI = os.path.join(a.anh, "trang-thai.json")
d = u2.connect()


def xml():
    return d.dump_hierarchy()


def captcha():
    x = xml().lower()
    if "captcha" in x or "kéo để hoàn thành" in x or "xác minh để tiếp tục" in x:
        d.screenshot(os.path.join(a.anh, "captcha.png"))
        print("CAPTCHA: dung lai, Trung tu keo tren dien thoai")
        sys.exit(3)


def bam(mo_ta, cho=15, **sel):
    captcha()
    el = d(**sel)
    if not el.wait(timeout=cho) and not (an_toan.dong_quang_cao(d) and el.wait(timeout=cho)):
        print("KHONG THAY", mo_ta, sel)
        d.screenshot(os.path.join(a.anh, "loi.png")) if "gallery" not in mo_ta else None
        sys.exit(4)
    el.click()
    time.sleep(2.5)


def mo_app(tk):
    d.screen_on()
    d.shell("input swipe 540 1900 540 500 200")
    for u in (0, 999):
        d.shell(f"am force-stop --user {u} {PKG}")
    time.sleep(1)
    d.shell(f"am start --user 0 -n {PKG}/com.shopee.app.biz.home.ui.home.HomeActivity")
    hop = d(resourceId=HOP[tk])
    if not hop.wait(timeout=10):
        if tk == "kep":
            print("Khong thay hop chon ung dung -> khong chac dang mo ban kep, dung")
            sys.exit(2)
    else:
        hop.click()
    time.sleep(8)


def kiem_tai_khoan(ten):
    for _ in range(3):
        if d(description="click me page icon").exists or d(text="Tôi").exists:
            break
        d.press("back")
        time.sleep(2)
    (d(text="Tôi") if d(text="Tôi").exists else d(description="click me page icon")).click()
    time.sleep(5)
    captcha()
    if not d(textContains=ten).wait(timeout=10):
        d.screenshot(os.path.join(a.anh, "sai-tk.png"))
        print("KHONG thay ten tai khoan", ten, "-> dung")
        sys.exit(2)
    print("dung tai khoan", ten)


def chuan_bi():
    assert a.tk and a.video and a.caption
    cap = open(a.caption, encoding="utf-8").read().strip()
    assert len(cap) <= 150, f"caption {len(cap)} > 150"
    dai = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", a.video],
                               capture_output=True, text=True).stdout.strip())
    u = USER[a.tk]
    ten_file = f"vf_{int(time.time())}_" + os.path.basename(a.video)  # 20/12: trung ten -> chon nham video
    dich = ("/sdcard" if u == 0 else f"/storage/emulated/{u}") + f"/DCIM/VideoFactory/{ten_file}"
    d.shell(f"mkdir -p {os.path.dirname(dich)}")
    d.push(a.video, dich)
    d.shell(f"am broadcast --user {u} -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file://{dich}")
    json.dump({"tk": a.tk, "file": dich, "user": u, "video": a.video, "dai": dai}, open(TRANG_THAI, "w", encoding="utf-8"))
    print("da chep", dich, f"{dai:.1f}s")
    mo_app(a.tk)
    kiem_tai_khoan(a.ten_tk or TEN_TK[a.tk])
    # 05/12: sau khi kiem tai khoan co luc dung san o trang ca nhan Shopee Video (nut "Dang video") thay vi trang "Toi" cu.
    if d(description="click to post video").wait(timeout=3):
        bam("nut Dang video (trang ca nhan)", description="click to post video")
    else:
        bam("tab Live & Video", text="Live & Video")
        time.sleep(6)
        nut = d(description="click top right create icon")
        for _ in range(4):
            if nut.wait(timeout=6):
                break
            d.press("back")  # popup diem danh
        bam("nut tao", description="click top right create icon")
    bam("gallery: Thu vien", resourceIdMatches=R("tv_gallery_entrance"))
    time.sleep(3)
    # LOC TAB "Video" roi chi nhan O DAU TIEN (hang 1, cot 1) co do dai khop. 03/12: chon "check gan nhat" da dinh nham anh chup man hinh.
    bam("gallery: tab Video", text="Video")
    time.sleep(3)
    muon = {f"00:{int(dai):02d}", f"00:{int(dai + 0.5):02d}"}  # app lam tron .5 len, round() cua Python ve so chan
    rong = d.window_size()[0] // 4
    ds_dur = sorted(d(resourceIdMatches=R("tv_duration")), key=lambda e: (e.info["bounds"]["top"], e.info["bounds"]["left"]))
    ds_chk = sorted(d(resourceIdMatches=R("check")), key=lambda e: (e.info["bounds"]["top"], e.info["bounds"]["left"]))
    if not ds_dur or not ds_chk:
        print("khong doc duoc thu vien")
        sys.exit(4)
    b, c = ds_dur[0].info["bounds"], ds_chk[0].info["bounds"]
    if not (b["right"] <= rong and c["right"] <= rong and 0 < b["top"] - c["top"] < rong * 1.1 and ds_dur[0].get_text() in muon):
        print("o dau tien khong khop: dai", ds_dur[0].get_text(), "muon", muon, b, c, "-> dung, khong chon nham")
        sys.exit(2)
    ds_chk[0].click()
    time.sleep(2)
    bam("gallery: tiep", resourceIdMatches=R("tv_pick_top_next"))
    time.sleep(5)
    bam("sua video: tiep", cho=40, resourceIdMatches=R("tv_compress"))
    man_dang(cap)


def man_dang(cap=None):
    cap = cap or open(a.caption, encoding="utf-8").read().strip()
    o_cap = d(resourceIdMatches=R("et_caption"))
    if not o_cap.wait(timeout=60):
        print("khong toi duoc man dang")
        sys.exit(4)
    o_cap.set_text(cap)
    time.sleep(2)
    nhan = d(resourceIdMatches=R("ai_generated_toggle"))
    nhan.click()  # lan dau sau khi go chi thu ban phim
    time.sleep(2)
    if not bat_roi():
        nhan.click()
        time.sleep(2)
    if not bat_roi():
        print("KHONG BAT DUOC nhan AI -> dung")
        d.screenshot(os.path.join(a.anh, "loi.png"))
        sys.exit(2)
    d.screenshot(os.path.join(a.anh, "man-dang.png"))
    print("SAN SANG (chua bam Dang). Xem", os.path.join(a.anh, "man-dang.png"))


def bat_roi():
    """Thuoc tinh checked cua app khong cap nhat -> doc mau diem anh trong cong tac (xanh = bat)."""
    b = d(resourceIdMatches=R("ai_generated_toggle")).info["bounds"]
    im = d.screenshot().convert("RGB").crop((b["left"], b["top"], b["right"], b["bottom"]))
    px = list(im.getdata())
    mau = sum(1 for r, g, bl in px if max(r, g, bl) - min(r, g, bl) > 70)
    return mau / len(px) > 0.15


def dang():
    tt = json.load(open(TRANG_THAI, encoding="utf-8"))
    if not d(resourceIdMatches=R("btn_post")).exists or not bat_roi():
        print("khong o man dang hoac nhan AI chua bat -> dung")
        sys.exit(2)
    bam("nut Dang", resourceIdMatches=R("btn_post"))
    # 05/12: ban cu bao xong va xoa file ca khi tai len loi (luu nhap) hoac nut Dang khong an -> nay phai thay ket qua moi coi la dat.
    bam_lai, yen, dat, ve_tin = False, 0, False, 0
    for i in range(60):
        time.sleep(6)
        captcha()
        an_toan.dong_quang_cao(d)  # 17/12: bang Diem danh che man -> bao 'khong xac nhan' oan
        x = xml()
        if "lỗi trong quá trình tải lên" in x:
            d.screenshot(os.path.join(a.anh, "sau-dang.png"))
            print("TAI LEN LOI (app luu ban nhap) -> CHUA DANG, giu file")
            sys.exit(5)
        if "Tải lên thành công" in x:
            dat = True
            break
        if d(resourceIdMatches=R("btn_post")).exists:
            if i >= 5 and not bam_lai:  # sau ~30 s van o man dang = cu bam chua an
                print("van o man dang -> bam Dang them 1 lan")
                bam("nut Dang", resourceIdMatches=R("btn_post"))
                bam_lai = True
            continue
        # 20/12: dang xong app nhay sang livestream, khong co tin hieu thanh cong -> ve bang tin du 90 s la coi nhu xong
        if d(text="Live & Video").exists:
            ve_tin = ve_tin or time.time()
            if time.time() - ve_tin >= 90:
                dat = True
                break
        yen = 0 if "Đang tải" in x else yen + 1
        if yen >= 5 and i >= 20:  # roi man dang, >= 2 phut, 30 s lien khong con thanh tai va khong bao loi
            dat = True
            break
    d.screenshot(os.path.join(a.anh, "sau-dang.png"))
    if not dat:
        print("KHONG XAC NHAN DUOC la da dang -> giu file, xem sau-dang.png")
        sys.exit(5)
    print("da roi man dang, khong bao loi (van phai doi chieu trang ca nhan)")
    d.shell(f"rm '{tt['file']}'")
    d.shell(f"am broadcast --user {tt['user']} -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file://{tt['file']}")
    print("da xoa file tren dien thoai; kiem anh sau-dang.png")


{"chuan-bi": chuan_bi, "man-dang": man_dang, "dang": dang}[a.buoc]()
