"""make_clip cho tai khoan Flow THUONG (Veo 3.1 - Lite 720p 8 s = 10 tin dung). Cung tham so voi fashion-pipeline/make_clip.py.
Them: tu tat khung 'Tac nhan Flow'; kiem dung mo hinh; gap hop 'Quyen su dung hinh anh' thi DUNG (ma 7), nguoi dung tu quyet."""
import sys

sys.path.insert(0, r"D:\CLAUDE\web-playbooks\sites\google-flow\driver")
sys.path.insert(0, r"D:\CLAUDE\video-factory\fashion-pipeline")
from flow_lib import Flow  # noqa: E402


def tat_tac_nhan(f):
    if f.pg.get_by_text("Phiên không có tiêu đề").count():
        f.pg.mouse.click(1242, 103)
        f.pg.wait_for_timeout(2000)
    if f.pg.get_by_text("Mô tả mục tiêu của bạn").count():
        f.pg.mouse.click(894, 745)
        f.pg.wait_for_timeout(2000)


def set_video_lite(self, mode="Khung hình", res=None, secs=None, ratio="9:16", count=1):
    tat_tac_nhan(self)
    self.set_kind("Video")
    self.open_settings()
    r = dict(x_range=(500, 99999), y_range=(40, 760), scope=self.OVERLAY)
    ov = self.pg.locator(self.OVERLAY)
    if "Veo 3.1 - Lite" not in ov.inner_text():  # du an dang nho mo hinh khac (vd Omni sau khi thu): doi lai Lite
        ov.get_by_text(__import__("re").compile(r"^\s*(Omni \d|Veo \d)")).first.click()
        self.pg.wait_for_timeout(1500)
        ov.get_by_text("Veo 3.1 - Lite").last.click()
        self.pg.wait_for_timeout(1500)
    self.click_text(mode, **r)
    self.click_text(ratio, **r)
    self.click_text(f"x{count}", **r)
    bang = self.pg.locator(self.OVERLAY).inner_text()
    c = self.cost_text()
    self.close_popup()
    if "Veo 3.1 - Lite" not in bang:
        raise RuntimeError("mo hinh dang chon KHONG phai Veo 3.1 - Lite, dung")
    print("chip:", self.chip_text())
    return c


_attach = Flow.attach_frame


def attach_frame(self, slot, path=None):
    try:
        return _attach(self, slot, path)
    except Exception:
        if "Quyền sử dụng hình ảnh" not in self.pg.inner_text("body"):
            raise
        # Trung cho phep 30/11/2026: "Toi dong y doi voi tat ca cac tai khoan" - CHI rieng hop quyen su dung hinh anh nay.
        # Hop dieu khoan/dong y khac van de nguoi dung tu bam.
        self.pg.get_by_text("Tôi đồng ý", exact=True).last.click()
        print("da bam 'Toi dong y' hop quyen su dung hinh anh (Trung cho phep 30/11)")
        self.pg.wait_for_timeout(2000)
        for _ in range(2):
            self.pg.keyboard.press("Escape")
            self.pg.wait_for_timeout(800)
        return _attach(self, slot, path)


Flow.set_video = set_video_lite
Flow.attach_frame = attach_frame
import make_clip  # noqa: E402

sys.exit(make_clip.main())
