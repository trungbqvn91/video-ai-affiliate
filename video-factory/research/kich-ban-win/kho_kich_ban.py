r"""Kho nghiên cứu kịch bản win — CSDL dùng chung cho MỌI phiên video-factory (Điệu nhảy, Review mỹ phẩm, đồ ăn...).

File: D:\CLAUDE\video-factory\research\kich-ban-win\kho_kich_ban.db (SQLite, WAL: 2 phiên đọc/ghi cùng lúc được).
Khoá theo mã video TikTok: làm lại sản phẩm thì video đã phân tích được bỏ qua, dùng lại kết quả cũ.

Bảng:
  san_pham        — sản phẩm đã nghiên cứu (product_id, tên, ngành, lần quét cuối)
  video_nguon     — video của NGƯỜI KHÁC gắn sản phẩm (từ Hub), ngày đăng, số liệu nếu có
  phan_tich       — kết quả phân tích 1 video (lời có mốc giây, 3 giây đầu, hook, cảnh) — JSON đầy đủ + cột tóm tắt
  hook            — thư viện câu/cảnh mở đầu rút ra, có nhãn chuyển thể sang video AI
  kich_ban        — kịch bản CỦA MÌNH (dùng hook nào, lời đọc, giọng, cảnh)
  video_cua_minh  — video mình đã đăng từ kịch bản + view theo thời gian (khép vòng đo hiệu quả)

Dùng như thư viện: `import kho_kich_ban as kho; con = kho.mo()`.
Chạy trực tiếp: `python -X utf8 kho_kich_ban.py` in thống kê kho.
"""
import json
import os
import sqlite3
import sys
import time

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kho_kich_ban.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS san_pham (
  product_id TEXT PRIMARY KEY,
  ten TEXT, nganh TEXT, shop TEXT,
  ghi_chu TEXT,
  quet_luc TEXT
);
CREATE TABLE IF NOT EXISTS video_nguon (
  video_id TEXT PRIMARY KEY,
  product_id TEXT NOT NULL,
  url TEXT, creator TEXT, creator_id TEXT, tieu_de TEXT,
  dang_luc_unix INTEGER, dang_luc_vn TEXT,
  views INTEGER, likes INTEGER, comments INTEGER, shares INTEGER,
  gmv_low REAL, gmv_high REAL,
  nguon_so_lieu TEXT,          -- 'hub_top100' | 'tai_video' | NULL
  so_lieu_luc TEXT,
  thoi_luong_s REAL,
  file_video TEXT,             -- đường dẫn mp4 trên máy (có thể đã xoá)
  trang_thai TEXT DEFAULT 'moi', -- moi | da_tai | da_phan_tich | loi_tai | loi_phan_tich | bo_qua
  loi TEXT,
  them_luc TEXT
);
CREATE INDEX IF NOT EXISTS ix_vn_sp ON video_nguon(product_id, dang_luc_unix DESC);
CREATE TABLE IF NOT EXISTS phan_tich (
  video_id TEXT PRIMARY KEY,
  cong_cu TEXT,                -- vd 'script-factory/vision_worker' + model
  phien_ban_prompt TEXT,
  goc_quay TEXT,               -- POV tay | nguoi noi truoc camera | chi san pham | quay man hinh | tron
  co_mat_nguoi INTEGER,
  co_giong_noi INTEGER,
  giong_vao_tu_giay REAL,
  so_lan_cat_3s_dau INTEGER,
  cau_mo_dau TEXT,             -- nguyên văn câu nói đầu
  canh_mo_dau TEXT,            -- mô tả giây 0-3
  chu_mo_dau TEXT,             -- chữ overlay 3 giây đầu
  kieu_hook TEXT,
  loi_thoai TEXT,              -- toàn văn
  json_day_du TEXT,            -- toàn bộ kết quả công cụ
  storyboard TEXT,
  tao_luc TEXT
);
CREATE TABLE IF NOT EXISTS hook (
  hook_id INTEGER PRIMARY KEY AUTOINCREMENT,
  product_id TEXT, nganh TEXT,
  video_id TEXT,               -- video nguồn (NULL nếu tự viết)
  loai TEXT,                   -- 'loi' (câu nói) | 'hinh' (cảnh) | 'chu' (chữ overlay)
  noi_dung TEXT,
  kieu_hook TEXT,              -- chạm nỗi đau / tò mò / khoe giá / demo kết quả ...
  chuyen_the TEXT,             -- 'flow_duoc' | 'chi_loi' | 'khong'
  cach_chuyen_the TEXT,        -- gợi ý dựng lại bằng Flow + giọng Adam
  can_loc TEXT,                -- claim/giá theo thời điểm/thương hiệu khác... cần kiểm
  tao_luc TEXT,
  UNIQUE(video_id, loai, noi_dung)
);
CREATE TABLE IF NOT EXISTS kich_ban (
  kich_ban_id TEXT PRIMARY KEY, -- vd 'rocksweet-kb1'
  product_id TEXT,
  kenh TEXT,
  hook_ids TEXT,               -- JSON danh sách hook_id đã dùng
  loi_doc TEXT,
  giong TEXT,                  -- vd 'genmax/elevenlabs/Adam pNInz6obpgDQGcFmaJgB eleven_v3'
  canh_json TEXT,              -- danh sách cảnh: ảnh neo, lời lệnh, đoạn cắt
  ly_do TEXT,                  -- vì sao chọn hook/khung này (dẫn video nguồn)
  trang_thai TEXT,             -- nhap | da_lam_video | da_dang | bo
  tao_luc TEXT
);
CREATE TABLE IF NOT EXISTS video_cua_minh (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kich_ban_id TEXT,
  product_id TEXT,
  kenh TEXT,
  file_video TEXT,
  link TEXT, video_id TEXT,
  dang_luc TEXT,
  views_24h INTEGER, views_72h INTEGER, views_7d INTEGER,
  so_lieu_json TEXT,           -- các lần đo thêm: [{luc, views, likes...}]
  ghi_chu TEXT
);
"""


def mo(db=DB):
    con = sqlite3.connect(db, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=30000")
    con.executescript(SCHEMA)
    return con


def bay_gio():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def ghi_san_pham(con, product_id, ten=None, nganh=None, shop=None, ghi_chu=None):
    con.execute("""INSERT INTO san_pham(product_id,ten,nganh,shop,ghi_chu,quet_luc) VALUES(?,?,?,?,?,?)
      ON CONFLICT(product_id) DO UPDATE SET ten=COALESCE(excluded.ten,ten), nganh=COALESCE(excluded.nganh,nganh),
      shop=COALESCE(excluded.shop,shop), ghi_chu=COALESCE(excluded.ghi_chu,ghi_chu), quet_luc=excluded.quet_luc""",
                (product_id, ten, nganh, shop, ghi_chu, bay_gio()))


def ghi_video_nguon(con, v):
    """v: dict có video_id, product_id + các cột tuỳ có. Không ghi đè số liệu cũ bằng NULL."""
    cols = ["video_id", "product_id", "url", "creator", "creator_id", "tieu_de", "dang_luc_unix", "dang_luc_vn",
            "views", "likes", "comments", "shares", "gmv_low", "gmv_high", "nguon_so_lieu", "so_lieu_luc"]
    vals = [v.get(c) for c in cols]
    upd = ",".join(f"{c}=COALESCE(excluded.{c},{c})" for c in cols[2:])
    con.execute(f"INSERT INTO video_nguon({','.join(cols)},them_luc) VALUES({','.join('?'*len(cols))},?) "
                f"ON CONFLICT(video_id) DO UPDATE SET {upd}", vals + [bay_gio()])


def cap_nhat_video(con, video_id, **kv):
    if not kv:
        return
    con.execute(f"UPDATE video_nguon SET {','.join(k+'=?' for k in kv)} WHERE video_id=?", list(kv.values()) + [video_id])


def da_phan_tich(con, video_id):
    return con.execute("SELECT 1 FROM phan_tich WHERE video_id=?", (video_id,)).fetchone() is not None


def ghi_phan_tich(con, video_id, **kv):
    kv.setdefault("tao_luc", bay_gio())
    for k in ("json_day_du",):
        if k in kv and not isinstance(kv[k], str):
            kv[k] = json.dumps(kv[k], ensure_ascii=False)
    cols = list(kv)
    con.execute(f"INSERT OR REPLACE INTO phan_tich(video_id,{','.join(cols)}) VALUES(?,{','.join('?'*len(cols))})",
                [video_id] + [kv[c] for c in cols])


def ghi_hook(con, **kv):
    kv.setdefault("tao_luc", bay_gio())
    cols = list(kv)
    con.execute(f"INSERT OR IGNORE INTO hook({','.join(cols)}) VALUES({','.join('?'*len(cols))})", [kv[c] for c in cols])


def thong_ke(con):
    out = {}
    for t in ("san_pham", "video_nguon", "phan_tich", "hook", "kich_ban", "video_cua_minh"):
        out[t] = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    out["theo_san_pham"] = [dict(r) for r in con.execute(
        """SELECT s.product_id, s.ten, COUNT(v.video_id) so_video,
                  SUM(v.trang_thai='da_phan_tich') da_phan_tich, s.quet_luc
           FROM san_pham s LEFT JOIN video_nguon v ON v.product_id=s.product_id GROUP BY s.product_id""")]
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(thong_ke(mo()), ensure_ascii=False, indent=1))
