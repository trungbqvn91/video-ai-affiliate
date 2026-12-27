"""Thư viện điều khiển Google Flow (bản mẫu, đã kiểm chứng từng hàm 24-25/10/2026).

Đặc tả đầy đủ + bẫy: ../FLOW-UI-NOTES.md. Luật chi phí: memory project_veo_flow_playwright_rules.
Nguyên tắc: kiểm bằng văn bản/DOM, KHÔNG chụp màn hình.
Chạy bằng `python -I` (hoặc import). Cần Chrome hồ sơ riêng đang mở ở cổng 9333.
"""
import os
import re
import sys
import time
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")

CDP = "http://127.0.0.1:" + os.environ.get("FLOW_CDP_PORT", "9333")  # 29/11/2026: moi tai khoan 1 cong, xem HO-SO-CHROME.md
FLOOR = 0          # KHÔNG còn ngưỡng theo số dư (số dư Flow có thể tự tăng). Hạn mức do sổ tín dụng của dự án quản (video-factory/budget.json)
IMG_9_16 = (768, 1376)


class FlowBlocked(RuntimeError):
    """Flow chặn lệnh tạo vì nghi hoạt động tự động ('hoạt động bất thường'). KHÔNG thử lại dồn dập, KHÔNG lách; dừng và báo người dùng."""


class FlowRejected(RuntimeError):
    """Flow từ chối lệnh tạo vì lý do khác (chính sách nội dung...). Nội dung thông báo nằm trong message."""


class Flow:
    def __init__(self, front=None):
        """front: có đẩy cửa sổ Chrome lên trước màn hình không. Mặc định KHÔNG (chạy im lặng; đặt FLOW_FRONT=1 hoặc front=True khi cần chụp màn hình/gỡ lỗi)."""
        import os
        if front is None:
            front = os.environ.get("FLOW_FRONT", "0") == "1"
        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.connect_over_cdp(CDP)
        self.ctx = self.browser.contexts[0]
        self.pg = self._pick_page()
        try:  # cua so rieng cua phien khong duoc Chrome coi la "khong hien thi" (giam toc / go dut chu): gia lap dang focus
            self.ctx.new_cdp_session(self.pg).send("Emulation.setFocusEmulationEnabled", {"enabled": True})
        except Exception:
            pass
        # Chuẩn hoá khung nhìn: toạ độ trong selectors.yaml dựa trên 1284x805, bất kể cửa sổ to/nhỏ/ở đâu
        self.pg.set_viewport_size({"width": 1284, "height": 805})
        if front:
            self.pg.bring_to_front()

    def _pick_page(self):
        """QUY TAC MOI PHIEN 1 PROJECT (23/11/2026): chon CUA SO Chrome dang mo dung project cua phien nay
        (PROJECT_URL, lay tu bien FLOW_PROJECT_URL). Chua co -> mo CUA SO MOI (chi khi da dat FLOW_PROJECT_URL).
        Khong dat bien -> project mac dinh cu; khong con ep dung pages[0] chung cho moi phien."""
        import time
        url = self.PROJECT_URL
        pid = url.rstrip("/").split("/")[-1]
        def tim():
            for pg in self.ctx.pages:
                if pid in pg.url:
                    return pg
        pg = tim()
        if not pg:  # 24/11/2026: cua so cu co the dang chuyen trang/tai lai (URL tam khac) -> cho ~8 s truoc khi coi la "chua co", tranh mo cua so thu 2
            for _ in range(16):
                time.sleep(0.5)
                pg = tim()
                if pg:
                    break
        if pg:
            # don cua so DU cua CHINH project nay (chi project cua phien minh; khong dung toi project khac)
            for dup in [p for p in self.ctx.pages if pid in p.url and p is not pg]:
                try:
                    dup.close()
                except Exception:
                    pass
            return pg
        if os.environ.get("FLOW_PROJECT_URL"):
            import ctypes  # 30/11/2026: cua so moi KHONG duoc nhay len che man hinh -> tao nen roi day xuong duoi cung
            truoc = ctypes.windll.user32.GetForegroundWindow()
            self.browser.new_browser_cdp_session().send("Target.createTarget", {"url": url, "newWindow": True, "background": True})
            try:
                import sys
                sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
                import an_cua_so
                time.sleep(0.8)
                an_cua_so.an(int(CDP.rsplit(":", 1)[1]), truoc)
            except Exception as e:  # chi la chuyen hien thi, khong duoc lam hong lenh chinh
                print("khong day duoc cua so xuong duoi:", e)
            for _ in range(40):
                pg = tim()
                if pg:
                    return pg
                time.sleep(0.5)
        return self.ctx.pages[0]

    def close(self):
        self._pw.stop()

    # QUY TAC (23/11/2026): MOI PHIEN CLAUDE = 1 PROJECT FLOW RIENG (xem QUY-TAC-MOI-PHIEN-1-PROJECT.md).
    # Dat bien moi truong FLOW_PROJECT_URL cua phien minh; khong dat -> project cu (phien Dieu-Nhay).
    PROJECT_URL = os.environ.get("FLOW_PROJECT_URL", "https://flow.google.com/project/MA-DU-AN-CUA-BAN")

    def ensure_project(self):
        """Về đúng lưới dự án của Claude (điều hướng thẳng — chắc hơn bấm nút quay lại)."""
        self.pg.keyboard.press("Escape")
        # LUÔN tải lại: xoá ảnh/chữ còn dính trong ô soạn từ lần trước (ô soạn cao hơn -> bảng thiết lập lệch vị trí)
        self.pg.goto(self.PROJECT_URL, wait_until="domcontentloaded", timeout=90000)
        self.pg.wait_for_timeout(5000)
        self.scroll_top()

    def scroll_top(self):
        """Trang giữ vị trí cuộn cũ -> thanh đầu (avatar, số dư) mất khỏi khung nhìn, bấm trúng ô ảnh. Luôn cuộn về đầu."""
        self.pg.evaluate("""() => { window.scrollTo(0,0);
            document.querySelectorAll('*').forEach(e => { if (e.scrollTop > 0) e.scrollTop = 0 }); }""")
        self.pg.wait_for_timeout(600)

    # ---------- tiện ích chọn phần tử theo chữ + vùng (tránh trúng thanh bên / lưới nền) ----------
    OVERLAY = ".cdk-overlay-container"   # bảng thiết lập + hộp chọn ảnh nằm trong lớp phủ này

    def click_text(self, text, x_range=(0, 99999), y_range=(0, 99999), exact=True, wait=800, scope=None):
        root = self.pg.locator(scope) if scope else self.pg
        loc = root.get_by_text(text, exact=exact)
        for i in range(loc.count()):
            el = loc.nth(i)
            box = el.bounding_box()
            if box and x_range[0] <= box["x"] <= x_range[1] and y_range[0] <= box["y"] <= y_range[1]:
                el.click()
                self.pg.wait_for_timeout(wait)
                return True
        raise RuntimeError(f"khong thay '{text}' trong vung {x_range}x{y_range}")

    # ---------- số dư / giá ----------
    def balance(self):
        """Doc so du tren giao dien; hong (vd menu avatar khong mo, acc6/9/10 ngay 04/12) -> NGHE goi du lieu o tab phu."""
        try:
            return self._balance_giao_dien()
        except Exception as e:
            try:
                self.close_overlays()
            except Exception:
                pass
            v = self._balance_nghe()
            if v is None:
                raise
            print(f"so du doc bang cach nghe du lieu: {v} (giao dien loi {type(e).__name__})", flush=True)
            return v

    def _balance_nghe(self):
        """Mo tab PHU vao dung du an (khong dung toi tab dang lam), nghe goi batchexecute nzlxg. Khong thay -> None."""
        from so_du_nghe import tach
        kq = []

        def nghe(r):
            if "/data/batchexecute" in r.url and "nzlxg" in r.url:
                try:
                    v = tach(r.text())
                    if v:
                        kq.append(v[0])
                except Exception:
                    pass

        pg = self.ctx.new_page()
        try:
            pg.on("response", nghe)
            pg.goto(self.PROJECT_URL, wait_until="domcontentloaded", timeout=90000)
            for _ in range(40):
                if kq:
                    break
                pg.wait_for_timeout(500)
        finally:
            pg.close()
        return kq[-1] if kq else None

    def _balance_giao_dien(self):
        self.scroll_top()
        pro = self.pg.get_by_text("PRO", exact=True).first
        if self.pg.get_by_text("PRO", exact=True).count() == 0:
            # 29/11/2026 (Kich ban win): tai khoan THUONG (khong Pro, vd tai-khoan-thuong) khong co chu PRO -> bam avatar goc phai tren
            w = self.pg.evaluate("innerWidth")
            self.pg.mouse.click(w - 60, 38)
            self.pg.wait_for_timeout(1500)
            # 30/11/2026: het sach tin dung thi menu KHONG con dong so du, chi ghi "Ban da dung het tin dung" -> 0
            if self.pg.get_by_text("Bạn đã dùng hết tín dụng Google Flow").count() and not self.pg.get_by_text(re.compile(r"\d\s*tín dụng Google Flow")).count():
                self.close_overlays()
                return 0
            t = self.pg.get_by_text(re.compile(r"\d\s*tín dụng Google Flow")).first.inner_text(timeout=8000)
            self.close_overlays()
            return int(re.search(r"(\d+)\s*tín dụng Google Flow", t.replace(".", "")).group(1))
        box = pro.bounding_box()
        for _ in range(2):  # 24/11/2026: banner "Flow is currently experiencing high demand" co luc day thanh dau xuong (>80px) -> tai lai trang roi thu lai
            if box and box["y"] <= 80:
                break
            self.pg.reload(wait_until="domcontentloaded", timeout=90000)
            self.pg.wait_for_timeout(6000)
            self.scroll_top()
            pro = self.pg.get_by_text("PRO", exact=True).first
            box = pro.bounding_box()
        if not box or box["y"] > 80:
            raise RuntimeError("thanh dau trang khong hien — khong bam avatar")
        pro.click()
        self.pg.wait_for_timeout(1200)
        # 26/11/2026: số dư < 100 thì Flow thêm dải "Bạn sắp dùng hết tín dụng Google Flow..." (không có số) đứng TRƯỚC dòng số dư
        t = self.pg.get_by_text(re.compile(r"\d\s*tín dụng Google Flow")).first.inner_text()
        self.close_overlays()
        return int(re.search(r"(\d+)\s*tín dụng Google Flow", t.replace(".", "")).group(1))

    def close_overlays(self):
        """Đóng hộp/lớp phủ đang mở (hộp tài khoản KHÔNG đóng bằng Escape và không dùng lớp mờ). Kiểm trực tiếp [role=dialog] và lớp mờ."""
        def open_now():
            return self.pg.locator("[role=dialog]").count() + self.pg.locator(".cdk-overlay-backdrop-showing").count()
        for _ in range(4):
            if not open_now():
                return
            self.pg.keyboard.press("Escape")
            self.pg.wait_for_timeout(500)
            if not open_now():
                return
            # nút 'close' nằm TRONG hộp (không phải nút khác trên trang)
            btns = self.pg.locator("[role=dialog] button").filter(has_text=re.compile(r"^\s*close\s*$"))
            for k in range(btns.count()):
                if btns.nth(k).is_visible():
                    btns.nth(k).click()
                    break
            self.pg.wait_for_timeout(600)
        if open_now():
            raise RuntimeError("khong dong duoc hop/lop phu dang mo")

    def cost_text(self):
        return self.pg.get_by_text("Quá trình tạo sẽ tốn", exact=False).first.inner_text()

    def cost(self):
        return int(re.search(r"tốn (\d+) tín dụng", self.cost_text()).group(1))

    # ---------- thiết lập (bảng mở bằng chip) ----------
    def chip(self):
        for key in ("Video ·", "Nano Banana"):
            loc = self.pg.get_by_text(key, exact=False)
            if loc.count():
                return loc.first
        raise RuntimeError("khong thay chip thiet lap")

    def chip_text(self):
        return self.chip().inner_text().replace("\n", " | ")

    def open_settings(self):
        self.chip().click()
        self.pg.wait_for_timeout(900)

    def close_popup(self):
        self.pg.keyboard.press("Escape")
        self.pg.wait_for_timeout(600)

    def set_kind(self, kind):
        """kind: 'Hình ảnh' hoặc 'Video' — chọn tab trong bảng (x>500 để tránh thanh bên)."""
        self.open_settings()
        self.click_text(kind, x_range=(500, 99999), y_range=(40, 760), scope=self.OVERLAY)
        self.close_popup()

    def set_count(self, n):
        self.open_settings()
        self.click_text(f"x{n}", x_range=(500, 99999), y_range=(40, 760), scope=self.OVERLAY)
        self.close_popup()

    def set_video(self, mode="Khung hình", res="360p", secs=4, ratio="9:16", count=1):
        """Video Omni rẻ nhất. mode: 'Khung hình' | 'Thành phần'. Không đổi mô hình ở đây
        (mặc định Omni 1.1 Flash); CẤM Fast/Quality."""
        self.set_kind("Video")
        self.open_settings()
        r = dict(x_range=(500, 99999), y_range=(40, 760), scope=self.OVERLAY)
        self.click_text(mode, **r)
        self.click_text(ratio, **r)
        self.click_text(res, exact=False, **r)
        self.click_text(f"{secs} giây", **r)
        self.click_text(f"x{count}", **r)
        c = self.cost_text()
        self.close_popup()
        return c

    # ---------- ô soạn ----------
    def type_prompt(self, text):
        ed = self.pg.locator(".prosemirror-editor").first
        ed.click()
        self.pg.keyboard.press("Control+A")
        self.pg.keyboard.press("Delete")
        self.pg.keyboard.type(text, delay=4)
        self.pg.wait_for_timeout(600)
        return ed.inner_text()

    # ---------- đính ảnh ----------
    def upload_in_picker(self, path):
        """Trong hộp chọn ảnh đang mở: tải file lên, chờ xong."""
        # Hộp chọn NHỚ tab lần trước (vd 'Nhân vật'): ở tab đó không có nút tải lên -> về 'Tất cả' trước
        try:
            self.click_text("Tất cả", scope=self.OVERLAY, x_range=(0, 420), wait=900)
        except RuntimeError:
            pass
        with self.pg.expect_file_chooser(timeout=8000) as fc:
            self.pg.locator("button", has_text="Tải nội dung").locator("visible=true").first.click()
        fc.value.set_files(path)
        self.pg.wait_for_timeout(9000)

    def pick_by_name(self, name):
        """Chọn mục có tên file `name` trong hộp chọn đang mở (phần tử hiển thị trong lớp phủ). Trả True nếu bấm được."""
        loc = self.pg.locator(self.OVERLAY).get_by_text(name, exact=True)
        for i in range(loc.count()):
            el = loc.nth(i)
            if el.is_visible():
                el.click()
                self.pg.wait_for_timeout(1200)
                return True
        return False

    def pick_first_in_picker(self):
        """Chọn mục đầu danh sách (mới nhất) rồi 'Thêm vào câu lệnh'."""
        self.pg.mouse.click(450, 163)  # hộp thành phần; với hộp khung hình hàng đầu ở (250,151)
        self.pg.wait_for_timeout(1200)
        try:
            self.click_text("Thêm vào câu lệnh", wait=1800, scope=self.OVERLAY)
        except RuntimeError:
            pass  # có lần hộp tự đóng sau khi chọn; thành công do người gọi kiểm số ảnh trong ô soạn

    def click_composer_plus(self):
        """Nút '+' của ô soạn: nút có chữ 'add' nằm THẤP nhất trang (vị trí đổi khi đã có ảnh đính kèm)."""
        pos = self.pg.evaluate(r"""() => { const bs=[...document.querySelectorAll('button')].filter(b=>b.innerText.trim()==='add');
            if(!bs.length) return null; const r=bs.map(b=>b.getBoundingClientRect()).sort((a,b)=>b.y-a.y)[0];
            return {x:r.x+r.width/2, y:r.y+r.height/2}; }""")
        if not pos:
            raise RuntimeError("khong thay nut + cua o soan")
        self.pg.mouse.click(pos["x"], pos["y"])
        self.pg.wait_for_timeout(1500)

    def attach_ref(self, path=None, reuse=True):
        """Chế độ Ảnh / Thành phần: nút '+' cạnh ô soạn. path=None -> dùng mục mới nhất trong thư viện.
        reuse=True (mặc định): ĐẶT TÊN THEO NỘI DUNG (tên_gốc__<sha1 8 ký tự>.đuôi) rồi tìm trong thư viện có sẵn trước;
        chỉ tải lên khi chưa có -> không tải lại mỗi lần, không đầy bản trùng; đổi nội dung file thì tên đổi nên không chọn nhầm bản cũ."""
        import os, hashlib, shutil, tempfile
        self.click_composer_plus()
        if path:
            name = os.path.basename(path)
            if reuse:
                h = hashlib.sha1(open(path, "rb").read()).hexdigest()[:8]
                stem, ext = os.path.splitext(name)
                name = f"{stem}__{h}{ext}"
                cache = os.path.join(tempfile.gettempdir(), "flow-ref-cache"); os.makedirs(cache, exist_ok=True)
                up = os.path.join(cache, name)
                if not os.path.exists(up): shutil.copy2(path, up)
                try: self.click_text("Tất cả", scope=self.OVERLAY, x_range=(0, 420), wait=900)
                except RuntimeError: pass
                if not self.pick_by_name(name):
                    self.upload_in_picker(up)
                    self.pick_by_name(name)
            else:
                self.upload_in_picker(path)
                self.pick_by_name(name)
            try:
                self.click_text("Thêm vào câu lệnh", wait=1800, scope=self.OVERLAY)
            except RuntimeError:
                pass
            return
        self.pick_first_in_picker()

    def composer_thumbs(self):
        """Số ảnh đang đính trong ô soạn (ảnh nhỏ nằm cùng khối với trình soạn)."""
        return self.pg.evaluate("""() => { const ed=document.querySelector('.prosemirror-editor'); if(!ed) return -1;
            let n=ed.parentElement; for(let i=0;i<6&&n;i++){ const c=n.querySelectorAll('img').length; if(c>0) return c; n=n.parentElement } return 0 }""")

    def composer_ingredient_kinds(self):
        """alt của các ảnh đính kèm trong ô soạn: 'Hình ảnh thành phần' (ảnh) hoặc '... video' (clip, GIÁ CAO)."""
        return self.pg.evaluate(r"""() => { const ed=document.querySelector('.prosemirror-editor'); let n=ed;
            for(let i=0;i<8&&n;i++){ n=n.parentElement; if(n && n.querySelectorAll('img').length) break }
            return n ? [...n.querySelectorAll('img')].map(i=>i.alt) : [] }""")

    def assert_image_ingredients(self):
        kinds = self.composer_ingredient_kinds()
        bad = [k for k in kinds if "video" in k.lower()]
        if bad:
            raise RuntimeError(f"co thanh phan la VIDEO (gia cao, sai y): {kinds}")
        return kinds

    def attach_frame(self, slot, path=None):
        """Chế độ Khung hình: slot = 'Bắt đầu' | 'Kết thúc'."""
        self.click_text(slot, wait=1500)
        if path:
            self.upload_in_picker(path)
        self.pg.mouse.click(250, 151)
        self.pg.wait_for_timeout(1200)
        self.click_text("Thêm vào câu lệnh", wait=1800, scope=self.OVERLAY)

    # ---------- tạo / chờ ----------
    def image_srcs(self):
        # 22/11/2026: Flow doi o anh luoi tu 768x1376 sang 286x512 -> nhan CA HAI kich thuoc 9:16 (neu khong, image_srcs rong -> pipeline bao GenerationTimeout dau da co anh)
        return self.pg.evaluate(
            "(whs) => [...document.querySelectorAll('img')].filter(i=>whs.some(wh=>i.naturalWidth===wh[0]&&i.naturalHeight===wh[1])).map(i=>i.currentSrc||i.src)",
            [list(IMG_9_16), [286, 512]])

    def generate(self, expect_cost=None):
        """Bấm nút tạo (mũi tên) THEO BIỂU TƯỢNG arrow_forward (không toạ độ: ô soạn cao lên khi prompt dài làm nút dịch chỗ).
        expect_cost: kiểm dòng giá TRƯỚC khi bấm. Với video (giá>0) kiểm chứng lệnh đã BẮT ĐẦU (thấy % tiến độ hoặc thông báo lỗi) trong ~30s, nếu không -> RuntimeError."""
        if expect_cost is not None:
            self.open_settings()
            got = self.cost()
            self.close_popup()
            self.close_overlays()                 # chờ bảng thiết lập ĐÓNG hẳn: cú bấm ngay sau có thể bị lớp phủ đang đóng nuốt mất
            self.pg.wait_for_timeout(600)
            if got != expect_cost:
                raise RuntimeError(f"gia {got} != {expect_cost}, dung lai")
        err0 = self.pg.evaluate("() => document.body.innerText").count("Không thành công")   # ô lỗi CŨ vẫn hiện trên trang -> so số lần xuất hiện
        btns = self.pg.locator("button").filter(has_text=re.compile(r"^\s*arrow_forward\s*$"))
        cands = []
        for k in range(btns.count()):
            b = btns.nth(k)
            if b.is_visible():
                bb = b.bounding_box()
                if bb:
                    cands.append((bb["y"], k))
        if not cands:
            raise RuntimeError("khong thay nut tao (arrow_forward)")
        btns.nth(max(cands)[1]).click()          # nút thấp nhất trang = nút của ô soạn
        self.pg.wait_for_timeout(2500)
        if expect_cost:                          # video tốn tín dụng: xác nhận đã bắt đầu, hoặc nhận lỗi NGUYÊN VĂN
            for _ in range(20):
                self.check_flow_error(err0)      # ném FlowBlocked/FlowRejected nếu Flow từ chối
                if self.pct_present():
                    return
                self.pg.wait_for_timeout(2000)
            raise RuntimeError("lenh tao CHUA bat dau (khong thay % tien do trong ~40s) — kiem tra tay truoc khi tao lai")
        self.pg.wait_for_timeout(2500)

    def wait_images(self, before, n, timeout=150):
        t0 = time.time()
        while time.time() - t0 < timeout:
            new = [s for s in self.image_srcs() if s not in before]
            if len(new) >= n:
                return new
            self.pg.wait_for_timeout(5000)
        raise TimeoutError("anh chua ra du")

    def download_images(self, srcs, out_prefix):
        paths = []
        for i, s in enumerate(srcs, 1):
            data = self.ctx.request.get(s).body()
            p = f"{out_prefix}{i}.png"
            open(p, "wb").write(data)
            paths.append(p)
        return paths

    # ---------- video: chờ + tải ----------
    def flow_error_text(self):
        """Nguyên văn thông báo 'Không thành công' đang hiện (rỗng nếu không có)."""
        body = self.pg.evaluate("() => document.body.innerText")
        i = body.find("Không thành công")
        if i < 0:
            return ""
        seg = body[i:i + 400].replace(chr(10), " / ")
        return seg.split(" / refresh")[0][:300]

    def check_flow_error(self, err0=0):
        """Nếu số lần chữ lỗi tăng so với err0 -> ném FlowBlocked/FlowRejected có nguyên văn."""
        body = self.pg.evaluate("() => document.body.innerText")
        if body.count("Không thành công") > err0:
            txt = self.flow_error_text()
            if "bất thường" in txt:
                raise FlowBlocked(txt)
            raise FlowRejected(txt)

    def pct_present(self):
        return self.pg.evaluate(
            "() => [...document.querySelectorAll('*')].some(e=>e.children.length===0 && /^[0-9]+%$/.test((e.innerText||'').trim()))")

    def wait_video_done(self, bal_before, timeout=300):
        """Xong khi không còn % tiến độ và số dư đã giảm."""
        t0 = time.time()
        err0 = self.pg.evaluate("() => document.body.innerText").count("Không thành công")
        while time.time() - t0 < timeout:
            self.pg.wait_for_timeout(10000)
            self.check_flow_error(err0)
            if not self.pct_present():
                b = self.balance()
                if b < bal_before:
                    return b
        raise TimeoutError("video chua xong")

    def video_tile_ids(self):
        """Các ô video trên lưới: [{id, x, top}] — id = TIÊU ĐỀ tự sinh của clip (ô video không có ảnh bìa cạnh nút nhãn)."""
        ds = self.pg.evaluate(r"""() => [...document.querySelectorAll('button')].filter(b=>/play_circle/.test(b.innerText)).map(b=>{
            const r=b.getBoundingClientRect(); return {id:b.innerText.replace(/play_circle/,'').replace(/\s+/g,' ').trim(), x:r.x+r.width/2, top:r.y} })""")
        if ds:
            return ds
        # 30/11/2026 (Kich ban win): tai khoan THUONG - nhan tieu de chi hien khi re chuot -> nhan o video theo anh bia, xep tren->duoi, trai->phai (moi nhat dung dau)
        return self.pg.evaluate(r"""() => [...document.querySelectorAll('flow-video-tile')].map(t=>{const r=t.getBoundingClientRect(); const i=t.querySelector('img');
            return {id: i ? i.currentSrc : '', x: r.x+r.width/2, top: r.y, cy: r.y+r.height/2, o: true} }).filter(t=>t.id).sort((a,b)=>a.top-b.top||a.x-b.x)""")

    def _click_tile(self, t):
        """Cuộn ô vào giữa khung nhìn (ô ở dưới lưới nằm ngoài 805px) rồi rê chuột + bấm lên ảnh bìa phía trên nhãn."""
        title = t["id"]
        if t.get("o"):  # o video khong nhan: bam giua o
            self.pg.mouse.move(t["x"], min(800, t["cy"])); self.pg.wait_for_timeout(900)
            self.pg.mouse.click(t["x"], min(800, t["cy"])); self.pg.wait_for_timeout(4000)
            return "/edit/" in self.pg.url
        self.pg.evaluate(r"""(title) => { const b=[...document.querySelectorAll('button')].find(b=>/play_circle/.test(b.innerText)
            && b.innerText.replace(/play_circle/,'').replace(/\s+/g,' ').trim()===title); if(b) b.scrollIntoView({block:'center'}) }""", title)
        self.pg.wait_for_timeout(900)
        cur = next((x for x in self.video_tile_ids() if x["id"] == title), t)
        for dy in (-110, -140, -80, -30):
            y = max(5, min(800, cur["top"] + dy))
            self.pg.mouse.move(cur["x"], y)
            self.pg.wait_for_timeout(900)
            self.pg.mouse.click(cur["x"], y)
            self.pg.wait_for_timeout(3000)
            if "/edit/" in self.pg.url:
                return True
        return False

    def open_new_video(self, before_ids, retries=3):
        """Mở clip MỚI = tiêu đề có số lần xuất hiện tăng so với before_ids. Không phân biệt được -> False (người gọi quyết, KHÔNG tạo lại)."""
        from collections import Counter
        before = Counter(before_ids)
        for attempt in range(retries):
            if attempt:
                self.pg.goto(self.PROJECT_URL, wait_until="domcontentloaded", timeout=90000)
                self.pg.wait_for_timeout(4000)
                self.scroll_top()
            tiles = self.video_tile_ids()
            now = Counter(t["id"] for t in tiles)
            new_titles = [k for k, v in now.items() if v > before.get(k, 0)]
            if len(new_titles) != 1:
                self.pg.wait_for_timeout(2500)
                continue
            t = next(x for x in tiles if x["id"] == new_titles[0])
            if self._click_tile(t):
                return True
        return False

    def open_video_by_title(self, substr, max_steps=14):
        """Mở ô video đầu tiên có tiêu đề chứa `substr`. Lưới Flow là danh sách ẢO HOÁ (chỉ vẽ ô gần khung nhìn)
        -> cuộn từng bước và dò lại cho tới khi thấy."""
        self.scroll_top()
        for _ in range(max_steps):
            for t in self.video_tile_ids():
                if substr.lower() in t["id"].lower():
                    return self._click_tile(t)
            self.pg.mouse.move(640, 400)
            self.pg.mouse.wheel(0, 650)
            self.pg.wait_for_timeout(1200)
        return False

    def open_first_video(self, retries=3):
        """Mở clip video mới nhất (rê chuột trước rồi bấm lên ảnh bìa). Thử lại sau khi tải lại trang
        (ô vừa render đôi khi chưa nhận bấm — KHÔNG tạo lại clip, clip đã tính tín dụng)."""
        for attempt in range(retries):
            if attempt:
                self.pg.goto(self.PROJECT_URL, wait_until="domcontentloaded", timeout=90000)
                self.pg.wait_for_timeout(4000)
                self.scroll_top()
            r = self.pg.evaluate(
                r"() => [...document.querySelectorAll('button')].filter(b=>/play_circle/.test(b.innerText)).map(b=>{const r=b.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y-110,top:r.y}})")
            if not r:
                continue
            first = min(r, key=lambda z: (z["top"], z["x"]))
            for dy in (0, -30, 40, -80):
                self.pg.mouse.move(first["x"], first["y"] + dy)
                self.pg.wait_for_timeout(900)
                self.pg.mouse.click(first["x"], first["y"] + dy)
                self.pg.wait_for_timeout(3000)
                if "/edit/" in self.pg.url:
                    return True
        return False

    def _click_icon(self, name):
        """Bấm nút có chữ biểu tượng (ligature) đúng bằng `name` (vd 'download'). Không toạ độ; từ chối tên nguy hiểm."""
        assert name not in ("delete", "delete_forever", "restore_from_trash"), "khong bam nut huy diet"
        btns = self.pg.locator("button").filter(has_text=re.compile(rf"^\s*{re.escape(name)}\s*$"))
        for k in range(btns.count()):
            b = btns.nth(k)
            if b.is_visible():
                b.click()
                self.pg.wait_for_timeout(1200)
                return
        raise RuntimeError(f"khong thay nut bieu tuong '{name}'")

    def download_video(self, out_path, res="720p"):
        self._click_icon("download")
        with self.pg.expect_download(timeout=120000) as dl:
            self.pg.get_by_text(res, exact=True).first.click()
        dl.value.save_as(out_path)
        return out_path

    def download_image_hires(self, key, out_path, res="2K", timeout=180000):
        """Tải ảnh theo mức độ phân giải: rê chuột vào ô -> ba chấm -> Tải xuống -> 1K (gốc) | 2K (nâng) | 4K (cần nâng cấp gói).
        key: số thứ tự ô ảnh trong lưới (0 = đầu tiên theo DOM), địa chỉ ảnh (currentSrc, bắt đầu bằng http — chắc nhất vì lưới ảo hoá đổi số thứ tự khi cuộn) hoặc đoạn chữ trong tiêu đề ô.
        Nút ba chấm chỉ hiện khi rê chuột -> tìm nút nằm trong vùng ảnh sau khi rê."""
        pos = self.pg.evaluate(
            """(key) => { const ims=[...document.querySelectorAll('img')].filter(i=>i.naturalWidth>=150 && i.getBoundingClientRect().width>40);
               let im; if (typeof key==='number') im=ims[key]; else if (String(key).startsWith('http')) im=ims.find(i=>(i.currentSrc||i.src)===key); else { im=ims.find(i=>{ let p=i; for(let k=0;k<5&&p;k++){ if((p.innerText||'').includes(key)) return true; p=p.parentElement;} return false; }); }
               if(!im) return null; im.scrollIntoView({block:'center'}); const r=im.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2]; }""", key)
        if not pos:
            raise RuntimeError(f"khong tim thay o anh {key!r} trong luoi")
        self.pg.mouse.move(pos[0], pos[1]); self.pg.wait_for_timeout(900)
        c = self.pg.evaluate(
            """(pos) => { const bs=[...document.querySelectorAll('button')].filter(b=>b.innerText.trim()==='more_vert' && b.getBoundingClientRect().width>0)
                 .map(b=>{const r=b.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2, Math.hypot(r.x+r.width/2-pos[0], r.y+r.height/2-pos[1])];}).sort((a,b)=>a[2]-b[2]); return bs[0]||null; }""", pos)
        if not c:
            raise RuntimeError("khong thay nut ba cham sau khi re chuot")
        self.pg.mouse.click(c[0], c[1]); self.pg.wait_for_timeout(800)
        self.pg.locator(".cdk-overlay-container").get_by_text("Tải xuống", exact=True).first.click(); self.pg.wait_for_timeout(1200)
        with self.pg.expect_download(timeout=timeout) as dl:
            self.pg.locator(".cdk-overlay-container").locator("*").filter(has_text=re.compile(r"^\s*" + res + r"\s")).last.click()
        dl.value.save_as(out_path)
        return out_path

    def _tile_menu(self, src):
        """Rê chuột vào ô ảnh có currentSrc==src (cuộn lưới tới khi thấy), bấm ba chấm; trả True nếu mở được menu."""
        for t in range(40):
            pos = self.pg.evaluate(
                """(key) => { const im=[...document.querySelectorAll('img')].filter(i=>i.naturalWidth>=150 && i.getBoundingClientRect().width>40).find(i=>(i.currentSrc||i.src)===key);
                   if(!im) return null; im.scrollIntoView({block:'center'}); const r=im.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2]; }""", src)
            if pos: break
            self.pg.mouse.wheel(0, 700); self.pg.wait_for_timeout(500)
        else:
            return False
        self.pg.mouse.move(pos[0], pos[1]); self.pg.wait_for_timeout(800)
        c = self.pg.evaluate(
            """(pos) => { const bs=[...document.querySelectorAll('button')].filter(b=>b.innerText.trim()==='more_vert' && b.getBoundingClientRect().width>0)
                 .map(b=>{const r=b.getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2, Math.hypot(r.x+r.width/2-pos[0], r.y+r.height/2-pos[1])];}).sort((a,b)=>a[2]-b[2]); return bs[0]||null; }""", pos)
        if not c: return False
        self.pg.mouse.click(c[0], c[1]); self.pg.wait_for_timeout(700)
        return True

    def rename_tile(self, src, new_name):
        """Đổi tên ô ảnh (menu ba chấm -> Đổi tên) để sau chọn lại theo tên cố định, khỏi tải lên lại."""
        if not self._tile_menu(src):
            raise RuntimeError("khong mo duoc menu o anh")
        self.pg.locator(".cdk-overlay-container").get_by_text("Đổi tên", exact=True).first.click(); self.pg.wait_for_timeout(900)
        self.pg.keyboard.press("Control+A"); self.pg.keyboard.type(new_name, delay=15); self.pg.keyboard.press("Enter"); self.pg.wait_for_timeout(1200)
        return True

    def attach_by_name(self, name, fallback_path=None):
        """Đính ảnh có sẵn trong thư viện theo TÊN: mở hộp chọn, GÕ tên vào ô 'Tìm kiếm thành phần' (danh sách chỉ hiện ảnh gần nhất,
        ảnh cũ nằm ngoài tầm nhìn), chọn mục khớp đúng tên. Không có thì tải fallback_path lên (nếu đưa), không thì báo lỗi."""
        self.click_composer_plus()
        try: self.click_text("Tất cả", scope=self.OVERLAY, x_range=(0, 420), wait=900)
        except RuntimeError: pass
        box = self.pg.locator(self.OVERLAY).locator("input[placeholder*='Tìm']").locator("visible=true")
        if box.count():
            box.first.click(); self.pg.keyboard.press("Control+A"); self.pg.keyboard.type(name, delay=15); self.pg.wait_for_timeout(1800)
        if not self.pick_by_name(name):
            if fallback_path:
                self.upload_in_picker(fallback_path); self.pick_by_name(name.split("__")[0] if False else __import__("os").path.basename(fallback_path))
            else:
                raise RuntimeError(f"khong thay anh ten {name!r} trong thu vien")
        try: self.click_text("Thêm vào câu lệnh", wait=1800, scope=self.OVERLAY)
        except RuntimeError: pass

    def _match_tile_src(self, key, top=40):
        """Địa chỉ ảnh kết quả (bản xem trước) có thể KHÁC địa chỉ ảnh thu nhỏ trong lưới. Tìm ô lưới đúng bằng NỘI DUNG HÌNH
        (so tương quan thu nhỏ >= 0,95) trong `top` ô đầu; trả địa chỉ ô lưới, hoặc None."""
        import io
        import numpy as np
        from PIL import Image
        def sig(im):
            a = np.asarray(im.convert("L").resize((48, 86)), dtype=np.float32); return (a - a.mean()) / (a.std() + 1e-6)
        try:
            ks = sig(Image.open(io.BytesIO(self.ctx.request.get(key).body())))
        except Exception:
            return None
        srcs = self.pg.evaluate("(n) => [...document.querySelectorAll('img')].filter(i=>i.naturalWidth>=150 && i.getBoundingClientRect().width>40).slice(0,n).map(i=>i.currentSrc||i.src)", top)
        if key in srcs: return key
        best = (0.0, None)
        for s in srcs:
            try:
                im = Image.open(io.BytesIO(self.ctx.request.get(s).body()))
                if abs(im.width / im.height - 9 / 16) > 0.03: continue
                c = float((sig(im) * ks).mean())
                if c > best[0]: best = (c, s)
            except Exception:
                continue
        return best[1] if best[0] >= 0.95 else None

    def save_generated(self, srcs, out_dir, name_prefix, res="2K", meta=None, stamp=None, start=1):
        """SAU KHI tạo ảnh: `srcs` = danh sách địa chỉ ảnh MỚI do wait_images trả về (đúng các ô vừa tạo, không đoán theo số thứ tự).
        Với MỖI ảnh dùng cùng một địa chỉ cho cả 3 việc: tải 2K -> đổi tên trong Flow '<name_prefix>_<HHMM>_<i>' -> ghi catalog.jsonl,
        rồi KIỂM ĐỒNG BỘ: so hình thu nhỏ của ô với tệp 2K vừa tải (tương quan >= 0,95); lệch thì đánh dấu sync_ok=false, không im lặng.
        meta: dict thông tin tạo ra ảnh (bước, lời nhắc, tên ảnh cha/nền/sản phẩm/neo mặt...). Trả [(tên_flow, đường_dẫn, sync_ok)]."""
        import os, json, io, time as _t
        import numpy as np
        from PIL import Image
        os.makedirs(out_dir, exist_ok=True)
        stamp = stamp or _t.strftime("%H%M"); out = []
        def sig(im):
            a = np.asarray(im.convert("L").resize((48, 86)), dtype=np.float32); return (a - a.mean()) / (a.std() + 1e-6)
        for i, src in enumerate(srcs, start):
            name = f"{name_prefix}_{stamp}_{i}"; path = os.path.join(out_dir, name + ".png")
            preview_src = src; src = self._match_tile_src(preview_src) or preview_src   # ô lưới thật (khớp theo nội dung)
            err = None
            for attempt in (1, 2):   # mỗi ảnh tự chịu lỗi: 1 ảnh treo không làm hỏng cả lô
                try:
                    self.download_image_hires(src, path, res, timeout=90000); err = None; break
                except Exception as e:
                    err = str(e)[:120]
                    try: self.pg.keyboard.press("Escape")
                    except Exception: pass
                    self.ensure_project()
            if err:
                with open(os.path.join(out_dir, "catalog.jsonl"), "a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"name": name, "file": None, "download_failed": err, "src": src[:120], **(meta or {})}, ensure_ascii=False) + chr(10))
                out.append((name, None, False)); continue
            try:
                thumb = Image.open(io.BytesIO(self.ctx.request.get(src).body())); sync_ok = float((sig(thumb) * sig(Image.open(path))).mean()) >= 0.95
            except Exception:
                sync_ok = False
            renamed = False
            try:
                self.rename_tile(src, name); renamed = True
            except Exception:
                pass
            self.pg.keyboard.press("Escape")
            rec = {"name": name, "file": path, "src": src[:120], "renamed_in_flow": renamed, "sync_ok": sync_ok, "time": _t.strftime("%Y-%m-%dT%H:%M:%S")}
            if meta: rec.update(meta)
            with open(os.path.join(out_dir, "catalog.jsonl"), "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + chr(10))
            out.append((name, path, sync_ok and renamed))
        return out

    def back_to_project(self):
        self.pg.mouse.click(40, 38)
        self.pg.wait_for_timeout(3000)
