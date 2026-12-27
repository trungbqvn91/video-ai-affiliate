r"""Kiểm thành phẩm video review (mỹ phẩm/đồ dùng) có giọng đọc bằng Gemini xem + nghe. Không tốn Claude.
Dùng: python -X utf8 kiem_video.py <video.mp4> [--loi <file_lời.txt>] [--model gemini-3.5-flash]
Ra: <video>.kiem.json. Gemini KHÔNG bắt được mọi lỗi hình (đã biết: miếng đồ ăn mọc thêm) -> vẫn phải xem bảng khung hình.
"""
import argparse, json, os, re, shutil, sys, tempfile, time
sys.stdout.reconfigure(encoding="utf-8")

PROMPT = """Bạn kiểm duyệt video review sản phẩm trên TikTok Việt Nam trước khi đăng. Xem và NGHE toàn bộ video.
{loi}
Trả về MỘT object JSON (không phải mảng) với các khóa:
"loi_doc_nghe_duoc" (chép nguyên văn), "khop_loi_goc" (true/false/null nếu không có lời gốc), "cho_doc_sai" (danh sách),
"giong_tu_nhien_1_10", "giong_vung_mien", "co_giong_la_ngoai_loi_doc" (true/false),
"loi_va_hinh_khop" (lời nói tới hành động nào thì hình có đang chiếu hành động đó không; nêu chỗ lệch kèm giây),
"chu_tren_man_hinh" (liệt kê; có che sản phẩm không), "logo_bao_bi_bi_ve_sai" (danh sách giây+mô tả),
"tay_ngon_bat_thuong" (danh sách), "vat_the_xuat_hien_bien_mat_vo_ly" (danh sách),
"bieu_tuong_ngoi_sao_goc_phai_duoi" (true/false), "tieng_bup_hoac_cat_cut" (danh sách giây),
"hook_2_giay_dau_1_10", "ly_do_hook", "tong_the_dang_duoc" (true/false), "can_sua" (danh sách ngắn).
Chỉ ghi điều quan sát được."""


def khoa():
    env = open(r"D:\CLAUDE\_shared-keys.env", encoding="utf-8").read()
    return [m.strip().strip('"') for m in re.findall(r"^GEMINI_API_KEY_?\w*=(.+)$", env, re.M)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("--loi"); ap.add_argument("--model", default="gemini-3.5-flash")
    a = ap.parse_args()
    from google import genai
    loi = ""
    if a.loi:
        loi = "LỜI ĐỌC GỐC (để so): " + open(a.loi, encoding="utf-8-sig").read().strip()
    tmp = os.path.join(tempfile.mkdtemp(), "video.mp4"); shutil.copy2(a.video, tmp)  # tên ASCII cho upload
    loi_cuoi = None
    # 23/12: flash free chi 20 luot/ngay -> het luot NGAY thi chuyen thang sang flash-lite (500/ngay), khong cho 45 s vo ich
    models = [a.model] + [m for m in ("gemini-3.5-flash-lite",) if m != a.model]
    for model in models:
        for vong in range(3):
            het_ngay = 0
            for k in khoa():
                try:
                    c = genai.Client(api_key=k)
                    f = c.files.upload(file=tmp)
                    while f.state.name == "PROCESSING":
                        time.sleep(3); f = c.files.get(name=f.name)
                    r = c.models.generate_content(model=model, contents=[f, PROMPT.format(loi=loi)],
                                                  config={"temperature": 0, "response_mime_type": "application/json"})
                    d = json.loads(r.text)
                    if isinstance(d, list):
                        d = d[0] if d else {}
                    d["_model"] = model
                    out = a.video + ".kiem.json"
                    json.dump(d, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                    print(json.dumps(d, ensure_ascii=False, indent=1)); return
                except Exception as e:
                    loi_cuoi = e
                    if not re.search(r"429|503|RESOURCE_EXHAUSTED|UNAVAILABLE|quota|not found", str(e), re.I):
                        raise
                    if re.search(r"PerDay|per day", str(e), re.I):
                        het_ngay += 1
            if het_ngay == len(khoa()):
                print(f"{model}: het luot ngay o moi khoa -> doi model", file=sys.stderr)
                break
            time.sleep(45)
    sys.exit(f"Gemini lỗi: {loi_cuoi}")


if __name__ == "__main__":
    main()
