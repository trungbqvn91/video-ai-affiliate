"""Tạo MỘT clip video từ cặp khung đầu/cuối đã duyệt trên Flow (Omni, Khung hình). Chỉ gửi MỘT lệnh, không tự thử lại.

Luật chi phí (Trung, 24-25/10/2026): chỉ Omni, không Fast/Quality; 360p cho thử; trần 200 tín dụng TỔNG tính theo SỔ
(video-factory/budget.json + runs/*/so-tin-dung.csv), không theo số dư Flow. Flow chặn "hoạt động bất thường" -> DỪNG, không lách.

Dùng:  python -I make_clip.py --start <ảnh> --end <ảnh> --prompt "<lệnh>" --id <mã clip> [--secs 4] [--res 360p]
"""
import argparse
import csv
import datetime
import json
import os
import re
import sys

sys.path.insert(0, r"D:\CLAUDE\web-playbooks\sites\google-flow\driver")
from flow_lib import Flow, FlowBlocked, FlowRejected  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import so_lenh  # noqa: E402  so lenh ghi truoc khi bam Tao (25/12/2026)
FACTORY = os.path.dirname(HERE)
BUDGET = os.path.join(FACTORY, "budget.json")
PROMPT_CHUAN = "Tạo chuyển động tự nhiên cho bức ảnh, nhân vật chỉ tạo dáng ghi lại khoảnh khắc đáng yêu, không nói chuyện, có người khác đang quay"
COST_RE = re.compile(r"(\d+)\s*tín dụng")


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def spent_total():
    b = json.load(open(BUDGET, encoding="utf-8"))
    spent = b.get("spent_before_factory", 0)
    runs = os.path.join(FACTORY, "runs")
    for p in sorted(os.listdir(runs)):
        f = os.path.join(runs, p, "so-tin-dung.csv")
        if os.path.exists(f):
            for r in csv.DictReader(open(f, encoding="utf-8")):
                try:
                    spent += int(r["tin_dung"])
                except Exception:
                    pass
    return b["total_cap"], spent


def ledger(run, row):
    os.makedirs(run, exist_ok=True)
    # 30/11/2026 (Trung duyet): tin dung MIEN PHI hang ngay (tai khoan thuong, FLOW_GOI=free) ghi so rieng, KHONG tinh vao total_cap
    path = os.path.join(run, "so-tin-dung-free.csv" if os.environ.get("FLOW_GOI") == "free" else "so-tin-dung.csv")
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["thoi_diem", "viec", "tin_dung", "so_du_truoc", "so_du_sau"])
        w.writerow(row)


def fit_window(pg, w, h):
    """Ép vùng hiển thị trang đúng w x h điểm ảnh CSS bằng ghi đè kích thước qua CDP, dò lặp tới khi khớp.
    (Cửa sổ hiện ra làm Chrome co tỷ lệ 0,8: ghi đè 1284x805 thành 1605x1007; phải ghi đè nhỏ hơn tương ứng.)"""
    cdp = pg.context.new_cdp_session(pg)
    cdp.send("Emulation.clearDeviceMetricsOverride")
    ow, oh = w, h
    for _ in range(4):
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": ow, "height": oh, "deviceScaleFactor": 1, "mobile": False})
        pg.wait_for_timeout(300)
        iw, ih = pg.evaluate("() => [innerWidth, innerHeight]")
        if abs(iw - w) <= 2 and abs(ih - h) <= 2:  # làm tròn tỷ lệ 0,8 có thể lệch 1 điểm; không ảnh hưởng tọa độ bấm
            return True
        ow, oh = round(ow * w / iw), round(oh * h / ih)
    return False


def dismiss_noise(pg):
    """Đóng hộp thông báo tính năng mới (che cả trang) và thanh xanh 'tác phẩm sắp hết hạn' (đẩy thanh đầu trang xuống): gặp ngày 04/11/2026.
    Chỉ bấm 'Bắt đầu' trong hộp và dấu đóng của thanh; KHÔNG bấm 'Chọn lưu giữ' hay nút mua/nâng cấp."""
    for _ in range(3):
        btn = pg.locator(".cdk-overlay-container").get_by_text("Bắt đầu", exact=True)
        if pg.locator(".cdk-overlay-backdrop").count() and btn.count():
            btn.first.click()
            pg.wait_for_timeout(1000)
        else:
            break
    for _ in range(2):
        pro = pg.get_by_text("PRO", exact=True)
        box = pro.first.bounding_box() if pro.count() else None
        if not (box and box["y"] > 80):
            break
        pos = pg.evaluate("""() => { const bs = [...document.querySelectorAll('button')].filter(b => { const r = b.getBoundingClientRect(); return r.y < 70 && r.x > 1100 && r.width > 0 && /^close$/i.test((b.innerText || b.getAttribute('aria-label') || '').trim()); });
            if (!bs.length) return null; const r = bs[0].getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }""")
        if not pos:
            break
        pg.mouse.click(pos[0], pos[1])
        pg.wait_for_timeout(1200)


def download_best(f, out, timeout_ms=180000):
    """Tải bản độ phân giải CAO NHẤT không tốn thêm (bỏ GIF và mọi mục có chữ Ultra/nâng cấp gói). In menu để kiểm tra. Không có mục hợp lệ -> bản 720p."""
    f._click_icon("download")
    f.pg.wait_for_timeout(800)
    txt = f.pg.locator(".cdk-overlay-container").inner_text()
    print("menu tải:", " | ".join(l.strip() for l in txt.split("\n") if l.strip()))
    lines = [l.strip() for l in txt.split("\n") if l.strip()]
    best = None
    for i, l in enumerate(lines):
        if re.fullmatch(r"\d{3,4}p", l):
            desc = " ".join(lines[i + 1:i + 3])
            if re.search(r"GIF|Ultra|nâng cấp gói|Nâng cấp", desc, re.I):
                continue
            if int(l[:-1]) >= 720 and (best is None or int(l[:-1]) > int(best[:-1])):
                best = l
    best = best or "720p"
    print("chọn bản tải:", best)
    try:
        with f.pg.expect_download(timeout=max(timeout_ms, 240000)) as dl:
            f.pg.get_by_text(best, exact=True).first.click()
        dl.value.save_as(out + ".tam")  # du file moi doi ten: may tat giua chung khong de lai mp4 cut
        os.replace(out + ".tam", out)
        if os.path.getsize(out) < 100000:  # 06/11/2026: DN013A 'đã tải' nhưng file 0 byte (bản tăng độ phân giải chưa xử lý xong)
            os.remove(out)
            raise RuntimeError("file tải về rỗng/quá nhỏ")
        return best
    except Exception as e:  # 06/11/2026: DN008A render xong (đã trừ 6 tín dụng) nhưng bản 720p 'đã tăng độ phân giải' quá 180 giây -> mất clip
        print("TẢI", best, "LỖI/QUÁ GIỜ:", str(e)[:120], "-> thử bản gốc 360p (không tăng độ phân giải)")
        f.pg.keyboard.press("Escape")
        f.pg.wait_for_timeout(1500)
        f._click_icon("download")
        f.pg.wait_for_timeout(1000)
        with f.pg.expect_download(timeout=120000) as dl:
            f.pg.get_by_text("360p", exact=True).first.click()
        dl.value.save_as(out)
        if os.path.getsize(out) < 100000:
            os.remove(out)
            raise RuntimeError("bản 360p gốc cũng rỗng")
        return "360p-goc"


def cho_xong(f, run, ma, bal0, gia, timeout=300):
    """25/12/2026: biet clip xong bang goi du lieu trang du an (khop cau lenh + gio), khong dua vao dau % / so du tren giao dien
    (cach cu cho du 300 s o 6/17 clip du clip da xong). Tra (so du sau, clip | None).
    Khong doc duoc goi 2 lan -> quay ve cach cu f.wait_video_done."""
    import time
    x, t0, hong = so_lenh.doc(run, ma), time.time(), 0
    err0 = f.pg.evaluate("() => document.body.innerText").count("Không thành công")
    while time.time() - t0 < timeout:
        f.pg.wait_for_timeout(3000)
        f.check_flow_error(err0)
        if time.time() - t0 < 25 and f.pct_present():  # chua clip nao xong duoi ~30 s
            continue
        try:
            ds, du = so_lenh.nghe_du_an(f.ctx, f.PROJECT_URL)
        except Exception as e:  # noqa: BLE001  mang chap chon
            print("nghe goi loi:", type(e).__name__)
            ds = du = None
        if ds is None:
            hong += 1
            if hong >= 2:
                print("khong doc duoc goi du lieu -> cho theo giao dien (cach cu)")
                return f.wait_video_done(bal0), None
            continue
        c = so_lenh.khop(ds, x)
        if c and c["xong"]:
            print(f"goi du lieu bao xong sau {time.time() - t0:.0f} s")
            return (du if du is not None and du < bal0 else bal0 - gia), c
        f.pg.wait_for_timeout(4000)
    raise TimeoutError("video chua xong")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", default=None)
    ap.add_argument("--prompt", default=PROMPT_CHUAN)
    ap.add_argument("--id", required=True)
    ap.add_argument("--run", default=os.path.join(FACTORY, "runs", "linhvp-clip"))
    ap.add_argument("--secs", type=int, default=4)
    ap.add_argument("--res", default="360p")
    ap.add_argument("--project-url", default=None)
    ap.add_argument("--max-cost", type=int, default=10)
    a = ap.parse_args()
    out = os.path.join(a.run, "clips", f"{a.id}.mp4")
    if os.path.exists(out) and os.path.getsize(out) < 100000:
        os.remove(out)  # file rỗng/hỏng từ lần tải lỗi trước: xóa để tạo/tải lại
    if os.path.exists(out):
        print("đã có clip, bỏ qua:", out)
        return 0
    if so_lenh.do_dang(a.run, a.id):
        print("LENH DO DANG tu lan truoc -> CUU bang so_lenh.py, khong tao lai")
        return 5
    os.makedirs(os.path.dirname(out), exist_ok=True)
    for p in (a.start, a.end):
        if p and not os.path.exists(p):
            print("không thấy ảnh:", p)
            return 2
    # Khi cửa sổ Flow đang HIỆN, set_viewport_size của thư viện làm tỷ lệ điểm ảnh thành 0,8 (tọa độ lệch, bấm hụt nút).
    # Vô hiệu hàm đó và chỉnh kích thước cửa sổ thật về đúng 1284x805 tỷ lệ 1 (đã đo 03/11/2026).
    from playwright.sync_api import Page
    Page.set_viewport_size = lambda self, *args, **kw: None
    sys.path.insert(0, FACTORY)
    from flow_lock import FlowLock  # khoá dùng chung với make_raw.py (.flow.lock), 09/11/2026
    khoa = FlowLock()
    khoa.__enter__()  # đang có tiến trình khác dùng Flow thì thoát ngay, không dùng chung
    try:
        f = Flow()
    except BaseException:
        khoa.__exit__()
        raise
    try:
        fit_window(f.pg, 1284, 805)
        if a.project_url:
            f.PROJECT_URL = a.project_url
        f.ensure_project()
        dismiss_noise(f.pg)
        fit_window(f.pg, 1284, 805)  # mở/tải lại dự án có thể trả khung nhìn về cỡ lệch: ép lại trước khi kiểm
        vp = f.pg.evaluate("() => [innerWidth, innerHeight]")
        if abs(vp[0] - 1284) > 2 or abs(vp[1] - 805) > 2:
            print("DỪNG: khung nhìn không đúng 1284x805:", vp)
            return 2
        bal0 = f.balance()
        c = f.set_video("Khung hình", a.res, a.secs, "9:16", 1)
        mt = COST_RE.search(c or "")
        if not mt:
            print("DỪNG: không đọc được dòng giá:", repr(c))
            return 2
        n = int(mt.group(1))
        if n > a.max_cost:
            print(f"DỪNG: giá {n} vượt mức cho phép {a.max_cost} tín dụng/clip")
            return 2
        cap, spent = spent_total()
        if os.environ.get("FLOW_GOI") == "free":
            if bal0 < n:
                print(f"DỪNG: tài khoản còn {bal0} tín dụng, lệnh cần {n}")
                return 6
        elif spent + n > cap:
            print(f"DỪNG ngân sách: đã dùng {spent}/{cap}, lệnh này {n}")
            return 2
        print(f"giá {n} tín dụng; đã dùng {spent}/{cap}; số dư Flow {bal0}; chip: {f.chip_text()!r}")
        f.attach_frame("Bắt đầu", a.start)
        if a.end:
            f.attach_frame("Kết thúc", a.end)
        f.type_prompt(a.prompt)
        before_ids = [t["id"] for t in f.video_tile_ids()]
        so_lenh.ghi(a.run, a.id, tt="da-bam", bam_luc=now(), prompt=a.prompt, gia=n, so_du_truoc=bal0, project=f.PROJECT_URL,
                    cong=int(os.environ.get("FLOW_CDP_PORT", "9333")), goi="free" if os.environ.get("FLOW_GOI") == "free" else "pro")
        try:
            f.generate(expect_cost=n)
            bal1, c_moi = cho_xong(f, a.run, a.id, bal0, n)
        except FlowBlocked as e:
            so_lenh.ghi(a.run, a.id, tt="chan")
            print("FLOW CHẶN (hoạt động bất thường):", str(e)[:200], "-> DỪNG, không thử lại, không lách")
            return 3
        except FlowRejected as e:
            so_lenh.ghi(a.run, a.id, tt="tu-choi")
            print("FLOW TỪ CHỐI (không trừ tín dụng):", str(e)[:200])
            return 4
        ledger(a.run, [now(), a.id, n, bal0, bal1])  # tiền đã trừ từ lúc render xong, dù tải có lỗi
        print(f"render xong, số dư {bal0}->{bal1}")
        if c_moi and so_lenh._tai(f.ctx, f.PROJECT_URL, c_moi, out):  # tai theo MA clip, khong do o tren luoi
            so_lenh.ghi(a.run, a.id, tt="xong", ma_clip=c_moi["ma"])
            print("đã tải:", out)
            return 0
        if not f.open_new_video(before_ids):
            print("LỖI nhận diện clip mới (đã tính tiền, KHÔNG tạo lại)")
            return 5
        download_best(f, out)
        so_lenh.ghi(a.run, a.id, tt="xong")
        print("đã tải:", out)
        return 0
    finally:
        f.close()
        khoa.__exit__()


if __name__ == "__main__":
    sys.exit(main())
