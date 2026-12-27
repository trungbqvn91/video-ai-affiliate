"""Dang TikTok (kenh dang nhap san tren app) bang Poco X3 qua uiautomator2 - Kich ban win 06/12/2026.
Dung:
  python -X utf8 dang_tiktok_dt.py chuan-bi --video <mp4> --caption <file.txt> --san-pham "<tu khoa tim trong trung bay>" --ten-hien-thi "<=30 ky tu, khong dau +" --anh <thu muc> [--giu-nhac]
  python -X utf8 dang_tiktok_dt.py dang --anh <thu muc>      (bam Dang tren man dang mo, xoa file tren dien thoai)
chuan-bi dung TRUOC nut Dang va chup man 'man-dang.png' (man mo ta - khong phai thu vien) de nguoi/Claude xem.
KHONG chup man hinh thu vien anh (anh ca nhan). San pham phai co san trong trung bay (them_tap.py tren web truoc).
Ma thoat: 0 dat; 2 khong tim thay san pham/o dau; 3 captcha/dang nhap; 4 khong thay phan tu.
Chi tiet + toa do: web-playbooks/sites/google-flow/field-notes/2026-12-06-dang-tiktok-bang-dien-thoai-poco.md, QUY-TRINH-DANG-TIKTOK-DIEN-THOAI.md"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

import uiautomator2 as u2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import an_toan  # 18/12: chot an toan (man mua hang, quang cao, nut do)

sys.stdout.reconfigure(encoding="utf-8")
PKG = "com.ss.android.ugc.trill"
KHO = "/sdcard/DCIM/VideoFactory"

ap = argparse.ArgumentParser()
ap.add_argument("buoc", choices=["chuan-bi", "gan-sp", "dang"])
ap.add_argument("--hang", type=int, choices=[1, 2], default=1, help="(bo, 08/12 thay bang --khop)")
ap.add_argument("--khop", help="(khong dung duoc: danh sach la web nhung)")
ap.add_argument("--nut-y", help="08/12 BAT BUOC de bam: toa do y nut Them cua dong SP DUNG, lay sau khi XEM cho-chon-sp.png")
ap.add_argument("--video")
ap.add_argument("--caption")
ap.add_argument("--san-pham")
ap.add_argument("--tai-khoan", help="@ten tai khoan TikTok PHAI dang dang nhap tren app (vd kenh_chinh1); sai thi dung")
ap.add_argument("--ten-hien-thi")
ap.add_argument("--link-pid", help="product_id: dan link san pham vao o tim kiem truoc khi bam Them (gan-sp)")
ap.add_argument("--tu-dong-nut", action="store_true", help="23/12: tim theo ID ra dung 1 nut Them do thi tu bam (hang_doi dung); khong co co nay = dung o cho-chon-sp nhu cu")
ap.add_argument("--thi-truong", action="store_true", help="SP lay tu muc 'Thi truong san pham' (chua co trong trung bay): hop thoai xac nhan thap hon")
ap.add_argument("--anh", required=True)
ap.add_argument("--giu-nhac", action="store_true", help="khong bo nhac TikTok tu gan (mac dinh BO)")
ap.add_argument("--nhac-id", help="08/12: gan nhac theo ID (kenh2/kenh3): mo trang nhac -> Su dung am thanh, tieng goc 0")
ap.add_argument("--dung-sua",action="store_true", help="dung o man chinh sua (sau 'Tiep' dau) de do/gan nhac")
ap.add_argument("--khong-sp", action="store_true", help="kenh chua co gio (kenh_phu4, kenh_ca_nhan): bo buoc gan san pham, dung o man mo ta (07/12)")
ap.add_argument("--nhac-nen", help="18/12: goi-y = giu bai TikTok goi y lam NEN nho; giong goc giu 100")
ap.add_argument("--am-luong-nhac", type=float, default=13, help="thang 0-200 cua TikTok (giong = 100)")
a = ap.parse_args()
os.makedirs(a.anh, exist_ok=True)
TT = os.path.join(a.anh, "trang-thai.json")
d = u2.connect()

# 25/12: ghi moi lan cho vao gio.jsonl (dong lenh, giay cho, giay tu dau buoc) de biet cho nao phi; khong doi cach chay
_BD, _ngu = time.time(), time.sleep


def _ngu_ghi(giay):
    g = sys._getframe(1)
    if g.f_code.co_filename == __file__:
        with open(os.path.join(a.anh, "gio.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"buoc": a.buoc, "dong": g.f_lineno, "cho": giay, "luc": round(time.time() - _BD, 1)}) + "\n")
    _ngu(giay)


time.sleep = _ngu_ghi


def adb(*args):
    return subprocess.run(["adb", *args], capture_output=True, text=True, encoding="utf-8").stdout


def co_chu(chu):
    return d(text=chu).exists(timeout=1)


def doi(chu, giay=15):
    t = time.time()
    while time.time() - t < giay:
        if co_chu(chu):
            return True
        time.sleep(0.7)
    return False


def thoat(ma, msg):
    print(msg)
    sys.exit(ma)


def xoa_file(ten):
    adb("shell", "rm", f"{KHO}/{ten}")
    adb("shell", "am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE", "-d", f"file://{KHO}/{ten}")


def byte_gui():
    """Tong byte dien thoai da GUI qua wifi (ca may, khong rieng TikTok); None neu khong doc duoc."""
    m = re.search(r"wlan0:\s*((?:\d+\s+){9})", adb("shell", "cat", "/proc/net/dev"))
    return int(m.group(1).split()[8]) if m else None


def cho_tai_len(giay, goc, co_file):
    """Van cho DU `giay` nhu cu, dong thoi ghi byte da gui vao tai-len.jsonl. Doi chieu vai bai khop roi moi rut ngan."""
    # 26/12: video 17 MB chua tai xong sau 60 s thi bi bai ke cat ngang (len muon 15 phut). Het `giay` ma may
    # CON dang gui (> 150 KB trong 10 s gan nhat) thi cho tiep, toi da 240 s. Byte da gui khong dung lam moc
    # "du" vi TikTok tai truoc mot phan ngay o man dang.
    t0, moc = time.time(), []
    while True:
        s, n = time.time() - t0, byte_gui()
        with open(os.path.join(a.anh, "tai-len.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"s": round(s, 1), "gui": n - goc if n and goc else None, "video": co_file}) + "\n")
        moc.append((s, n or 0))
        cu = [v for t, v in moc if t <= s - 10]
        if s >= 240 or (s >= giay and not (n and cu and n - cu[-1] > 150_000)):
            break
        _ngu(2)


def dat_am_luong():
    """Tu man chinh sua (chip nhac o tren): giong goc 100, nhac nen nho. Sai thi dung."""
    d.click(520, 256)
    time.sleep(3.5)
    d(text="Âm lượng").click()
    time.sleep(2.5)
    d.click(int(61 + 975 * a.am_luong_nhac / 200), 2008)  # thanh 'Am thanh'
    time.sleep(2)
    so = re.findall(r'text="(\d+\.\d)"', d.dump_hierarchy())
    d.screenshot(os.path.join(a.anh, "am-luong.png"))
    if len(so) < 2 or float(so[0]) != 100.0 or not 0 < float(so[1]) <= 25:
        thoat(4, f"am luong khong dung (Goc/Nhac = {so}) - xem am-luong.png")
    print("nhac nen | Goc/Nhac =", so)
    d(text="Xong").click()
    time.sleep(1.5)
    d.click(540, 600)
    time.sleep(1.5)


if a.buoc == "dang":
    st = json.load(open(TT, encoding="utf-8"))
    if not (co_chu("Thêm liên kết") or co_chu("Liên kết")) or not d(text="Đăng").exists:
        thoat(4, "Khong o man mo ta (khong thay 'Them lien ket'/'Dang') - dung")
    goc = byte_gui()
    d(text="Đăng").click()
    time.sleep(12)
    if d(text="Bật thông báo").exists(timeout=2):
        d.click(930, 1426)  # X cua hop 'Bat thong bao'
    # 18/12: con o man mo ta / bao loi / luu nhap -> CHUA chac da dang, GIU file, khong tu bam lai (tranh dang trung)
    x = d.dump_hierarchy()
    if (d(text="Đăng").exists and d(text="Nháp").exists) or "đã lưu vào bản nháp" in x.lower() or "Tải lên thất bại" in x or "Không thể đăng" in x:
        d.screenshot(os.path.join(a.anh, "sau-dang.png"))
        thoat(5, "KHONG XAC NHAN DUOC da dang (con man mo ta / loi / ban nhap) -> giu file, xem sau-dang.png, kiem ho so truoc khi dang lai")
    cho_tai_len(60, goc, os.path.getsize(st["video"]) if os.path.exists(st["video"]) else None)  # 18/12: cho TAI LEN xong; chuan-bi ke tiep khoi dong lai app se cat ngang (mat bai #17)
    xoa_file(st["file_may"])
    st["da_bam_dang"] = time.strftime("%T")
    json.dump(st, open(TT, "w", encoding="utf-8"), ensure_ascii=False)
    thoat(0, "da bam Dang + xoa file tren dien thoai. BAT BUOC doi chieu ho so/MCP tiktok-buz truoc khi ghi DA DANG.")

if a.buoc == "gan-sp":
    if not a.ten_hien_thi or len(a.ten_hien_thi) > 30 or "+" in a.ten_hien_thi:
        thoat(2, "can --ten-hien-thi <=30 ky tu, khong co dau '+'")
    if a.link_pid:  # 08/12: luon tim theo ID khi co. (cu: CHI cho SP moi (chua trong trung bay): tim theo link chi quet Thi truong. 07/12: dan link san pham vao o tim kiem -> app tra dung 1 san pham (da thu that tren kenh_chinh2)
        e = d(className="android.widget.EditText")
        if not e.exists(timeout=3):
            thoat(4, "khong thay o tim kiem de dan link")
        e.click()
        time.sleep(1)
        d.send_keys(a.link_pid, clear=True)  # 08/12 Trung: tim theo ID (so tran), khong dan link
        time.sleep(1)
        d.press("enter")
        time.sleep(6)
        d.screenshot(os.path.join(a.anh, "tim-theo-link.png"))
        if d(text="Không tìm thấy sản phẩm").exists(timeout=2):
            # SP da nam trong trung bay -> tim theo link chi quet Thi truong -> tim theo ten (trung bay hien truoc, hang 1)
            if not a.san_pham:
                thoat(4, "link khong ra SP va khong co --san-pham de tim theo ten")
            d.send_keys(a.san_pham, clear=True)
            time.sleep(1)
            d.press("enter")
            time.sleep(6)
            d.screenshot(os.path.join(a.anh, "tim-theo-ten.png"))
    # 08/12 LOI GAN NHAM: bam 'Them' theo toa do hang 1 -> gan quat GOOJODOQ vao video Moji. Tu nay BAT BUOC --khop:
    # tim dong co TEN chua tu khoa, bam nut 'Them' cung hang do; khong thay -> DUNG, khong bam gi.
    # 08/12: danh sach SP la trang web nhung -> uiautomator KHONG doc duoc ten. Cach chong gan nham:
    # chay lan 1 KHONG co --nut-y -> chup cho-chon-sp.png roi DUNG; nguoi/Claude XEM ANH doi chieu ten + hinh voi SP dung,
    # roi chay lai voi --nut-y <toa do y nut 'Them' cua DUNG dong do>.
    d.screenshot(os.path.join(a.anh, "cho-chon-sp.png"))
    if not a.nut_y and a.link_pid and a.tu_dong_nut:  # CHI khi goi co --tu-dong-nut (hang_doi); thu_sp_giu can dung o buoc xem anh
        # 23/12: tim theo SO ID ra dung 1 dong -> tu do nut do 'Them' (khop 8/8 anh ngay 23/12). 0 nut = het hang/khong co san -> dung.
        from nut_xac_nhan import tim_nut_them_do
        ys = tim_nut_them_do(d.screenshot())
        if not ys:
            thoat(6, "KHONG co nut 'Them' do (SP het hang / 'Khong co san'?) -> xem cho-chon-sp.png, KHONG lam/dang SP nay")
        if len(ys) == 1:
            a.nut_y = str(ys[0])
            print("tu do nut Them y =", a.nut_y, "(1 ket qua theo ID) - van doi chieu cho-chon-sp.png sau khi dang")
    if not a.nut_y:
        thoat(5, "DA CHUP cho-chon-sp.png - XEM ANH, doi chieu ten/hinh SP, roi chay lai gan-sp voi --nut-y <y nut Them dung dong>")
    nut = (881, int(a.nut_y))
    an_toan.kiem(d, "truoc khi bam Them")
    if not an_toan.la_nut_do(d, *nut):
        d.screenshot(os.path.join(a.anh, "cho-chon-sp.png"))
        thoat(4, "cho --nut-y khong phai nut do 'Them' (bo cuc da doi?) -> khong bam; xem lai cho-chon-sp.png")
    d.click(*nut)
    time.sleep(3)
    an_toan.kiem(d, "sau khi bam Them")
    # 23/12: hop 'Them san pham?' doi bo cuc theo kenh/SP (2 hay 3 nut) -> do duong ke tren anh de tim nut 'Them';
    # khong do duoc moi dung toa do cu (--thi-truong: 1322, mac dinh 1255)
    from nut_xac_nhan import tim_y_them
    hop = d.screenshot()
    hop.save(os.path.join(a.anh, "hop-xac-nhan.png"))
    y_them = tim_y_them(hop)
    print("nut Them trong hop xac nhan:", y_them if y_them else "khong do duoc -> toa do cu")
    d.click(540, y_them or (1322 if a.thi_truong else 1255))
    time.sleep(4)
    # 07/12: man doi ten thanh trang web 'Them san pham': dump chi lo O NHAP, nut 'Them' khong co chu -> nhan bang o nhap + toa do
    if not (doi("Đổi tên sản phẩm", 6) or d(className="android.widget.EditText").exists(timeout=6)):
        thoat(4, "khong toi duoc man doi ten san pham")
    d.click(500, 977)
    time.sleep(1)
    d.send_keys(a.ten_hien_thi, clear=True)
    time.sleep(1)
    d.click(990, 2185)  # dau tick ban phim
    time.sleep(2.5)
    if d(text="Thêm").exists(timeout=1):
        d(text="Thêm").click()  # nut Them duoi cung (giao dien cu)
    else:
        d.click(540, 2160)  # giao dien web moi
    time.sleep(4)
    if not (doi("Thêm liên kết", 8) or co_chu("Liên kết")) or not d(text="Đăng").exists:
        thoat(4, "khong ve duoc man mo ta sau khi gan san pham")
    d.screenshot(os.path.join(a.anh, "man-dang.png"))
    print("SAN SANG (chua bam Dang). Xem", os.path.join(a.anh, "man-dang.png"), "- kiem caption, the san pham, nhan AI (sheet-ai.png)")
    sys.exit(0)

# ---- chuan-bi ----
for k in ("video", "caption", "san_pham", "tai_khoan"):
    if k == "san_pham" and a.khong_sp:
        continue
    if not getattr(a, k):
        thoat(2, f"thieu --{k.replace('_', '-')}")
ten_file = f"vf_{int(time.time())}_" + os.path.basename(a.video)  # 20/12: trung ten -> chon nham video
adb("shell", "mkdir", "-p", KHO)
print(adb("push", a.video, f"{KHO}/{ten_file}").strip())
adb("shell", "touch", f"{KHO}/{ten_file}")  # 09/12: adb push giu mtime file goc -> bo chon video xep theo ngay sua chon nham video dung sau (LRP ra khan lau)
adb("shell", "am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE", "-d", f"file://{KHO}/{ten_file}")
time.sleep(2)
moi = adb("shell", "content query --uri content://media/external/video/media --projection _display_name --sort 'date_added DESC'").splitlines()
if not moi or ten_file not in moi[0]:
    thoat(2, "file moi khong phai video moi nhat trong thu vien - dung (tranh chon nham anh ca nhan)")

d.screen_on()
d.app_start(PKG, stop=True)
time.sleep(8)
an_toan.dong_quang_cao(d)
an_toan.kiem(d, "luc mo app")
# BAT BUOC dung tai khoan (Trung 06/12): doc @ten tren tab Ho so, sai thi DUNG, khong dang
import tk_tiktok  # 26/12: nhan ca ten kenh lan user<so> (TikTok lag), mo bang tai khoan theo phan tu
dat, ghi_chu = tk_tiktok.chuyen(d, a.tai_khoan)
if not dat:
    thoat(2, f"SAI TAI KHOAN: {ghi_chu}, can @{a.tai_khoan} - dung, khong dang (xoa file {ten_file} tren may bang tay neu can)")
print(ghi_chu)
print("dung tai khoan @" + a.tai_khoan)
if a.nhac_id:
    # 08/12: nhac kenh2/kenh3 theo ID. Ten nhac tren APP KHAC tren web (vd web "am thanh goc - LUU LEE NINH HIEP"
    # = app "Kho Giu Chan Thanh (SS Remix #1)"), va trong Favorites app co the co BAI KHAC cung ten (276 vs 131,9K bai dang)
    # -> mo trang nhac dung ID -> 'Su dung am thanh' -> camera da nap dung nhac (tieng goc tu ve 0).
    for _ in range(3):
        adb("shell", "am", "start", "-a", "android.intent.action.VIEW", "-d",
            f"https://www.tiktok.com/music/original-sound-{a.nhac_id}", PKG)
        time.sleep(8)
        if d(text="Thử lại").exists(timeout=2):
            d(text="Thử lại").click()
            time.sleep(6)
        if d(text="Sử dụng âm thanh").exists(timeout=5):
            break
    else:
        thoat(4, "khong mo duoc trang nhac theo ID")
    d.screenshot(os.path.join(a.anh, "trang-nhac.png"))
    print("trang nhac:", [t for t in re.findall(r'text="([^"]+)"', d.dump_hierarchy())][:14])
    d(text="Sử dụng âm thanh").click()
    if not doi("CAMERA", 10):
        thoat(4, "khong toi camera sau 'Su dung am thanh'")
else:
    d.click(540, 2190)  # nut '+'
    if not doi("TẠO", 10) and not doi("CAMERA", 5):
        thoat(4, "khong thay man tao video")
time.sleep(1.5)
# 15/12: man camera kenh_chinh2 (che do ANH, nut Thêm âm thanh o giua tren): o thu vien nam goc TRAI duoi (94,2170); (910,1890) o day la o HIEU UNG (kem am thanh ngau nhien)
if not a.nhac_id and d(text="Thêm âm thanh").exists(timeout=2) and d(text="ẢNH").exists(timeout=1):
    d.click(94, 2170)
else:
    d.click(910, 1890)  # o thu vien (tai len)
if not doi("Gần đây", 10):
    thoat(4, "khong mo duoc thu vien")
# 24/12: banner 'Tong ket nam 2026' day tab xuong (274 -> 406), bam 274 mo trang quang cao -> tim tab theo chu
if d(text="Video", className="android.widget.TextView").exists(timeout=2):
    d(text="Video", className="android.widget.TextView").click()
else:
    d.click(556, 274)   # tab Video
time.sleep(2.5)
d.click(200, 600)   # o dau tien = video moi nhat (da kiem bang MediaStore)
time.sleep(2.5)
d(text="Tiếp").click()
time.sleep(5)
if a.dung_sua:  # 08/12: do giao dien chon nhac (kenh2/kenh3 can dung bai trong Favorites)
    d.screenshot(os.path.join(a.anh, "man-sua.png"))
    open(os.path.join(a.anh, "man-sua.xml"), "w", encoding="utf-8").write(d.dump_hierarchy())
    thoat(0, "DUNG o man chinh sua (man-sua.png/.xml)")
if a.nhac_id:  # kiem am luong: Goc phai 0, Am thanh > 0
    d.click(520, 256)
    time.sleep(3)
    d(text="Âm lượng").click()
    time.sleep(2.5)
    x = d.dump_hierarchy()
    so = re.findall(r'text="(\d+\.\d)"', x)
    d.screenshot(os.path.join(a.anh, "am-luong.png"))
    if len(so) < 2 or float(so[0]) != 0.0 or float(so[1]) <= 0:
        thoat(4, f"am luong khong dung (Goc/Am thanh = {so}) - xem am-luong.png")
    d(text="Xong").click()
    time.sleep(1.5)
    d.click(540, 600)  # dong bang nhac
    time.sleep(1.5)
elif a.nhac_nen and a.nhac_nen.startswith("yt:"):  # 18/12: bai Tet da luu trong Yeu thich, chon theo TEN (vd --nhac-nen "yt:Chuc mung")
    ten = a.nhac_nen[3:]
    chip = d(text="Thêm âm thanh")
    if chip.exists(timeout=3):
        chip.click()
    else:  # TikTok tu gan bai khac -> bam vao ten bai tren chip de mo bang nhac
        d.click(470, 256)
    time.sleep(3)
    if not d(text="Yêu thích").exists(timeout=8):
        thoat(4, "khong mo duoc bang nhac")
    d(text="Yêu thích").click()
    r = d(textContains=ten)
    if not r.exists(timeout=10):
        d.screenshot(os.path.join(a.anh, "nhac-sai.png"))
        thoat(4, "khong thay bai trong Yeu thich - xem nhac-sai.png")
    r[0].click()
    time.sleep(4)
    d.click(540, 600)  # dong bang
    time.sleep(3)
    d.screenshot(os.path.join(a.anh, "nhac-goi-y.png"))
    if not d(textContains=ten).exists(timeout=3):
        d.screenshot(os.path.join(a.anh, "nhac-sai.png"))
        thoat(4, "chip nhac khong dung bai can chon - xem nhac-sai.png")
    dat_am_luong()
elif a.nhac_nen:  # 18/12 Trung: chua luu san bai chinh xac thi dung luon bai TikTok goi y, keo nho. PHAI lam TRUOC khi gan gio.
    trong = d(text="Thêm âm thanh")
    if trong.exists(timeout=3):  # chua co bai nao -> chon bai dau tab Goi y (toi 3 lan, cho danh sach tai)
        for lan in range(3):
            trong.click()
            r = d(textContains="Bài đăng của")  # bam theo DONG CHU (toa do khong an)
            co = r.exists(timeout=12)
            print("lan", lan + 1, "danh sach goi y:", co)
            if co:
                time.sleep(2)
                r[0].click()
                time.sleep(5)
            d.click(540, 600)  # dong bang
            time.sleep(3)
            if not trong.exists(timeout=2):
                break
        else:
            d.screenshot(os.path.join(a.anh, "nhac-sai.png"))
            thoat(4, "khong chon duoc bai goi y - xem nhac-sai.png")
    d.screenshot(os.path.join(a.anh, "nhac-goi-y.png"))  # man chinh sua: ten bai tren chip
    print("bai nhac:", [t for t in re.findall(r'text="([^"]+)"', d.dump_hierarchy())][:2])
    dat_am_luong()
elif not a.giu_nhac and not d(text="Thêm âm thanh").exists(timeout=2):  # co nhac tu gan -> chip khong con la 'Them am thanh'
    # 18/12: dau X nam ngay sau ten bai (vi tri doi theo do dai ten) -> do theo bounds cua ten, roi KIEM da bo
    m = re.search(r'text="[^"]+"[^>]*?bounds="\[\d+,(2\d\d)\]\[(\d+),\d+\]"', d.dump_hierarchy())
    d.click(int(m.group(2)) + 70 if m else 750, 256)
    time.sleep(2)
    if not d(text="Thêm âm thanh").exists(timeout=3):
        d.screenshot(os.path.join(a.anh, "nhac-sai.png"))
        thoat(4, "khong bo duoc nhac tu gan - xem nhac-sai.png")
d(text="Tiếp").click()
# 25/12: thay cho cung 5 s; hai chu nay chi co o man mo ta -> thay la lam ngay (kenh_phu1 khong con cho het 12 s)
d(textMatches="^(Thêm liên kết|Liên kết)$").wait(timeout=6 if a.khong_sp else 17)
time.sleep(1)
if not co_chu("Thêm liên kết") and not co_chu("Liên kết") and not (a.khong_sp and co_chu("Xem thêm")):  # 08/12 kenh_phu1: giao dien "Lien ket"/"Xem them"
     # kenh chua co gio (kenh_phu4): 'Lien ket' mo + 'Xem them' thay 'Tuy chon khac'
    thoat(4, "khong toi duoc man mo ta")
# caption
d.click(300, 400)
time.sleep(1.5)
d.send_keys(open(a.caption, encoding="utf-8").read().strip() + " ", clear=True)  # 16/12: thieu dau cach -> TikTok tu doi hashtag cuoi
time.sleep(1.5)
if "mInputShown=true" in d.shell("dumpsys input_method").output:
    d.press("back")
    time.sleep(1)
# nhan AI (giao dien 'Xem them' -> bo qua o day, bat bang bat_ai.py truoc khi Dang)
if d(text="Tùy chọn khác").exists(timeout=2):
    d(text="Tùy chọn khác").click()
    time.sleep(2.5)
    # 18/12: vi tri nut AI khac nhau giua cac tai khoan (kenh_phu4 y=2209, toa do cu 2060 trung muc quang cao) -> tim theo chu
    ai = d(text="Nội dung do AI tạo")
    if not ai.exists(timeout=3):
        thoat(4, "khong thay nut 'Noi dung do AI tao' - dung, khong dang")
    b = ai.info["bounds"]
    d.click(925, (b["top"] + b["bottom"]) // 2)  # mac dinh TAT -> bam la BAT
    time.sleep(1.5)
    d.screenshot(os.path.join(a.anh, "sheet-ai.png"))  # man 'Tuy chon khac' (khong phai thu vien)
    d.click(1003, 817)  # dong bang
    time.sleep(1.5)
if a.khong_sp:
    json.dump({"file_may": ten_file, "video": a.video, "da_chuan_bi": time.strftime("%T")}, open(TT, "w", encoding="utf-8"), ensure_ascii=False)
    d.screenshot(os.path.join(a.anh, "man-dang.png"))
    thoat(0, "SAN SANG khong SP (chua bam Dang). Xem " + os.path.join(a.anh, "man-dang.png") + " roi chay bat_ai.py + dang")
# san pham
(d(text="Thêm liên kết") if d(text="Thêm liên kết").exists(timeout=2) else d(text="Liên kết")).click()
time.sleep(3)
thay = d(textContains="Thay thế âm thanh")
if thay.exists(timeout=2):  # 18/12 kenh_chinh2: tai khoan chi gan gio voi AM THANH THUONG MAI
    b = thay.info["bounds"]
    d.click(b["left"] + 310, b["bottom"] - 25)  # TikTok tu thay bang bai thuong mai, ve man chinh sua
    time.sleep(8)
    print("thay am thanh thuong mai:", re.findall(r'text="([^"]+)"', d.dump_hierarchy())[:3])
    dat_am_luong()
    d(text="Tiếp").click()
    time.sleep(6)
    (d(text="Thêm liên kết") if d(text="Thêm liên kết").exists(timeout=3) else d(text="Liên kết")).click()
    time.sleep(3)
    if thay.exists(timeout=2):
        thoat(4, "van bi chan gan san pham vi am thanh")
d(text="Sản phẩm").click()
time.sleep(1)  # 25/12: truoc cho cung 4 s; doi() tu nhan khi o tim kiem hien ra
if doi("Tìm kiếm sản phẩm", 13):
    time.sleep(1.5)
    # 26/12: hop 'Bao dam hoa hong trong 30 ngay' (chi thong bao) truot len che o tim, moi tai khoan 1 lan
    if d(textContains="Bảo đảm hoa hồng").exists(timeout=1) and d(text="Đã hiểu").exists:
        d(text="Đã hiểu").click()
        time.sleep(1.5)
    d(text="Tìm kiếm sản phẩm").click()
else:
    d.click(580, 305)  # o tim kiem (toa do du phong)
time.sleep(2.5)
if d(textContains="Bảo đảm hoa hồng").exists(timeout=1) and d(text="Đã hiểu").exists:  # 27/12: hop truot len MUON, sau lan kiem dau
    d(text="Đã hiểu").click()
    time.sleep(1.5)
if d(text="Tìm kiếm sản phẩm").exists(timeout=1):  # van o trang dau, chua sang trang tim kiem -> bam lai
    d(text="Tìm kiếm sản phẩm").click()
    time.sleep(2.5)
d.send_keys(a.san_pham, clear=True)
time.sleep(1)
d.press("enter")
time.sleep(5)
if not d(text=a.san_pham).exists(timeout=2):
    thoat(4, "o tim kiem khong chua tu khoa - dung (tranh chon nham san pham)")
d.screenshot(os.path.join(a.anh, "tim-san-pham.png"))  # danh sach san pham (khong phai thu vien)
json.dump({"file_may": ten_file, "video": a.video, "da_chuan_bi": time.strftime("%T")}, open(TT, "w", encoding="utf-8"), ensure_ascii=False)
print("DA TIM SAN PHAM. XEM", os.path.join(a.anh, "tim-san-pham.png"), "roi chay: gan-sp --hang <1|2> --ten-hien-thi ... (hang trong 'Trang trung bay cua ban')")
sys.exit(0)
