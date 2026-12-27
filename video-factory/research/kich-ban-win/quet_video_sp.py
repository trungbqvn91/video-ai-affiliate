r"""Quét video WIN của 1 sản phẩm từ Hub → tải → phân tích (hook, cảnh mở đầu, lời) → ghi kho_kich_ban.db.

Dùng:
  python -X utf8 quet_video_sp.py <product_id> [--tu-khoa "rocksweet"] [--so-video 8] [--chi-hub]
                                  [--whisper small] [--model gemini-3.5-flash-lite]

Thứ tự ưu tiên (Trung chốt 26/11/2026): video MỚI ĐĂNG trước. Video đã phân tích thì bỏ qua (khoá theo video_id),
nên chạy lại cho cùng sản phẩm chỉ tốn công cho video mới.

Nguồn:
  - Hub /api/top/rows?table=seller_video_links&product_id=  (14 ngày, mọi video gắn SP, không có view)
  - Hub /api/top/search?q=<tu_khoa>  (90 ngày, có view/GMV khi video từng lọt top 100), lọc đúng product_id
Tải: skill tiktok-tai-video (tai_tiktok.py). Phân tích: script-factory pipeline/vision/vision_worker.py
(ffmpeg đo khách quan + Whisper lời có mốc giây + Gemini xem 3 giây đầu) — GỌI, không sửa code bên đó.
Khoá: Hub đọc từ tiktok-scraper/secrets; Gemini từ D:\CLAUDE\_shared-keys.env (xoay khoá khi 429). Không in khoá.
"""
import argparse
import datetime
import glob
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kho_kich_ban as kho  # noqa: E402

HUB = os.environ.get("HUB_URL", "")
TAI = os.path.expanduser(r"~\.claude\skills\tiktok-tai-video\scripts\tai_tiktok.py")
VISION = r"D:\CLAUDE\script-factory\pipeline\vision\vision_worker.py"
VN = datetime.timezone(datetime.timedelta(hours=7))


def khoa_hub():
    cfg = json.load(open(r"D:\CLAUDE\tiktok-scraper\secrets\hub-prod.local.json", encoding="utf-8"))
    return str(cfg["CONSUMER_KEYS"]).split(",")[0].split(":", 1)[1].strip()


def khoa_gemini():
    env = open(r"D:\CLAUDE\_shared-keys.env", encoding="utf-8").read()
    return [m.strip().strip('"') for m in re.findall(r"^GEMINI_API_KEY_?\w*=(.+)$", env, re.M)]


def hub(path, key, **q):
    r = urllib.request.Request(HUB + path + "?" + urllib.parse.urlencode(q),
                               headers={"X-Api-Key": key, "User-Agent": "sonnet-hub-client/1.0"})
    for lan in range(3):
        try:
            return json.loads(urllib.request.urlopen(r, timeout=90).read())
        except Exception:
            if lan == 2:
                raise
            time.sleep(4)


def keo_hub(con, pid, tu_khoa):
    key = khoa_hub()
    links = hub("/api/top/rows", key, table="seller_video_links", product_id=pid, limit=200).get("rows", [])
    time.sleep(0.8)
    sv = []
    ten = None
    for q in [k for k in (tu_khoa or []) if k]:
        d = hub("/api/top/search", key, q=q, days=90, recent_days=0, sort="recent", limit=200)
        for p in d.get("products", []):
            if p.get("product_id") == pid:
                ten = ten or p.get("product_name")
        sv += [v for v in d.get("videos", []) if v.get("product_id") == pid]
        time.sleep(0.8)
    kho.ghi_san_pham(con, pid, ten=ten)
    for r in links:
        t = r.get("create_time")
        kho.ghi_video_nguon(con, dict(
            video_id=r["public_video_id"], product_id=pid, url=r.get("public_video_url"),
            creator=r.get("creator_name"), creator_id=r.get("creator_id"), tieu_de=r.get("title"),
            dang_luc_unix=t, dang_luc_vn=datetime.datetime.fromtimestamp(t, VN).strftime("%Y-%m-%d %H:%M") if t else None))
    for v in sv:
        m = v.get("has_metrics")
        kho.ghi_video_nguon(con, dict(
            video_id=v["video_id"], product_id=pid, url=v.get("url"), creator=v.get("creator_name"),
            creator_id=v.get("creator_id"), tieu_de=v.get("title"), dang_luc_unix=v.get("create_time"),
            dang_luc_vn=v.get("create_time_vn"),
            views=v.get("views") if m else None, likes=v.get("likes") if m else None,
            comments=v.get("comments") if m else None, shares=v.get("shares") if m else None,
            gmv_low=v.get("gmv_low") if m else None, gmv_high=v.get("gmv_high") if m else None,
            nguon_so_lieu="hub_top100" if m else None, so_lieu_luc=kho.bay_gio() if m else None))
    con.commit()
    return len(links), len(sv)


def co_hinh(f):
    """File mp4 có luồng HÌNH không. yt-dlp đôi khi trả mp4 chỉ có tiếng (mp3) mà skill vẫn coi là xong (gặp 26/11)."""
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_type",
                        "-of", "csv=p=0", f], capture_output=True, text=True)
    return "video" in p.stdout


def tai_video(v, thu_muc):
    os.makedirs(thu_muc, exist_ok=True)
    vid = v["video_id"]
    url = v["url"] or f"https://www.tiktok.com/@/video/{vid}"
    if "/@/" in url:
        url = url.replace("/@/", "/@_/")
    co = [f for f in glob.glob(os.path.join(thu_muc, f"*{vid}*.mp4"))]
    if not co:
        subprocess.run([sys.executable, "-X", "utf8", TAI, url, "--out", thu_muc],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        co = glob.glob(os.path.join(thu_muc, f"*{vid}*.mp4"))
    if co and not co_hinh(co[0]):
        # chỉ có tiếng -> xoá, tải lại bỏ qua yt-dlp (dùng tikwm/tikvid...)
        for f in co + glob.glob(os.path.join(thu_muc, "_ascii", f"{vid}.mp4")):
            try:
                os.remove(f)
            except OSError:
                pass
        subprocess.run([sys.executable, "-X", "utf8", TAI, url, "--out", thu_muc, "--khong-ytdlp", "--lam-lai"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        co = glob.glob(os.path.join(thu_muc, f"*{vid}*.mp4"))
        if co and not co_hinh(co[0]):
            return None, "chi_co_tieng"
    if not co:
        return None, None
    # Gemini files.upload đặt tên file vào header HTTP -> tên có dấu tiếng Việt làm lỗi 'ascii' codec.
    # Phân tích trên bản sao tên chỉ là mã video.
    ascii_path = os.path.join(thu_muc, "_ascii", f"{vid}.mp4")
    if not os.path.exists(ascii_path):
        os.makedirs(os.path.dirname(ascii_path), exist_ok=True)
        try:
            os.link(co[0], ascii_path)
        except OSError:
            import shutil
            shutil.copy2(co[0], ascii_path)
    meta = None
    js = glob.glob(os.path.join(thu_muc, f"*{vid}*.json"))
    if js:
        try:
            meta = json.load(open(js[0], encoding="utf-8-sig"))
        except Exception:
            meta = None
    return ascii_path, meta


def so_lieu_tu_meta(meta):
    """Lấy view/like từ file thông tin của skill tải (tên khoá có thể khác nhau giữa các nguồn)."""
    if not isinstance(meta, dict):
        return {}
    phang = {}

    def duyet(o, tien_to=""):
        if isinstance(o, dict):
            for k, val in o.items():
                duyet(val, k.lower())
        elif isinstance(o, (int, float)) and tien_to:
            phang.setdefault(tien_to, o)
    duyet(meta)
    out = {}
    for dich, ung in {"views": ["play_count", "playcount", "view_count", "views", "luot_xem"],
                      "likes": ["digg_count", "like_count", "likes", "luot_thich"],
                      "comments": ["comment_count", "comments", "binh_luan"],
                      "shares": ["share_count", "shares", "chia_se"],
                      "thoi_luong_s": ["duration", "thoi_luong", "thoi_luong_giay"]}.items():
        for u in ung:
            if u in phang:
                out[dich] = phang[u]
                break
    return out


def phan_tich(file_video, storyboard_dir, whisper, model, khoa_list):
    loi_cuoi = None
    # Gemini free hay 503 "high demand" / 429: xoay khoá, hết khoá thì chờ 45 s rồi thử lại, tối đa 3 vòng.
    lan_thu = [k for _ in range(3) for k in (khoa_list or [None])]
    for i, k in enumerate(lan_thu):
        if i and i % max(1, len(khoa_list or [None])) == 0:
            time.sleep(45)
        env = dict(os.environ, GEMINI_API_KEY=k or "", PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, "-X", "utf8", VISION, file_video, "--model", model,
                            "--storyboard-dir", storyboard_dir, "--whisper-model", whisper],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=900)
        out = p.stdout.split("===KET-QUA===", 1)[-1].strip()
        try:
            d = json.loads(out)
        except Exception:
            d = {"ok": False, "loi": "khong doc duoc ket qua: " + (out[-300:] or p.stderr[-300:])}
        if d.get("ok") is not False:
            return d
        loi_cuoi = d.get("loi")
        if not re.search(r"429|RESOURCE_EXHAUSTED|quota|503|UNAVAILABLE", str(loi_cuoi), re.I):
            break
        time.sleep(5)
    return {"ok": False, "loi": loi_cuoi}


def tom_tat(d):
    ai = d.get("quan_sat_ai") or d
    b = ai.get("ba_giay_dau", {}) or {}
    dkq = d.get("do_khach_quan", {}) or {}
    qh = ai.get("quan_he_hinh_loi", {}) or {}
    tl = ai.get("dong_thoi_gian", []) or []
    canh = " | ".join(b.get(f"khung_hinh_giay_{i}", "") for i in range(4) if b.get(f"khung_hinh_giay_{i}"))
    loi = " ".join(x.get("loi_noi", "") for x in tl).strip()
    # Whisper tiếng Việt hay BỊA câu khi video chỉ có nhạc (đã gặp 26/11: "Hãy subscribe cho kênh Ghiền Mì Gõ").
    if re.search(r"Ghiền Mì Gõ|subscribe|đăng ký kênh|La La School|bỏ lỡ những video hấp dẫn", loi, re.I):
        loi = ""
    co_mat = b.get("co_mat_nguoi_ngay_dau")
    return dict(
        goc_quay=(ai.get("cach_quay", {}) or {}).get("cam_may_the_nao"),
        co_mat_nguoi=int(bool(co_mat or qh.get("nguoi_noi_co_mat_tren_hinh"))),
        co_giong_noi=int(bool(loi)),
        giong_vao_tu_giay=dkq.get("giong_vao_tu_giay"),
        so_lan_cat_3s_dau=dkq.get("so_lan_cat_trong_3s_dau"),
        cau_mo_dau=b.get("cau_mo_dau_nguyen_van"),
        canh_mo_dau=canh,
        chu_mo_dau=b.get("chu_overlay_trong_3s_dau"),
        kieu_hook=b.get("y_do_cua_hook"),
        loi_thoai=loi,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("product_id")
    ap.add_argument("--tu-khoa", action="append", help="cụm trong TÊN sản phẩm để tìm video có số liệu (lặp được)")
    ap.add_argument("--so-video", type=int, default=30, help="số video MỚI NHẤT chưa phân tích sẽ xử lý. Phân tích không tốn Claude (Gemini free + Whisper máy) nên mặc định lấy rộng; cỡ mẫu đủ đang khảo sát 26/11")
    ap.add_argument("--chi-hub", action="store_true", help="chỉ kéo danh sách từ Hub, không tải/phân tích")
    ap.add_argument("--whisper", default="small")
    ap.add_argument("--model", default="gemini-3.5-flash-lite")
    ap.add_argument("--song-song", type=int, default=3, help="số video xử lý cùng lúc (mỗi luồng 1 khoá Gemini; 27/11: 3 nhanh ~3 lần)")
    ap.add_argument("--cat-dau", type=float, default=0, help="chỉ phân tích N giây ĐẦU mỗi video (0 = cả video). Nhanh hơn, mất phần chốt cuối")
    ap.add_argument("--ids-kalodata", help="file JSON do goi.mjs kalodata product/detail/video/queryList trả về (15/12/2026): nạp video BÁN NHIỀU NHẤT (có doanh thu/view) vào kho và CHỈ phân tích các video này, bỏ qua danh sách Hub")
    ap.add_argument("--top", type=int, default=10, help="với --ids-kalodata: lấy N video đầu (đã xếp theo doanh thu)")
    a = ap.parse_args()
    pid = a.product_id
    con = kho.mo()
    ids_kd = []
    if a.ids_kalodata:
        n_link = n_search = 0
        raw = open(a.ids_kalodata, encoding="utf-8-sig").read()
        for v in json.loads(raw[raw.index("{"):])["data"]["data"][:a.top]:
            ids_kd.append(str(v["id"]))
            kho.ghi_san_pham(con, pid)
            kho.ghi_video_nguon(con, dict(video_id=str(v["id"]), product_id=pid, url=None, tieu_de=v.get("description"),
                                          dang_luc_vn=(v.get("create_time") or "")[:16].replace("/", "-"),
                                          nguon_so_lieu="kalodata", so_lieu_luc=kho.bay_gio()))
        con.commit()
    else:
        n_link, n_search = keo_hub(con, pid, a.tu_khoa)
    tong = con.execute("SELECT COUNT(*) FROM video_nguon WHERE product_id=?", (pid,)).fetchone()[0]
    print(f"[hub] seller_video_links={n_link}, search khớp={n_search}, tổng video trong kho cho SP={tong}")
    if a.chi_hub:
        return
    loc_ids = (" AND v.video_id IN (%s)" % ",".join("?" * len(ids_kd))) if ids_kd else ""
    cho = [dict(r) for r in con.execute(
        """SELECT v.* FROM video_nguon v LEFT JOIN phan_tich p ON p.video_id=v.video_id
           WHERE v.product_id=? AND p.video_id IS NULL AND COALESCE(v.trang_thai,'moi') NOT IN ('bo_qua')""" + loc_ids + """
           ORDER BY v.dang_luc_unix DESC LIMIT ?""", (pid, *ids_kd, a.so_video))]
    print(f"[chọn] {len(cho)} video mới nhất chưa phân tích")
    thu_muc = os.path.join(HERE, "sp", pid)
    khoa = khoa_gemini()

    def xu_ly(stt, v):
        """Tải + phân tích 1 video (chạy trong luồng riêng, KHÔNG ghi CSDL). Mỗi luồng bắt đầu bằng khoá Gemini khác nhau."""
        f, meta = tai_video(v, os.path.join(thu_muc, "video"))
        if not f:
            return {"v": v, "loi_tai": "chi tai duoc tieng, khong co hinh" if meta == "chi_co_tieng" else "khong tai duoc"}
        f_pt = f
        if a.cat_dau:
            f_pt = f[:-4] + f"_dau{int(a.cat_dau)}.mp4"
            if not os.path.exists(f_pt):
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f, "-t", str(a.cat_dau), "-c", "copy", f_pt], check=False)
        k = khoa[stt % len(khoa):] + khoa[:stt % len(khoa)] if khoa else khoa
        d = phan_tich(f_pt, os.path.join(thu_muc, "storyboard"), a.whisper, a.model, k)
        return {"v": v, "f": f, "f_pt": f_pt, "meta": meta, "d": d}

    from concurrent.futures import ThreadPoolExecutor, as_completed
    ok = loi = 0
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=max(1, a.song_song)) as ex:
        futs = [ex.submit(xu_ly, i, v) for i, v in enumerate(cho)]
        for n, fu in enumerate(as_completed(futs), 1):
            try:
                r = fu.result()
            except Exception as e:
                loi += 1; print(f"--- {n}/{len(cho)} LỖI LUỒNG: {e}", flush=True); continue
            v = r["v"]; vid = v["video_id"]
            print(f"--- {n}/{len(cho)} {vid} {v.get('dang_luc_vn')} @{v.get('creator')} ({time.time()-t0:.0f}s)", flush=True)
            if r.get("loi_tai"):
                kho.cap_nhat_video(con, vid, trang_thai="loi_tai", loi=r["loi_tai"]); con.commit(); loi += 1
                print("   tải lỗi"); continue
            sl = so_lieu_tu_meta(r["meta"])
            upd = {"file_video": r["f"], "trang_thai": "da_tai"}
            if sl.get("thoi_luong_s"):
                upd["thoi_luong_s"] = sl["thoi_luong_s"]
            if sl.get("views") is not None and not v.get("views"):
                upd.update({k: sl.get(k) for k in ("views", "likes", "comments", "shares") if sl.get(k) is not None})
                upd.update(nguon_so_lieu="tai_video", so_lieu_luc=kho.bay_gio())
            kho.cap_nhat_video(con, vid, **upd); con.commit()
            d = r["d"]
            if d.get("ok") is False:
                kho.cap_nhat_video(con, vid, trang_thai="loi_phan_tich", loi=str(d.get("loi"))[:500]); con.commit(); loi += 1
                print("   phân tích lỗi:", str(d.get("loi"))[:200]); continue
            tt = tom_tat(d)
            sb = glob.glob(os.path.join(thu_muc, "storyboard", "*" + os.path.splitext(os.path.basename(r["f_pt"]))[0][:40] + "*"))
            kho.ghi_phan_tich(con, vid, cong_cu=f"script-factory/vision_worker {a.model} whisper-{a.whisper}" + (f" cat_dau{a.cat_dau:g}s" if a.cat_dau else ""),
                              phien_ban_prompt="vision_worker@" + time.strftime("%Y-%m-%d"),
                              json_day_du=d, storyboard=sb[0] if sb else None, **tt)
            kho.cap_nhat_video(con, vid, trang_thai="da_phan_tich", loi=None); con.commit(); ok += 1
            print(f"   mở đầu: {tt['cau_mo_dau']!r} | hook: {tt['kieu_hook']}")
    print(f"[xong] phân tích được {ok}, lỗi {loi}. Thống kê kho:")
    print(json.dumps(kho.thong_ke(con)["theo_san_pham"], ensure_ascii=False))


if __name__ == "__main__":
    main()
