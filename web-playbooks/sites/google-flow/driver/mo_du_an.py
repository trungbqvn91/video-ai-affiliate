"""Tao project Flow dau tien cho 1 tai khoan trong kho, DUNG lai truoc moi hop dieu khoan (nguoi dung tu bam).
Dung: python -X utf8 mo_du_an.py <ho_so> [--xem]   (--xem: khong tao, chi chup va doc lai trang du an dang mo)
Chrome cua tai khoan phai dang mo (start_chrome_flow.ps1). Khi trang co URL /project/<id> thi ghi vao tai-khoan.json."""
import json, os, re, sys
sys.stdout.reconfigure(encoding="utf-8")
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); KHO = os.path.join(os.path.dirname(HERE), "tai-khoan.json")
acc = sys.argv[1]; xem = "--xem" in sys.argv
d = json.load(open(KHO, encoding="utf-8")); tk = next(t for t in d["tai_khoan"] if t["ho_so"] == acc)
with sync_playwright() as p:
    ctx = p.chromium.connect_over_cdp(f"http://127.0.0.1:{tk['cong']}", timeout=30000).contexts[0]
    pg = next((x for x in ctx.pages if "/project/" in x.url), None)
    if not pg:
        pg = next((x for x in ctx.pages if "flow.google.com" in x.url), None) or ctx.new_page()
        pg.set_viewport_size({"width": 1284, "height": 805})
        if not xem:
            pg.goto("https://flow.google.com/", timeout=90000); pg.wait_for_timeout(8000)
            for nut in ("Skip", "Bỏ qua"):  # hộp giới thiệu trang chủ (KHÔNG phải điều khoản)
                b = pg.locator(".cdk-overlay-container").get_by_text(nut, exact=True)
                if pg.locator(".walkthrough-text").count() and b.count():
                    b.first.click(); pg.wait_for_timeout(1500)
            if not pg.get_by_text("Dự án mới", exact=False).count():  # 18/12: trang chủ mới, nút nằm trong tab "Dự án"
                pg.get_by_text("Dự án", exact=True).first.click(); pg.wait_for_timeout(3000)
            pg.get_by_text("Dự án mới", exact=False).first.click(); pg.wait_for_timeout(10000)
    pg.set_viewport_size({"width": 1284, "height": 805}); pg.wait_for_timeout(2000)
    m = re.search(r"https://flow\.google\.com/project/[0-9a-f-]{36}", pg.url)
    if m:
        tk["project"] = m.group(0); json.dump(d, open(KHO, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("URL", pg.url)
    hop = pg.locator("[role=dialog], .cdk-overlay-container")
    print("HOP THOAI:", " || ".join(t.strip().replace("\n", " / ")[:700] for t in hop.all_inner_texts() if t.strip()) or "(khong)")
    pg.screenshot(path=os.path.join(os.environ.get("TEMP", "."), f"duan_{acc}.png"))
    print("ANH", os.path.join(os.environ.get("TEMP", "."), f"duan_{acc}.png"))
