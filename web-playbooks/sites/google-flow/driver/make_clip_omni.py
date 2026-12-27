"""make_clip voi Omni 1.2 Flash 720p 8 s tren tai khoan thuong (24 tin dung). Cung tham so voi fashion-pipeline/make_clip.py, --max-cost 24.
Dung cho thu so sanh model (30/11/2026)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, r"D:\CLAUDE\video-factory\fashion-pipeline")
from flow_lib import Flow  # noqa: E402

nguon = open(os.path.join(HERE, "make_clip_lite.py"), encoding="utf-8").read()
exec(compile(nguon.split("Flow.set_video = set_video_lite")[0], "lite", "exec"))  # lay tat_tac_nhan, attach_frame dung chung


def set_video_omni(self, mode="Khung hình", res=None, secs=None, ratio="9:16", count=1):
    tat_tac_nhan(self)  # noqa: F821
    self.set_kind("Video")
    self.open_settings()
    r = dict(x_range=(500, 99999), y_range=(40, 760), scope=self.OVERLAY)
    ov = self.pg.locator(self.OVERLAY)
    mau = os.environ.get("OMNI_MODEL", "Omni 1.1 Flash")  # Trung 01/12: dung 1.1 cho tiet kiem (nua gia), ngung 05/12
    if mau not in ov.inner_text():
        ov.get_by_text(__import__("re").compile(r"^\s*(Omni \d|Veo \d)")).first.click()
        self.pg.wait_for_timeout(1500)
        ov.get_by_text(mau).last.click()
        self.pg.wait_for_timeout(1500)
    self.click_text(mode, **r)
    self.click_text(ratio, **r)
    self.click_text("720p", **r)
    self.click_text(f"x{count}", **r)
    giay = int(os.environ.get("OMNI_GIAY", "8"))
    if not ov.locator("input[type=range]").count():  # Omni 1.1: thoi luong la cac nut 4/6/8/10 giay
        self.click_text(f"{giay} giây", **r)
    elif f"{giay} giây" not in ov.inner_text():
        # thanh truot la chi so 0..7 ung voi 3..10 giay (do 30/11/2026) -> bam mui ten toi khi chu hien dung so giay
        s = ov.locator("input[type=range]").first
        s.focus()
        phim = "ArrowLeft" if int(s.input_value()) + 3 > giay else "ArrowRight"
        for _ in range(10):
            if f"{giay} giây" in ov.inner_text():
                break
            self.pg.keyboard.press(phim)
            self.pg.wait_for_timeout(300)
    bang = ov.inner_text()
    c = self.cost_text()
    self.close_popup()
    if mau not in bang or f"{giay} giây" not in bang:
        raise RuntimeError(f"mo hinh/thoi luong khong phai {mau} {giay} giay, dung")
    chip = self.chip_text()
    if f"{giay} giây" not in chip:  # kiem tren chip that (bang cai dat liet ke ca cac lua chon)
        raise RuntimeError(f"chip khong dung {giay} giay: {chip}")
    print("chip:", chip)
    return c


Flow.set_video = set_video_omni
Flow.attach_frame = attach_frame  # noqa: F821
import make_clip  # noqa: E402

sys.exit(make_clip.main())
