#!/usr/bin/env python3
"""Vision worker cho bước V1 — xem 1 video bằng CẢ HÌNH LẪN TIẾNG, in JSON ra stdout.

Trả về 3 NGUỒN TÁCH BẠCH:
  - do_khach_quan   : ffmpeg đo bằng máy (nhịp cắt, giọng vào giây mấy, im lặng, độ to).
                      Chạy lại ra y hệt, KHÔNG qua AI nên không thể bịa.
  - transcript_that : faster-whisper (local, MIỄN PHÍ) bóc TOÀN VĂN lời nói, có mốc giây
                      CHÍNH XÁC. Đây là NGUỒN CHỮ CHÍNH — Gemini KHÔNG cần chép lại lời nói nữa.
  - quan_sat_ai     : Gemini xem video mô tả lại (3 giây đầu, chữ overlay, cách quay...).

Tách 3 nguồn để lớp Node kiểm chéo được: AI nói "quay liền mạch" mà ffmpeg đếm 38 lần
cắt cảnh thì biết AI sai (đã gặp thật khi chạy 127 video TikTok, 15/09/2026).

THÊM 21/09/2026 (rà lại khuôn thu thập, đối chiếu AIEV/video-platform — xem DELEGATION.md):
  1. Whisper local trích transcript THẬT trước, đưa vào prompt Gemini làm "giàn giáo" mốc
     giây/thứ tự (2 câu bắt buộc phải đủ CẢ HAI, video-platform đã đo: thiếu 1 câu tụt xuống
     8,7% phủ sóng, đủ cả hai lên 100% ổn định — xem `dung_prompt_co_cua_so()`).
  2. `dong_thoi_gian` KHÔNG còn để Gemini tự bịa `tu_giay`/`den_giay` nữa (video-platform đã đo:
     bắt AI tự báo mốc thất bại 7/7 lần qua 7 biến thể prompt) — code CHIA SẴN cửa sổ từ mốc
     Whisper (`xay_cua_so()`), Gemini chỉ chọn đúng số thứ tự cửa sổ (`stt`) rồi điền `tren_hinh`
     + `vai_tro_doan_nay`. Gate cứng kiểu `remapBatchSegmentsStrict()` của video-platform: AI trả
     thiếu/thừa/trùng `stt` thì coi cả kết quả là lỗi, không âm thầm chấp nhận thiếu.
  3. `review_flags` mới — cờ cảnh báo claim y tế/đối thủ/nội dung nhạy cảm của CHÍNH video nguồn,
     nhồi vào cùng 1 lượt gọi đang có (không tốn thêm phí).
  Không có Whisper (thiếu package/lỗi/video câm không có lời) -> lùi về hành vi CŨ (Gemini tự do
  báo `dong_thoi_gian` kèm `loi_noi` do chính nó nghe) — không chặn cả worker.

Cần: GEMINI_API_KEY + `pip install google-genai` + ffmpeg/ffprobe trên PATH.
Dùng package MỚI `google-genai`; package cũ `google-generativeai` KHÔNG nhận key dạng "AQ.*".
`faster-whisper` là TÙY CHỌN (thiếu thì vẫn chạy được, chỉ mất giàn giáo).

--storyboard-dir <thu-muc>: TÙY CHỌN — cắt 3 khung hình đầu (giây 0/1/2) ghép NGANG thành 1
ảnh lưu vào thư mục này (Trung 17/09/2026: "nhìn lướt là nắm được chứ không phải vào xem video
mới biết"). Không truyền thì không tạo storyboard (không lỗi, chỉ bỏ qua).

--xoa-video-sau-khi-xong: TÙY CHỌN, MẶC ĐỊNH TẮT — xoá file video gốc SAU KHI đã phân tích
thành công (đo khách quan + Gemini xem xong), để tiết kiệm dung lượng khi chạy quy mô lớn
(Trung 17/09/2026: máy sắp đầy dung lượng nếu giữ hết video gốc — video gốc ~8.6MB/video trong
khi JSON+storyboard chỉ ~106KB/video, nhẹ hơn ~80 lần). CHỈ xoá khi Gemini đã trả kết quả thành
công — Gemini lỗi thì video vẫn còn để CHẠY LẠI được. Mặc định TẮT vì đây là hành động khó đảo
ngược, phải chủ động bật.

--whisper-model <ten>: TÙY CHỌN, mặc định "tiny" — kích cỡ model faster-whisper dùng làm giàn
giáo (đổi được, không khóa cứng — SPEC mục 10).

Chạy: python vision_worker.py <duong-dan-video> [--model <ten-model>]
  [--storyboard-dir <thu-muc>] [--xoa-video-sau-khi-xong] [--whisper-model <ten>]
"""
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

# Windows mặc định cp1252 cho stdout -> in JSON tiếng Việt là vỡ
# ('charmap' codec can't encode character 'đ'). Lỗi này CHỈ lộ ra khi chạy đúng
# entrypoint thật (Node gọi worker rồi đọc stdout), không lộ khi tự ghi ra file UTF-8.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

SCENE_THRESHOLD = 0.30    # ngưỡng đổi cảnh của ffmpeg (0-1)
SILENCE_MIN_SEC = 0.25    # đoạn im ngắn hơn thì bỏ qua
SILENCE_DB_MAC_DINH = -32
KET_QUA_BAT_DAU = "===KET-QUA==="   # Node chi doc phan SAU dong nay
MIN_CUA_SO_SEC = 3.0      # gộp đoạn Whisper liên tiếp tới khi đủ ngần này mới thành 1 cửa sổ
MIN_KHOANG_TRONG_SEC = 1.5  # khoảng lặng >= ngần này thì tách thành cửa sổ riêng, nhỏ hơn thì nhập vào cửa sổ liền kề


def chay(cmd, timeout=600):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout)
    return (p.stdout or "") + (p.stderr or "")


# ---------------------------------------------------------------- ffmpeg đo

def do_thoi_luong(path):
    out = chay(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", path])
    try:
        return float(out.strip().split("\n")[0])
    except Exception:
        return None


def so_huu_han(x):
    """float() nhưng loại inf/-inf/nan — Python cho phép các giá trị này trong float, nhưng
    json.dumps() mặc định in chúng thành literal Infinity/-Infinity/NaN, KHÔNG hợp lệ với
    JSON.parse() của Node. ffmpeg loudnorm trả input_i="-inf" (chuỗi) khi đoạn audio quá
    ngắn/quá yên tĩnh để đo loudness (tái hiện thật 16/09/2026: video 0.3 giây gần như im lặng)
    — chuyện bình thường với clip TikTok ngắn/nhạc nền êm, KHÔNG phải file hỏng. Trả None thay
    vì bịa 0, giữ đúng tinh thần "không đo được thì bỏ trống, không đoán bừa" của module."""
    try:
        n = float(x)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None


def do_am_luong(path):
    out = chay(["ffmpeg", "-i", path, "-af", "loudnorm=print_format=json", "-f", "null", "-"])
    m = re.search(r"\{[^{}]*input_i[^{}]*\}", out, re.S)
    if not m:
        return {}
    try:
        d = json.loads(m.group(0))
        ra = {
            "do_to_lufs": so_huu_han(d.get("input_i")),
            "dai_dong_lu": so_huu_han(d.get("input_lra")),
            "dinh_dbtp": so_huu_han(d.get("input_tp")),
        }
        return {k: v for k, v in ra.items() if v is not None}
    except Exception:
        return {}


def do_khach_quan(path):
    dur = do_thoi_luong(path) or 0.0

    out = chay(["ffmpeg", "-i", path, "-filter:v",
                f"select='gt(scene,{SCENE_THRESHOLD})',showinfo", "-f", "null", "-"])
    cuts = [round(float(x), 3) for x in re.findall(r"pts_time:([0-9.]+)", out)]

    am = do_am_luong(path)
    # Ngưỡng im lặng THÍCH ỨNG theo độ to của chính video, kẹp trong [-55, -28].
    # Ngưỡng cố định -32dB chấm nhầm 48% thời lượng của 1 video thu nhỏ tiếng (-39 LUFS)
    # là "im lặng" trong khi AI nghe rõ lời suốt video (đã gặp thật 15/09/2026).
    lufs = am.get("do_to_lufs")
    nguong = SILENCE_DB_MAC_DINH
    if lufs is not None:
        nguong = max(-55.0, min(-28.0, round(lufs - 20.0, 1)))

    out = chay(["ffmpeg", "-i", path, "-af",
                f"silencedetect=noise={nguong}dB:d={SILENCE_MIN_SEC}", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"silence_start: (-?[0-9.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", out)]
    giong_vao = 0.0
    if starts and starts[0] <= 0.15 and ends:
        giong_vao = round(ends[0], 2)
    tong_im = 0.0
    for i, s in enumerate(starts):
        if i < len(ends):
            tong_im += max(0.0, ends[i] - s)

    return {
        "so_lan_cat_canh": len(cuts),
        "cat_canh_moi_phut": round(len(cuts) / dur * 60, 1) if dur else 0,
        "do_dai_canh_tb_sec": round(dur / (len(cuts) + 1), 2) if dur else 0,
        "so_lan_cat_trong_3s_dau": len([c for c in cuts if c <= 3.0]),
        "moc_cat_canh": cuts[:60],
        "giong_vao_tu_giay": giong_vao,
        "ti_le_im_lang": round(tong_im / dur, 3) if dur else 0,
        "tong_im_lang_sec": round(tong_im, 2),
        "so_doan_im_lang": len(starts),
        "nguong_im_lang_db": nguong,
        **am,
    }, dur


# ---------------------------------------------------------------- Whisper (giàn giáo + nguồn chữ chính)

def whisper_nhap_tho(video_path, model_size="tiny"):
    """Trích audio 16kHz mono + chạy faster-whisper LOCAL, MIỄN PHÍ — làm 2 việc:
      1. Nguồn chữ CHÍNH THỨC lưu vào artifact (`transcript_that`) — Gemini không cần chép lại.
      2. Giàn giáo mốc giây/thứ tự đưa vào prompt Gemini (`xay_cua_so()` + `dung_prompt_co_cua_so()`).

    Trả None nếu THIẾU package/lỗi bất kỳ — KHÔNG chặn cả worker, chỉ mất giàn giáo (lùi về
    SCHEMA_TU_DO, hành vi y hệt trước khi có Whisper). Cùng cách `pipeline/transcript/asr_worker.py`
    gọi faster-whisper (model mặc định "tiny", device cpu, compute_type int8) — không viết lại
    logic model khác đi, chỉ khác là chạy TRỰC TIẾP trong worker này (không spawn thêm 1 tiến
    trình Python nữa) vì worker vốn đã tự chạy ffmpeg riêng, độc lập với tầng Node.
    """
    try:
        from faster_whisper import WhisperModel
    except Exception as e:
        # Không chỉ ImportError — lỗi load thư viện native (vd ctranslate2 DLL trên Windows)
        # cũng phải rơi về SCHEMA_TU_DO thay vì crash cả worker (review đối kháng 21/09/2026 LOW).
        print("[whisper] bo qua: khong nap duoc faster_whisper: " + type(e).__name__ + ": " + str(e)[:200], file=sys.stderr)
        return None
    tmp_dir = tempfile.mkdtemp(prefix="sf-whisper-")
    try:
        tmp_wav = os.path.join(tmp_dir, "audio.wav")
        r = subprocess.run(
            ["ffmpeg", "-y", "-i", video_path, "-ar", "16000", "-ac", "1", "-vn", tmp_wav],
            capture_output=True, timeout=120,
        )
        if r.returncode != 0 or not os.path.exists(tmp_wav) or os.path.getsize(tmp_wav) == 0:
            print("[whisper] bo qua: ffmpeg tach audio loi (ma " + str(r.returncode) + ")", file=sys.stderr)
            return None
        model = WhisperModel(model_size, device="cpu", compute_type="int8")
        segments, _info = model.transcribe(tmp_wav, language=None)
        # do_tin (thêm 22/09/2026, gói B hợp nhất kho): CÙNG công thức exp(avg_logprob) clamp
        # [0,1] mà pipeline/transcript/src/index.js:logprobToConfidence() đã dùng — tái dùng công
        # thức có sẵn (không nghĩ ra cách mới), để nhánh CHỮ có thể tái dùng transcript này mà
        # KHÔNG phải nới ràng buộc "confidence bắt buộc khi status=ok" (ràng buộc khách quan cố ý,
        # không được nới). "Ước lượng THÔ, không phải xác suất đã hiệu chỉnh" — đúng nguyên văn
        # ghi chú gốc.
        return [
            {
                "start": round(s.start, 3), "end": round(s.end, 3), "text": s.text.strip(),
                "do_tin": max(0.0, min(1.0, math.exp(s.avg_logprob))),
            }
            for s in segments
        ]
    except Exception as e:
        # Ghi LÝ DO ra stderr (06/10/2026): trước đây nuốt im lặng -> không ai biết vì sao 1 số lần
        # quét rơi về chế độ Gemini tự chia đoạn (chế độ hay sinh đoạn chồng lấn bị loại).
        print("[whisper] bo qua: " + type(e).__name__ + ": " + str(e)[:300], file=sys.stderr)
        return None
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


DO_DAI_DOAN_TOI_THIEU_SEC = 0.05


def xay_cua_so(doan, dur):
    """Gộp đoạn Whisper liên tiếp thành cửa sổ đủ dài (>= MIN_CUA_SO_SEC), LẤP KÍN từ 0 đến dur
    (kể cả khoảng lặng không lời) — giữ đúng yêu cầu phủ sóng >=90% mà lớp kiểm ngữ nghĩa
    (`packages/contracts/src/index.js`) đang đòi, KHÔNG đổi lớp đó. Khoảng trống giữa 2 đoạn
    (hoặc đầu/cuối video) >= MIN_KHOANG_TRONG_SEC thành 1 cửa sổ riêng KHÔNG lời (có thể vẫn có
    hình đáng mô tả — vd cận cảnh sản phẩm không nói gì); nhỏ hơn thì nhập vào cửa sổ liền kề
    (dùng `vi_tri` — điểm đã phủ tới — làm mốc bắt đầu cửa sổ tiếp theo, không phải mốc bắt đầu
    của chính đoạn Whisper, nên khoảng hở nhỏ luôn được cửa sổ liền trước/sau "nuốt" gọn).

    Trả [] nếu không có đoạn nào (video câm, hoặc thiếu Whisper) — worker tự lùi về SCHEMA_TU_DO.
    """
    if not doan:
        return []
    # Review đối kháng 21/09/2026 finding MEDIUM (2 ca): faster-whisper có thể trả đoạn KHÔNG
    # đơn điệu tăng dần (hiện tượng "hallucination loop" lặp câu khi audio nhiễu/lặp), và mốc
    # `end` có thể VƯỢT `dur` thật (ffprobe đo trên container, Whisper đo trên audio track tách
    # riêng — 2 số có thể lệch nhẹ). Sắp lại theo `start` rồi CLAMP từng đoạn vào [vi_tri, dur] —
    # đảm bảo không bao giờ sinh cửa sổ tu_giay > den_giay hay vượt quá độ dài video thật.
    doan = sorted(doan, key=lambda d: d["start"])
    cua_so = []
    hien = None  # cửa sổ đang gộp dở: {tu_giay, den_giay, loi_noi}
    vi_tri = 0.0
    for d in doan:
        # Chặn cả mốc bắt đầu vào [vi_tri, dur] (review đối kháng 06/10/2026 LOW: đoạn Whisper bắt
        # đầu SAU dur từng tạo cửa sổ vượt quá độ dài video thật).
        d_start = min(max(d["start"], vi_tri), dur)
        d_end = max(d_start, min(d["end"], dur))
        if d_end <= vi_tri or d_end - d_start < DO_DAI_DOAN_TOI_THIEU_SEC:
            # Đoạn nằm hoàn toàn trong phần đã phủ (lùi thời gian/chồng lấn), hoặc dài ~0 giây
            # (review đối kháng 06/10/2026 MEDIUM: sau sửa `vi_tri = d_start` bên dưới, đoạn 0 giây
            # ngay sau khoảng lặng thành cửa sổ 0 giây bắt Gemini mô tả) -> bỏ qua.
            continue
        khoang_trong = d_start - vi_tri
        if khoang_trong >= MIN_KHOANG_TRONG_SEC:
            if hien is not None:
                cua_so.append(hien)
                hien = None
            cua_so.append({"tu_giay": vi_tri, "den_giay": d_start, "loi_noi": ""})
            # SỬA 06/10/2026: dời mốc sang cuối khoảng lặng vừa tạo cửa sổ. Trước đây quên dòng
            # này -> cửa sổ lời nói ngay sau bắt đầu từ ĐẦU khoảng lặng, chồng lên chính cửa sổ
            # lặng (vd 47.68-53.68 lặng + 47.68-54.68 lời) -> lớp kiểm loại cả video
            # (`semantic:vision_doan_chong_lan`). ~90 video bị loại mọi lượt quét vì lỗi này.
            vi_tri = d_start
        if hien is None:
            hien = {"tu_giay": vi_tri, "den_giay": d_end, "loi_noi": d["text"]}
        else:
            hien["den_giay"] = d_end
            hien["loi_noi"] = (hien["loi_noi"] + " " + d["text"]).strip()
        vi_tri = d_end
        if hien["den_giay"] - hien["tu_giay"] >= MIN_CUA_SO_SEC:
            cua_so.append(hien)
            hien = None
    if hien is not None:
        cua_so.append(hien)
    if dur - vi_tri >= MIN_KHOANG_TRONG_SEC:
        cua_so.append({"tu_giay": vi_tri, "den_giay": dur, "loi_noi": ""})
    elif cua_so:
        cua_so[-1]["den_giay"] = max(cua_so[-1]["den_giay"], dur)
    else:
        cua_so.append({"tu_giay": 0.0, "den_giay": dur, "loi_noi": ""})
    for i, c in enumerate(cua_so):
        c["stt"] = i
    return cua_so


# ---------------------------------------------------------------- storyboard 3 khung hình đầu

def cat_1_khung_hinh(path, giay, duong_dan_ra):
    """Cắt đúng 1 khung hình tại mốc `giay`. Trả True nếu ra file ảnh có thật (>0 byte) —
    ffmpeg có thể "thành công" (exit 0) mà không ghi được khung nào nếu mốc giây nằm ngoài
    phần có thể decode được (video hỏng/quá ngắn), nên phải tự kiểm file thay vì tin exit code."""
    chay(["ffmpeg", "-y", "-ss", str(giay), "-i", path, "-frames:v", "1", "-q:v", "2",
          duong_dan_ra], timeout=60)
    return os.path.exists(duong_dan_ra) and os.path.getsize(duong_dan_ra) > 0


def dung_storyboard(path, dur, thu_muc_ra, ten_file_goc):
    """Cắt 3 khung hình trong 3 GIÂY ĐẦU rồi ghép NGANG thành 1 ảnh — Trung 17/09/2026:
    "hình ảnh 3s đầu từ video mẫu cần làm thành 1 storyboard để người dùng nhìn lướt là nắm
    được chứ không phải vào xem video mới biết". 3 khung DỌC (đúng khung hình gốc TikTok)
    ghép cạnh nhau thành 1 ảnh NGANG (hstack) — không cần AI, không cần decode toàn bộ video,
    rẻ và nhanh (dưới 1 giây/video theo đo thật).

    Trả None khi không tạo được (không phải lỗi chặn cả kết quả — thiếu storyboard vẫn dùng
    được artifact chính, đúng nguyên tắc "không đo được thì bỏ trống, không đoán bừa").
    """
    if not thu_muc_ra:
        return None
    try:
        os.makedirs(thu_muc_ra, exist_ok=True)
    except Exception:
        return None
    # Video ngắn hơn 3 giây (hiếm nhưng có thật — clip cắt lỗi) thì rải đều 3 mốc trong
    # khoảng video THẬT SỰ có, không cố lấy giây 2 của 1 video dài 1.5 giây.
    if dur >= 3.0:
        moc = [0.0, 1.0, 2.0]
    else:
        moc = sorted(set(round(dur * f, 2) for f in (0.0, 0.4, 0.8)))
    tmp_dir = tempfile.mkdtemp(prefix="sf-storyboard-")
    try:
        khung_files = []
        for i, g in enumerate(moc):
            f = os.path.join(tmp_dir, f"khung{i}.jpg")
            if cat_1_khung_hinh(path, g, f):
                khung_files.append(f)
        if len(khung_files) < 2:
            return None
        ten_an_toan = re.sub(r"[^A-Za-z0-9._-]", "_", ten_file_goc)
        ten_anh = f"{ten_an_toan}.storyboard.jpg"
        duong_dan_ra = os.path.join(thu_muc_ra, ten_anh)
        if os.path.exists(duong_dan_ra):
            # 2 TÊN VIDEO GỐC KHÁC NHAU nhưng sanitize (bỏ ký tự đặc biệt) về CÙNG 1 chuỗi —
            # Agent review đối kháng 17/09/2026 finding MEDIUM: tự tái hiện "video a.mp4" và
            # "video_a.mp4" (2 nội dung khác nhau) cùng ra tên "video_a.mp4.storyboard.jpg",
            # ảnh sau ghi đè ẢNH TRƯỚC ÂM THẦM — không exception, không cảnh báo. Thêm hash
            # ngắn của tên gốc ĐẦY ĐỦ (không phải bản đã làm sạch) để tách biệt khi phát hiện
            # đụng, và LUÔN báo ra stderr để không ai không biết chuyện này đã xảy ra.
            h = hashlib.sha256(ten_file_goc.encode("utf-8")).hexdigest()[:8]
            ten_anh = f"{ten_an_toan}.{h}.storyboard.jpg"
            duong_dan_ra = os.path.join(thu_muc_ra, ten_anh)
            print(f"CANH BAO: ten storyboard dung nhau sau khi lam sach ky tu dac biet cho "
                  f"\"{ten_file_goc}\" - da doi thanh \"{ten_anh}\" de tranh ghi de", file=sys.stderr)
        inputs = []
        for f in khung_files:
            inputs += ["-i", f]
        chay(["ffmpeg", "-y"] + inputs + ["-filter_complex",
              f"hstack=inputs={len(khung_files)}", "-q:v", "3", duong_dan_ra], timeout=60)
        if os.path.exists(duong_dan_ra) and os.path.getsize(duong_dan_ra) > 0:
            return ten_anh
        return None
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ---------------------------------------------------------------- Gemini xem

_CAC_TRUONG_CHUNG = {
    "san_pham": {
        "type": "object",
        "properties": {
            "ten": {"type": "string"},
            "loai_hang": {"type": "string"},
            "nguoi_mua_dien_hinh": {"type": "string"},
            "gia_neu_co": {"type": "string"},
        },
        "required": ["ten", "loai_hang", "nguoi_mua_dien_hinh"],
    },
    "ba_giay_dau": {
        "type": "object",
        "properties": {
            "khung_hinh_giay_0": {"type": "string"},
            "khung_hinh_giay_1": {"type": "string"},
            "khung_hinh_giay_2": {"type": "string"},
            "khung_hinh_giay_3": {"type": "string"},
            "co_mat_nguoi_ngay_dau": {"type": "boolean"},
            "san_pham_co_trong_khung_giay_0": {"type": "boolean"},
            "cau_mo_dau_nguyen_van": {"type": "string"},
            "am_thanh_mo_dau": {"type": "string"},
            "chu_overlay_trong_3s_dau": {"type": "string"},
            "y_do_cua_hook": {"type": "string"},
        },
        "required": ["khung_hinh_giay_0", "co_mat_nguoi_ngay_dau",
                     "san_pham_co_trong_khung_giay_0", "cau_mo_dau_nguyen_van",
                     "am_thanh_mo_dau", "y_do_cua_hook"],
    },
    "san_pham_xuat_hien": {
        "type": "object",
        "properties": {
            "giay_xuat_hien_dau_tien": {"type": "number"},
            "co_can_canh": {"type": "boolean"},
            "co_dung_that_truoc_camera": {"type": "boolean"},
            "mo_ta_canh_dung_that": {"type": "string"},
            "tong_giay_san_pham_tren_hinh": {"type": "number"},
        },
        "required": ["giay_xuat_hien_dau_tien", "co_can_canh", "co_dung_that_truoc_camera"],
    },
    "quan_he_hinh_loi": {
        "type": "object",
        "properties": {
            "nguoi_noi_co_mat_tren_hinh": {"type": "boolean"},
            "kieu_dan_dat": {"type": "string"},
            "hinh_minh_hoa_hay_chi_la_nen": {"type": "string"},
            "overlay_trung_loi_hay_bo_sung": {"type": "string"},
        },
        "required": ["nguoi_noi_co_mat_tren_hinh", "kieu_dan_dat"],
    },
    "chu_tren_man_hinh": {
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                "giay": {"type": "number"},
                "noi_dung": {"type": "string"},
                "vi_tri": {"type": "string"},
            },
            "required": ["giay", "noi_dung"],
        },
    },
    "cach_quay": {
        "type": "object",
        "properties": {
            "boi_canh": {"type": "string"},
            "cam_may_the_nao": {"type": "string"},
            "khoang_cach_khung_hinh": {"type": "string"},
            "anh_sang": {"type": "string"},
            "nhac_nen": {"type": "string"},
            "giong_noi": {"type": "string"},
        },
        "required": ["boi_canh", "cam_may_the_nao", "nhac_nen"],
    },
    "keu_goi_mua": {
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                "giay": {"type": "number"},
                "nguyen_van": {"type": "string"},
                "cach_chot": {"type": "string"},
                "kem_hinh_gi": {"type": "string"},
            },
            "required": ["giay", "nguyen_van", "cach_chot"],
        },
    },
    "tu_danh_gia": {
        "type": "object",
        "properties": {
            "mo_ta_duoc_toi_giay": {"type": "number"},
            "cho_khong_nghe_ro": {"type": "string"},
            "cho_khong_nhin_ro": {"type": "string"},
        },
        "required": ["mo_ta_duoc_toi_giay"],
    },
    "review_flags": {
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                "loai": {"type": "string",
                         "enum": ["claim_y_te", "doi_thu_canh_tranh", "noi_dung_nhay_cam", "khac"]},
                "bang_chung": {"type": "string"},
            },
            "required": ["loai", "bang_chung"],
        },
    },
}

DONG_THOI_GIAN_TU_DO = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "tu_giay": {"type": "number"},
            "den_giay": {"type": "number"},
            "loi_noi": {"type": "string"},
            "tren_hinh": {"type": "string"},
            "vai_tro_doan_nay": {"type": "string"},
        },
        "required": ["tu_giay", "den_giay", "loi_noi", "tren_hinh", "vai_tro_doan_nay"],
    },
}

# KHÔNG có tu_giay/den_giay/loi_noi — code tự ghép lại từ cửa sổ đã tính sẵn (xem xay_cua_so()),
# Gemini chỉ chọn ĐÚNG số thứ tự cửa sổ (stt) rồi mô tả — không còn chỗ để tự bịa mốc giây.
DONG_THOI_GIAN_CO_CUA_SO = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "stt": {"type": "integer"},
            "tren_hinh": {"type": "string"},
            "vai_tro_doan_nay": {"type": "string"},
        },
        "required": ["stt", "tren_hinh", "vai_tro_doan_nay"],
    },
}


def _dung_schema(dong_thoi_gian_schema):
    return {
        "type": "object",
        "properties": {**_CAC_TRUONG_CHUNG, "dong_thoi_gian": dong_thoi_gian_schema},
        "required": ["san_pham", "ba_giay_dau", "dong_thoi_gian", "san_pham_xuat_hien",
                     "quan_he_hinh_loi", "chu_tren_man_hinh", "cach_quay", "keu_goi_mua",
                     "tu_danh_gia", "review_flags"],
    }


SCHEMA_TU_DO = _dung_schema(DONG_THOI_GIAN_TU_DO)       # fallback: không có Whisper/video câm
SCHEMA_CO_CUA_SO = _dung_schema(DONG_THOI_GIAN_CO_CUA_SO)  # có giàn giáo Whisper

PROMPT_CHUNG = """Bạn đang xem 1 video bán hàng affiliate trên TikTok Việt Nam.
Video dài THẬT {dur:.1f} giây. Bạn PHẢI quan sát trọn vẹn từ giây 0 đến hết {dur:.1f} giây,
KHÔNG được dừng giữa chừng.

QUAN TRỌNG NHẤT là 3 GIÂY ĐẦU — hãy soi thật kỹ từng mốc giây một (giây 0, 1, 2, 3):
tại mỗi mốc, trên màn hình ĐANG CHIẾU CHÍNH XÁC CÁI GÌ (ai/vật gì, ở đâu trong khung,
đang làm gì). Đây là phần quyết định người xem ở lại hay lướt qua.

`chu_tren_man_hinh`: liệt kê ĐẦY ĐỦ TOÀN BỘ chữ overlay xuất hiện trong suốt video,
KHÔNG rút gọn, KHÔNG bỏ bớt cho ngắn. Nếu video có 25 dòng chữ thì phải liệt kê đủ 25 dòng.
Nếu video không có chữ overlay nào thì để mảng rỗng.

Quy tắc trả lời:
- Mô tả ĐÚNG NHỮNG GÌ THẤY VÀ NGHE ĐƯỢC. Không suy diễn, không thêm thứ không có.
- Trích NGUYÊN VĂN lời nói khi được yêu cầu nguyên văn (kể cả khẩu ngữ, tiếng địa phương).
- Chỗ nào không nghe rõ / không nhìn rõ thì ghi thẳng vào `tu_danh_gia`, ĐỪNG đoán bừa.
- Dùng từ ngữ TỰ NHIÊN của bạn để mô tả, KHÔNG cần theo danh mục có sẵn nào.
- `loai_hang`: tự nói sản phẩm này thuộc loại hàng gì (vd "bánh kẹo ăn vặt",
  "kem dưỡng da mặt", "nồi chiên không dầu"...).
- `y_do_cua_hook`: theo bạn 3 giây đầu đang cố làm gì với người xem (vd "khiến tò mò
  không biết món gì", "chạm đúng nỗi khó chịu người xem đang gặp", "khoe giá rẻ bất ngờ").
- `cach_chot` (mỗi lời kêu gọi mua): cách chốt đơn đó thuộc kiểu gì theo cách bạn hiểu.
- `review_flags`: cờ CẢNH BÁO nếu video có claim y tế/tuyệt đối (vd "chữa khỏi", "an toàn 100%",
  "hiệu quả tức thì"), có nhắc tới thương hiệu/sản phẩm ĐỐI THỦ, hoặc nội dung nhạy cảm/có thể vi
  phạm chính sách nền tảng. Video sạch thì để mảng rỗng — ĐỪNG cố tìm cờ nếu không có gì đáng ngại.
"""


def dung_prompt_tu_do(dur):
    """KHÔNG có giàn giáo Whisper — Gemini tự do báo dong_thoi_gian như hành vi CŨ (kèm loi_noi
    do chính nó nghe). Chỉ dùng khi thiếu Whisper hoặc video câm (không có lời nói nào)."""
    return PROMPT_CHUNG.format(dur=dur) + f"""
MỌI MỐC THỜI GIAN phải là SỐ GIÂY tính từ đầu video (số thực), KHÔNG dùng định dạng
phút:giây. Ví dụ: 3 phút 37 giây phải ghi là 217, TUYỆT ĐỐI không ghi 337 hay "3:37".
Mọi mốc thời gian phải nằm trong khoảng 0 đến {dur:.1f} — không được vượt quá {dur:.1f}.
`dong_thoi_gian` phải phủ kín từ 0 tới {dur:.1f} giây.
Các đoạn trong `dong_thoi_gian` NỐI TIẾP NHAU theo thứ tự thời gian: `tu_giay` của đoạn sau PHẢI
BẰNG ĐÚNG `den_giay` của đoạn ngay trước — KHÔNG được chồng lên nhau, KHÔNG được kể lại cùng 1
quãng thời gian 2 lần, KHÔNG được bỏ trống quãng nào ở giữa.
- `vai_tro_doan_nay` (mỗi đoạn trong dòng thời gian): đoạn đó đang làm nhiệm vụ gì trong
  video (vd "khoét nỗi đau", "khoe uy tín bằng số liệu", "ăn thử tả vị", "chốt giá").
- `loi_noi` (mỗi đoạn trong dòng thời gian): lời nói trong đoạn đó, nguyên văn.
"""


def dung_prompt_co_cua_so(dur, cua_so):
    """CÓ giàn giáo Whisper — liệt kê rõ từng cửa sổ kèm mốc giây THẬT (đo bằng máy, không cần
    Gemini tự đo) + lời nói THẬT (bản nháp máy). 2 câu bắt buộc đi cùng nhau (video-platform đã
    đo: thiếu 1 trong 2 câu tụt phủ sóng xuống 8,7%, đủ cả hai lên 100% ổn định 3/3 lần):
    "bản nháp có thể thiếu, đừng dừng theo nó" + "video dài thật bao nhiêu giây"."""
    dong = "\n".join(
        "  Cửa sổ {stt} ({tu:.1f}s-{den:.1f}s)".format(stt=c["stt"], tu=c["tu_giay"], den=c["den_giay"])
        + (", lời nói THẬT (bản nháp máy, có thể sai chính tả): \"{}\"".format(c["loi_noi"])
           if c["loi_noi"] else ", KHÔNG có lời nói (đoạn im lặng hoặc chỉ có nhạc/tiếng động)")
        for c in cua_so
    )
    return PROMPT_CHUNG.format(dur=dur) + f"""
Video đã được CHIA SẴN thành {len(cua_so)} cửa sổ thời gian theo đúng lời nói THẬT (đo bằng máy,
mốc giây CHÍNH XÁC — bạn KHÔNG cần tự đo giây nữa, video dài thật {dur:.1f} giây):
{dong}

Bản nháp lời nói trên do máy nhận diện giọng nói tự động, CÓ THỂ SAI CHÍNH TẢ/THIẾU NẶNG — chỉ
dùng làm THAM KHẢO thứ tự/độ dài, KHÔNG PHẢI nguồn chính xác. Bạn vẫn phải TỰ NGHE LẠI âm thanh
thật của từng cửa sổ để mô tả đúng.

Với MỖI cửa sổ ở trên, trả về ĐÚNG 1 phần tử trong `dong_thoi_gian` gồm:
- `stt`: ĐÚNG số cửa sổ đã cho (0, 1, 2, ...) — PHẢI trả đủ TẤT CẢ {len(cua_so)} cửa sổ, KHÔNG
  được bỏ sót, KHÔNG được thêm cửa sổ mới, KHÔNG được đổi số thứ tự.
- `tren_hinh`: màn hình đang chiếu gì trong cửa sổ đó.
- `vai_tro_doan_nay`: đoạn đó đang làm nhiệm vụ gì trong video (vd "khoét nỗi đau", "khoe uy tín
  bằng số liệu", "ăn thử tả vị", "chốt giá").
"""


def doc_mmss(gt):
    """mm:ss viết liền -> giây. 210 -> 2:10 -> 130. None nếu không hợp lệ."""
    if not isinstance(gt, (int, float)) or gt < 100:
        return None
    mm, ss = int(gt) // 100, int(gt) % 100
    return float(mm * 60 + ss) if ss < 60 else None


def sua_moc_thoi_gian(data, dur, da_sua, bo_qua_dong_thoi_gian=False):
    """Sửa mốc AI ghi nhầm mm:ss thành số giây.

    Quyết định trên TOÀN DÃY chứ không trên từng giá trị rời rạc: các mốc như 102/201/210
    tuy KHÔNG vượt độ dài video (nhìn riêng lẻ có vẻ hợp lệ) nhưng vẫn là mm:ss — chỉ lộ ra
    khi xét cả dãy thấy nó phá thứ tự tăng dần. Dãy 1 phần tử thì không so được, nên xử lý
    riêng: chỉ sửa khi giá trị VƯỢT độ dài (chắc chắn sai) — đa số video chỉ có ĐÚNG 1 CTA.

    `bo_qua_dong_thoi_gian`: True khi mốc dong_thoi_gian do CODE sinh (chế độ cửa sổ, xem
    `xay_cua_so()`) — không có gì để "sửa" nữa, mốc luôn đúng tuyệt đối vì tới từ Whisper đo máy.
    """
    gioi_han = dur + 1.0

    def cham_diem(day):
        loi = sum(1 for i in range(1, len(day)) if day[i] < day[i - 1])
        loi += sum(1 for g in day if g > gioi_han)
        return loi

    def chon_phuong_an(goc):
        """Chọn cách hiểu dãy mốc, ƯU TIÊN SỬA ÍT NHẤT.

        Thử 2 phương án: (a) chỉ đổi những giá trị VƯỢT độ dài (chắc chắn sai),
        (b) đổi mọi giá trị đọc được thành mm:ss. Chấm điểm cả hai; điểm bằng nhau thì
        chọn cái đổi ÍT giá trị hơn.

        Bản đầu chỉ có phương án (b) nên 1 mốc hỏng kéo theo các mốc LÀNH bị đổi oan:
        video 200s, dãy [0,60,60,105,105,300] -> [0,60,60,65,65,180]; mốc 105 hoàn toàn
        hợp lệ bị biến thành 65, quãng 65-180 mô tả sai, mà lớp ngữ nghĩa không bắt được
        vì dãy vẫn tăng dần và vẫn phủ hết video (tái hiện thật 16/09/2026).
        """
        chi_vuot = [
            (doc_mmss(g) if (g > gioi_han and doc_mmss(g) is not None
                             and doc_mmss(g) <= gioi_han) else g)
            for g in goc
        ]
        toan_bo = [doc_mmss(g) if doc_mmss(g) is not None else g for g in goc]
        ung_vien = []
        for pa in (chi_vuot, toan_bo):
            if pa != goc:
                ung_vien.append((cham_diem(pa), sum(1 for a, b in zip(pa, goc) if a != b), pa))
        if not ung_vien:
            return None
        ung_vien.sort(key=lambda x: (x[0], x[1]))
        diem_moi, _, tot_nhat = ung_vien[0]
        return tot_nhat if diem_moi < cham_diem(goc) else None

    def sua_day(items, khoa, nhan):
        co = [x for x in items if isinstance(x.get(khoa), (int, float))]
        if not co:
            return
        if len(co) < 2:
            g = co[0][khoa]
            if g > gioi_han:
                m = doc_mmss(g)
                if m is not None and m <= gioi_han:
                    da_sua.append(f"{nhan}.{khoa}: {g} -> {m} (don le, vuot do dai)")
                    co[0][khoa] = m
            return
        goc = [x[khoa] for x in co]
        moi = chon_phuong_an(goc)
        if moi is None:
            return
        for x, g, m in zip(co, goc, moi):
            if g != m:
                da_sua.append(f"{nhan}.{khoa}: {g} -> {m}")
            x[khoa] = m

    def sua_dong_thoi_gian(items):
        """Quyết định mm:ss trên TOÀN BỘ mốc của dòng thời gian trong MỘT lần.

        KHÔNG được xử lý `tu_giay` và `den_giay` như 2 dãy độc lập: tái hiện thật
        (16/09/2026, video 200s) dãy tu=[0,150] không vượt độ dài nên giữ nguyên, còn
        dãy den=[150,320] có 320 vượt nên bị sửa cả dãy -> ra [(0,110),(150,200)]: mất
        hẳn khoảng 110-150; ca khác ra [(150,140)] tức den < tu, đoạn ngược, cả video bị
        lớp ngữ nghĩa loại. Ghép phẳng [tu0,den0,tu1,den1,...] rồi chấm điểm 1 lần thì
        hai trường luôn được sửa đồng bộ.
        """
        co = [x for x in items
              if isinstance(x.get("tu_giay"), (int, float))
              and isinstance(x.get("den_giay"), (int, float))]
        if not co:
            return
        goc = []
        for x in co:
            goc.extend([x["tu_giay"], x["den_giay"]])
        moi = chon_phuong_an(goc)
        if moi is None:
            return
        for i, x in enumerate(co):
            for j, khoa in enumerate(("tu_giay", "den_giay")):
                g, m = goc[i * 2 + j], moi[i * 2 + j]
                if g != m:
                    da_sua.append(f"dong_thoi_gian.{khoa}: {g} -> {m}")
                x[khoa] = m

    sua_day(data.get("chu_tren_man_hinh", []), "giay", "chu_tren_man_hinh")
    sua_day(data.get("keu_goi_mua", []), "giay", "keu_goi_mua")
    if not bo_qua_dong_thoi_gian:
        sua_dong_thoi_gian(data.get("dong_thoi_gian", []))
    sp = data.get("san_pham_xuat_hien", {})
    g = sp.get("giay_xuat_hien_dau_tien")
    if isinstance(g, (int, float)) and g > gioi_han:
        m = doc_mmss(g)
        if m is not None and m <= gioi_han:
            da_sua.append(f"san_pham_xuat_hien: {g} -> {m}")
            sp["giay_xuat_hien_dau_tien"] = m


def main():
    if len(sys.argv) < 2:
        print(KET_QUA_BAT_DAU)
        print(json.dumps({"ok": False, "loi": "thieu duong dan video"}, ensure_ascii=False))
        sys.exit(1)
    path = sys.argv[1]
    model = "gemini-3.5-flash-lite"
    if "--model" in sys.argv:
        model = sys.argv[sys.argv.index("--model") + 1]
    storyboard_dir = None
    if "--storyboard-dir" in sys.argv:
        storyboard_dir = sys.argv[sys.argv.index("--storyboard-dir") + 1]
    xoa_video = "--xoa-video-sau-khi-xong" in sys.argv
    whisper_model = "tiny"
    if "--whisper-model" in sys.argv:
        whisper_model = sys.argv[sys.argv.index("--whisper-model") + 1]
    transcript_co_san_path = None
    if "--transcript-co-san" in sys.argv:
        transcript_co_san_path = sys.argv[sys.argv.index("--transcript-co-san") + 1]

    if not os.path.exists(path):
        print(KET_QUA_BAT_DAU)
        print(json.dumps({"ok": False, "loi": f"khong thay file: {path}"}, ensure_ascii=False))
        sys.exit(1)
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print(KET_QUA_BAT_DAU)
        print(json.dumps({"ok": False, "loi": "thieu bien moi truong GEMINI_API_KEY"},
                         ensure_ascii=False))
        sys.exit(1)
    try:
        from google import genai
    except ImportError:
        print(KET_QUA_BAT_DAU)
        print(json.dumps({"ok": False,
                          "loi": "thieu package: pip install google-genai"},
                         ensure_ascii=False))
        sys.exit(1)

    try:
        dkq, dur = do_khach_quan(path)
    except Exception as e:
        print(KET_QUA_BAT_DAU)
        print(json.dumps({"ok": False, "loi": f"ffmpeg loi: {e}"}, ensure_ascii=False))
        sys.exit(1)
    if not dur:
        print(KET_QUA_BAT_DAU)
        print(json.dumps({"ok": False, "loi": "khong doc duoc do dai video"},
                         ensure_ascii=False))
        sys.exit(1)

    # Tái dùng transcript đã có trong kho (thêm 22/09/2026, gói B hợp nhất kho) — Node (cli.js)
    # tra kho TRƯỚC khi gọi worker, có rồi thì ghi ra file tạm CÙNG hình dạng
    # {"start","end","text","do_tin"?} mà whisper_nhap_tho() vốn trả về, truyền qua cờ này. Worker
    # dùng thẳng, KHÔNG chạy lại Whisper — tiết kiệm đúng thứ nhánh CHỮ đã bóc trước đó (hoặc
    # chính nhánh VIDEO đã bóc ở lần quét trước). `da_dung_transcript_co_san=True` báo cho Node
    # biết ĐỪNG lưu lại transcript vào kho (đã có sẵn, lưu lại là thừa dù luuTranscript() vốn đã
    # idempotent theo nội dung).
    if transcript_co_san_path:
        with open(transcript_co_san_path, "r", encoding="utf-8") as f_transcript:
            doan_whisper = json.load(f_transcript)
        da_dung_transcript_co_san = True
    else:
        doan_whisper = whisper_nhap_tho(path, whisper_model)
        da_dung_transcript_co_san = False
    cua_so = xay_cua_so(doan_whisper, dur) if doan_whisper is not None else []
    co_cua_so = len(cua_so) > 0
    if not co_cua_so:
        print("[whisper] khong co cua so -> Gemini tu chia doan (doan_whisper="
              + ("None" if doan_whisper is None else str(len(doan_whisper)) + " doan") + ")", file=sys.stderr)
    schema = SCHEMA_CO_CUA_SO if co_cua_so else SCHEMA_TU_DO
    prompt = dung_prompt_co_cua_so(dur, cua_so) if co_cua_so else dung_prompt_tu_do(dur)

    client = genai.Client(api_key=api_key)
    f = None
    try:
        f = client.files.upload(file=path)
        cho = 0
        while f.state.name == "PROCESSING" and cho < 300:
            time.sleep(3)
            cho += 3
            f = client.files.get(name=f.name)
        if f.state.name != "ACTIVE":
            print(KET_QUA_BAT_DAU)
            print(json.dumps({"ok": False, "loi": f"file state = {f.state.name}"},
                             ensure_ascii=False))
            sys.exit(1)

        resp = client.models.generate_content(
            model=model,
            contents=[f, prompt],
            config={"temperature": 0, "response_mime_type": "application/json",
                    "response_json_schema": schema},
        )
        try:
            ai = json.loads(resp.text)
        except Exception as e:
            print(KET_QUA_BAT_DAU)
            print(json.dumps({"ok": False, "loi": f"AI tra JSON hong: {e}",
                              "text_tho": (resp.text or "")[:1000]}, ensure_ascii=False))
            sys.exit(1)

        if co_cua_so:
            # Gate CỨNG kiểu remapBatchSegmentsStrict() (video-platform) — AI trả thiếu/thừa/
            # trùng stt thì coi CẢ kết quả là lỗi, KHÔNG âm thầm chấp nhận thiếu (đúng nguyên tắc
            # "ngưỡng bằng chứng tối thiểu, không đoán bừa" — SPEC mục 4).
            tra_ve = ai.get("dong_thoi_gian", [])
            stt_tra_ve = [x.get("stt") for x in tra_ve]
            stt_can_co = [c["stt"] for c in cua_so]
            if sorted(stt_tra_ve, key=lambda x: (x is None, x)) != sorted(stt_can_co) \
                    or len(stt_tra_ve) != len(set(stt_tra_ve)):
                print(KET_QUA_BAT_DAU)
                print(json.dumps({
                    "ok": False,
                    "loi": f"AI tra thieu/thua/trung stt cua so: can {stt_can_co}, nhan {stt_tra_ve}",
                }, ensure_ascii=False))
                sys.exit(1)
            theo_stt = {x["stt"]: x for x in tra_ve}
            ai["dong_thoi_gian"] = [
                {
                    "tu_giay": c["tu_giay"], "den_giay": c["den_giay"], "loi_noi": c["loi_noi"],
                    "tren_hinh": theo_stt[c["stt"]].get("tren_hinh", ""),
                    "vai_tro_doan_nay": theo_stt[c["stt"]].get("vai_tro_doan_nay", ""),
                }
                for c in cua_so
            ]

        da_sua = []
        sua_moc_thoi_gian(ai, dur, da_sua, bo_qua_dong_thoi_gian=co_cua_so)

        # Storyboard chạy SAU KHI đã có kết quả AI thành công — nếu Gemini lỗi (nhánh except
        # bên dưới) thì video vẫn còn nguyên để CHẠY LẠI được, không mất dữ liệu gốc chỉ vì 1
        # lần gọi AI trục trặc.
        ten_file = os.path.basename(path)
        storyboard_file = dung_storyboard(path, dur, storyboard_dir, ten_file)
        kich_thuoc_mb = round(os.path.getsize(path) / 1024 / 1024, 2)

        um = getattr(resp, "usage_metadata", None)
        transcript_that = [
            {"tu_giay": d["start"], "den_giay": d["end"], "chu": d["text"]}
            for d in (doan_whisper or [])
        ]
        # XÂY DỰNG + IN kết quả TRƯỚC, xoá video SAU CÙNG (khác bản đầu — Agent review đối
        # kháng 17/09/2026 finding HIGH: bản đầu xoá video RỒI MỚI in kết quả; nếu bất kỳ bước
        # nào giữa đó ném lỗi (json.dumps lỗi encode, broken pipe khi Node đóng sớm, OOM...) thì
        # code nhảy vào `except` in ra "ok:false" NHƯNG VIDEO ĐÃ BỊ XOÁ THẬT — bên gọi nhận thất
        # bại mà không hề biết đã mất video gốc. Tự tái hiện bằng cách ép json.dumps() ném lỗi
        # đúng lúc in kết quả cuối: xác nhận video mất dù caller nhận ok:false. Xoá phải là
        # HÀNH ĐỘNG CUỐI CÙNG không thể đảo ngược, không phải bước giữa chừng còn nhiều bước
        # có thể lỗi phía sau).
        ket_qua = {
            "ok": True,
            "ten_file": ten_file,
            "do_dai_sec": round(dur, 2),
            "kich_thuoc_mb": kich_thuoc_mb,
            "model": model,
            "token_vao": getattr(um, "prompt_token_count", None),
            "token_ra": getattr(um, "candidates_token_count", None),
            "do_khach_quan": dkq,
            "transcript_that": transcript_that,
            "quan_sat_ai": ai,
            "da_tu_sua": da_sua,
            "storyboard_file": storyboard_file,
            # 3 trường thêm 22/09/2026 (gói B hợp nhất kho) — KHÔNG thuộc VideoVisionObservation,
            # chỉ để Node (cli.js) quyết định có cần lưu transcript MỚI vào kho hay không.
            "whisper_model": whisper_model,
            "da_dung_transcript_co_san": da_dung_transcript_co_san,
            "transcript_do_tin_moi_doan": [d.get("do_tin") for d in (doan_whisper or [])],
        }
        van_ban_ket_qua = json.dumps(ket_qua, ensure_ascii=False)  # lỗi encode lộ ra Ở ĐÂY,
        # TRƯỚC khi in và TRƯỚC khi xoá — không để dở dang giữa lúc video đã mất.
        print(KET_QUA_BAT_DAU)
        print(van_ban_ket_qua)
        sys.stdout.flush()

        # HÀNH ĐỘNG CUỐI CÙNG của toàn hàm — kết quả đã in xong, không còn bước nào phía sau
        # có thể ném lỗi khiến caller nhận "ok:false" trong khi video đã mất thật.
        if xoa_video:
            try:
                os.remove(path)
            except Exception:
                # Dọn file thất bại (vd đang bị chương trình khác giữ) KHÔNG được làm hỏng kết
                # quả đã in thành công — quá muộn để đổi thành ok:false, và bản thân việc phân
                # tích đã xong đúng. Người vận hành tự xoá tay nếu cần, không có gì để báo thêm
                # vì stdout đã gửi xong, ghi log ra stderr để không nuốt lỗi hoàn toàn.
                print(f"CANH BAO: xoa video that bai sau khi da phan tich xong: {path}",
                      file=sys.stderr)
    except Exception as e:
        print(KET_QUA_BAT_DAU)
        print(json.dumps({"ok": False, "loi": f"goi Gemini loi: {e}"}, ensure_ascii=False))
        sys.exit(1)
    finally:
        if f is not None:
            try:
                client.files.delete(name=f.name)
            except Exception:
                pass


if __name__ == "__main__":
    main()
