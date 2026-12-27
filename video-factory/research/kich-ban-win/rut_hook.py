r"""Rút GÓC NHÌN / HOOK / CHUỖI CẢNH từ các video win đã phân tích của 1 sản phẩm → bảng `hook` + báo cáo .md.

Dùng: python -X utf8 rut_hook.py <product_id> [--toi-da 30] [--model gemini-3.5-flash-lite]

Nguyên tắc (Trung chốt 26/11/2026): mọi video Hub đều WIN, mỗi video là một góc nhìn đáng học; không xếp hơn kém
theo view; ưu tiên video MỚI. Cỡ mẫu "đủ" = thêm video (mới→cũ) không còn ra góc nhìn mới (đường cong bão hoà).

Gemini (miễn phí) đọc bản TÓM TẮT từng video trong kho (không đọc video lại) và gom thành các góc nhìn; code tự tính
đường cong bão hoà từ việc gán video→góc nhìn. Claude chỉ cần đọc báo cáo .md ngắn → tiết kiệm Claude.
Ra: sp/<product_id>/GOC-NHIN.md + sp/<product_id>/goc_nhin.json + dòng trong bảng hook.
"""
import argparse
import json
import os
import re
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kho_kich_ban as kho  # noqa: E402

SCHEMA = {
    "type": "object",
    "properties": {
        "goc_nhin": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "ma": {"type": "string", "description": "mã ngắn GN1, GN2..."},
                    "ten": {"type": "string", "description": "tên góc nhìn, vd 'khoe màu cận cảnh trên mắt'"},
                    "mo_ta": {"type": "string"},
                    "video_ids": {"type": "array", "items": {"type": "string"}},
                    "hook_loi_mau": {"type": "array", "items": {"type": "string"},
                                     "description": "câu mở đầu NGUYÊN VĂN lấy từ các video thuộc góc nhìn"},
                    "hook_hinh": {"type": "string", "description": "cảnh 0-3 giây điển hình"},
                    "chu_chen_mau": {"type": "array", "items": {"type": "string"}},
                    "chuoi_canh": {"type": "array", "items": {"type": "string"},
                                   "description": "chuỗi VAI TRÒ cảnh ngắn gọn theo thứ tự, vd ['hook mặt người cầm hộp','mở nắp','quẹt thử tay','đánh lên mắt','chốt giỏ hàng']"},
                    "co_nguoi_truoc_ong_kinh": {"type": "boolean"},
                    "chuyen_the": {"type": "string", "enum": ["flow_tay_pov", "flow_nhan_vat", "chi_loi"],
                                   "description": "flow_tay_pov: dựng lại bằng tay cầm sản phẩm; flow_nhan_vat: cần nhân vật (LinhVP02) trước ống kính; chi_loi: hình không dựng được (quay màn hình, live...), chỉ mượn lời"},
                    "cach_dung_lai": {"type": "string", "description": "gợi ý dựng bằng Flow + lời đọc giọng nam Adam (Flow không nói)"},
                    "can_loc": {"type": "string", "description": "claim công dụng/giá theo thời điểm/tên thương hiệu khác cần bỏ hoặc kiểm; rỗng nếu không"},
                },
                "required": ["ma", "ten", "mo_ta", "video_ids", "hook_loi_mau", "hook_hinh", "chuoi_canh",
                             "co_nguoi_truoc_ong_kinh", "chuyen_the", "cach_dung_lai", "can_loc"],
            },
        },
        "nhan_xet_chung": {"type": "string", "description": "điểm chung mọi video (giọng, độ dài, nhịp, cách chốt)"},
    },
    "required": ["goc_nhin", "nhan_xet_chung"],
}

PROMPT = """Bạn là biên kịch video bán hàng TikTok Việt Nam. Dưới đây là TÓM TẮT {n} video ĐANG BÁN TỐT của CÙNG một sản phẩm
"{ten}", xếp từ MỚI ĐĂNG nhất tới cũ. Tất cả đều là video win: KHÔNG đánh giá video nào hơn video nào.

Nhiệm vụ: gom các video thành các GÓC NHÌN nội dung khác nhau (cách mở đầu + cách dẫn dắt khác nhau rõ rệt).
- Mỗi video thuộc đúng MỘT góc nhìn chính (video_ids không trùng giữa các góc nhìn, đủ mọi video).
- Hai video chỉ khác chữ nhưng cùng cách mở đầu và dẫn dắt → cùng góc nhìn. Đừng chia vụn; cũng đừng gộp hai cách mở đầu khác hẳn nhau.
- `hook_loi_mau`: chép NGUYÊN VĂN câu mở đầu từ dữ liệu (không bịa). Video không có giọng thì lấy chữ chèn.
- Video của chúng tôi làm bằng AI (Google Flow): cảnh tay cầm sản phẩm POV, hoặc nhân vật nữ cố định trước ống kính; lời đọc lồng giọng nam "Adam" (Flow không tự nói). Ghi `chuyen_the` và `cach_dung_lai` theo khả năng đó.
- `can_loc`: claim công dụng/tuyệt đối, giá/sale theo thời điểm, tên thương hiệu khác.

Dữ liệu (JSON, mỗi dòng 1 video):
{du_lieu}
"""


def khoa_gemini():
    env = open(r"D:\CLAUDE\_shared-keys.env", encoding="utf-8").read()
    return [m.strip().strip('"') for m in re.findall(r"^GEMINI_API_KEY_?\w*=(.+)$", env, re.M)]


def tom_tat_video(r):
    d = json.loads(r["json_day_du"] or "{}")
    ai = d.get("quan_sat_ai") or d
    tl = ai.get("dong_thoi_gian", []) or []
    canh = [f'{x.get("tu_giay")}-{x.get("den_giay")}s: {x.get("tren_hinh", "")[:90]} [{x.get("vai_tro_doan_nay", "")[:50]}]'
            for x in tl][:12]
    chot = [k.get("nguyen_van", "")[:100] for k in (ai.get("keu_goi_mua") or [])][:2]
    return {
        "video_id": r["video_id"], "dang": r["dang_luc_vn"], "nguoi_dang": r["creator"],
        "luot_xem_tham_khao": r["views"], "dai_s": r["thoi_luong_s"],
        "co_mat_nguoi": bool(r["co_mat_nguoi"]), "co_giong": bool(r["co_giong_noi"]),
        "canh_0_3s": (r["canh_mo_dau"] or "")[:400], "cau_mo_dau": r["cau_mo_dau"], "chu_mo_dau": r["chu_mo_dau"],
        "y_do_hook": r["kieu_hook"], "loi_thoai": (r["loi_thoai"] or "")[:500], "chuoi_canh": canh, "chot": chot,
    }


def goi_gemini(prompt, model):
    from google import genai
    loi = None
    for vong in range(3):
        for k in khoa_gemini():
            try:
                c = genai.Client(api_key=k)
                resp = c.models.generate_content(model=model, contents=[prompt], config={
                    "temperature": 0, "response_mime_type": "application/json", "response_json_schema": SCHEMA})
                return json.loads(resp.text)
            except Exception as e:  # 429/503 -> khoá khác / chờ
                loi = e
                if not re.search(r"429|503|RESOURCE_EXHAUSTED|UNAVAILABLE|quota", str(e), re.I):
                    raise
        time.sleep(45)
    raise RuntimeError(f"Gemini lỗi sau 3 vòng: {loi}")


def bao_hoa(thu_tu_video, gn):
    """Đường cong: sau k video (mới→cũ) đã thấy bao nhiêu góc nhìn."""
    vid2gn = {v: g["ma"] for g in gn for v in g["video_ids"]}
    da_thay, duong = set(), []
    for i, v in enumerate(thu_tu_video, 1):
        g = vid2gn.get(v)
        moi = g is not None and g not in da_thay
        if g:
            da_thay.add(g)
        duong.append({"k": i, "video_id": v, "goc_nhin": g, "moi": moi, "so_goc_nhin": len(da_thay)})
    # điểm đủ mẫu: video cuối cùng còn mang góc nhìn mới
    k_cuoi_moi = max([d["k"] for d in duong if d["moi"]] or [0])
    return duong, k_cuoi_moi


def anh_mo_dau(con, product_id, gn, out_path, moi_goc=3):
    """Ghép khung hình giây 0-2 (storyboard) của <moi_goc> video MỚI nhất mỗi góc nhìn -> 1 ảnh.
    Trung chốt 26/11/2026: cảnh mở đầu của video mình PHẢI học theo khung hình thật này (không chỉ mô tả chữ)."""
    from PIL import Image, ImageDraw
    order = {r[0]: r[1] or 0 for r in con.execute("SELECT video_id, dang_luc_unix FROM video_nguon WHERE product_id=?", (product_id,))}
    rows = []
    for g in gn:
        for v in sorted(g["video_ids"], key=lambda x: -order.get(x, 0))[:moi_goc]:
            r = con.execute("SELECT storyboard, cau_mo_dau FROM phan_tich WHERE video_id=?", (v,)).fetchone()
            if r and r[0] and os.path.exists(r[0]):
                im = Image.open(r[0]).convert("RGB"); h = 300; im = im.resize((int(im.width * h / im.height), h))
                c = Image.new("RGB", (im.width, h + 30)); ImageDraw.Draw(c).text((5, 8), f"{g['ma']} {v[-6:]}: {(r[1] or '')[:70]}", fill="yellow")
                c.paste(im, (0, 30)); rows.append(c)
    if not rows:
        return None
    W = max(r.width for r in rows); out = Image.new("RGB", (W, sum(r.height for r in rows)), "white"); y = 0
    for r in rows:
        out.paste(r, (0, y)); y += r.height
    out.save(out_path, quality=80)
    return out_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("product_id")
    ap.add_argument("--toi-da", type=int, default=30)
    ap.add_argument("--model", default="gemini-3.5-flash-lite")
    a = ap.parse_args()
    con = kho.mo()
    sp = con.execute("SELECT * FROM san_pham WHERE product_id=?", (a.product_id,)).fetchone()
    rows = con.execute("""SELECT v.video_id, v.dang_luc_vn, v.creator, v.views, v.thoi_luong_s, p.*
        FROM video_nguon v JOIN phan_tich p USING(video_id) WHERE v.product_id=?
        ORDER BY v.dang_luc_unix DESC LIMIT ?""", (a.product_id, a.toi_da)).fetchall()
    if not rows:
        sys.exit("chưa có video nào phân tích cho SP này — chạy quet_video_sp.py trước")
    du_lieu = [tom_tat_video(r) for r in rows]
    ten = (sp["ten"] if sp else a.product_id) or a.product_id
    kq = goi_gemini(PROMPT.format(n=len(du_lieu), ten=ten, du_lieu="\n".join(
        json.dumps(x, ensure_ascii=False) for x in du_lieu)), a.model)
    gn = kq["goc_nhin"]
    ids = [r["video_id"] for r in rows]
    gan = [v for g in gn for v in g["video_ids"]]
    thieu = [v for v in ids if v not in gan]
    duong, k_du = bao_hoa(ids, gn)

    # chạy lại = thay toàn bộ hook rút tự động cũ của SP (Gemini gom nhóm khác nhau giữa các lần)
    con.execute("DELETE FROM hook WHERE product_id=? AND loai IN ('loi','hinh')", (a.product_id,))
    for g in gn:
        nguon = g["video_ids"][0] if g["video_ids"] else None
        for cau in g.get("hook_loi_mau", []):
            kho.ghi_hook(con, product_id=a.product_id, video_id=nguon, loai="loi", noi_dung=cau, kieu_hook=g["ten"],
                         chuyen_the=g["chuyen_the"], cach_chuyen_the=g["cach_dung_lai"], can_loc=g.get("can_loc"))
        kho.ghi_hook(con, product_id=a.product_id, video_id=nguon, loai="hinh",
                     noi_dung=g["hook_hinh"] + " || chuỗi cảnh: " + " → ".join(g["chuoi_canh"]),
                     kieu_hook=g["ten"], chuyen_the=g["chuyen_the"], cach_chuyen_the=g["cach_dung_lai"],
                     can_loc=g.get("can_loc"))
    con.commit()

    out_dir = os.path.join(HERE, "sp", a.product_id)
    os.makedirs(out_dir, exist_ok=True)
    json.dump({"goc_nhin": gn, "nhan_xet_chung": kq.get("nhan_xet_chung"), "bao_hoa": duong, "k_du_mau": k_du,
               "video_chua_gan": thieu, "model": a.model, "luc": kho.bay_gio()},
              open(os.path.join(out_dir, "goc_nhin.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    L = [f"# Góc nhìn win — {ten}", "",
         f"{len(rows)} video đã phân tích (mới→cũ), {len(gn)} góc nhìn. Video cuối còn mang góc nhìn MỚI: thứ {k_du}/{len(rows)}"
         + (f" → sau đó {len(rows) - k_du} video liên tiếp không ra góc nhìn mới." if k_du < len(rows) else " → CHƯA bão hoà, nên quét thêm."),
         "", "Đường cong (k: số góc nhìn): " + " ".join(f"{d['k']}:{d['so_goc_nhin']}{'*' if d['moi'] else ''}" for d in duong),
         "", f"**Chung:** {kq.get('nhan_xet_chung', '')}", ""]
    if thieu:
        L.append(f"⚠ Gemini bỏ sót {len(thieu)} video: {', '.join(thieu)}\n")
    for g in gn:
        L += [f"## {g['ma']} · {g['ten']} ({len(g['video_ids'])} video) — {g['chuyen_the']}", g["mo_ta"], "",
              "- Hook lời: " + " | ".join(f"“{c}”" for c in g["hook_loi_mau"][:4]),
              f"- Hook hình: {g['hook_hinh']}",
              "- Chữ chèn: " + " | ".join(g.get("chu_chen_mau", [])[:3]),
              "- Chuỗi cảnh: " + " → ".join(g["chuoi_canh"]),
              f"- Dựng lại: {g['cach_dung_lai']}",
              f"- Cần lọc: {g.get('can_loc') or '—'}",
              "- Video: " + ", ".join(g["video_ids"]), ""]
    anh = anh_mo_dau(con, a.product_id, gn, os.path.join(out_dir, "MO-DAU-WIN.jpg"))
    if anh:
        L.insert(6, f"**Cảnh mở đầu thật (giây 0–2) theo góc nhìn:** `{anh}` — ảnh neo/cảnh mở đầu của mình phải bám theo ảnh này (Trung chốt 26/11/2026).\n")
    open(os.path.join(out_dir, "GOC-NHIN.md"), "w", encoding="utf-8").write("\n".join(L))
    print("\n".join(L[:6]))
    print("→", os.path.join(out_dir, "GOC-NHIN.md"))


if __name__ == "__main__":
    main()
