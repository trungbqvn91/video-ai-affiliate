"""Ban sao ghep_food.py (phien Review my pham) cho dong video review theo kich ban win (phien Kich ban win, 26/11/2026).
Sua: anh chu chen dua vao bang -loop 1 + overlay shortest=1 (ban goc: chu chi hien o canh dau khi canh dau la clip Vids).
Dung y het ghep_food.py: python -X utf8 ghep_review.py <phien_ban> random <cfg.json>"""
"""GHEP VIDEO DO AN (giu am ASMR goc, ~15 s, chu dat thap y=250). Goi: ghep_food.py <ver> <icon|random> <cau-hinh.json>.
Ghep video Beskin v2 theo khuon 5 nhip cua doi thu: hook (cam chai) -> mo nap/quet -> loi ich -> CTA hop+chai.
Chu: Nunito ExtraBold nau tren thanh kem; NEW!: sao rang cua hong nghieng; sticker lap lanh. Tat ca ve bang Pillow."""
import subprocess, os, math, sys
from PIL import Image, ImageDraw, ImageFont
import json
CFG = json.load(open(sys.argv[3], encoding="utf-8"))
R = CFG["R"]; FD = r"D:\CLAUDE\video-factory\fonts"
VER = sys.argv[1] if len(sys.argv) > 1 else "v5"
import random
ICON = sys.argv[2] if len(sys.argv) > 2 else "random"
O = os.path.join(R, "ghep"); os.makedirs(O, exist_ok=True)
# 27/11 (Trung: "cung so tin dung phai ra chat luong tot nhat"): moi toa do trong file tinh theo khung GOC 720x1280 (W0,H0);
# khung XUAT = 1080x1920 neu co clip goc >= 1900 px chieu cao (Vids 1080p), con lai 720x1280. SC = he so phong toa do ve.
W0, H0 = 720, 1280
def _cao(f):
    try: return int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=height", "-of", "csv=p=0", f],
                                   capture_output=True, text=True).stdout.strip().splitlines()[0])
    except Exception: return 0
_HMAX = max([_cao(os.path.join(R, "clips", c[0])) for c in CFG["cuts"]] + [0])
W, H = (1080, 1920) if (_HMAX >= 1900 and CFG.get("xuat_1080", True) and CFG.get("cat_sao", True)) else (W0, H0)  # icon che (cat_sao=false) ve cho 720 -> giu 720
SC = W / W0
print("khung xuat:", f"{W}x{H}", "(clip goc cao nhat", _HMAX, "px)")
def font(name, size, wght):
    f = ImageFont.truetype(os.path.join(FD, name), size); f.set_variation_by_axes([wght]); return f
# (file, bat dau, do dai)
CUTS = [tuple(c) for c in CFG["cuts"]]
if False:
    CUTS = [("pov_mo_v3_4s.mp4", 0.0, 3.6), ("pov_quet_v4_4s.mp4", 0.9, 3.0), ("pov_hop_v3_4s.mp4", 0.8, 3.1)]
SEG = CFG["seg"]
V4 = False
if V4:  # v4: nhip CTA cuoi = anh san pham THAT (khong de AI ve chai o khung chot) + glow + lap lanh
    CUTS = [("pov_mo_v3_4s.mp4", 0.0, 3.6), ("pov_quet_v4_4s.mp4", 0.9, 3.0), ("pov_hop_v3_4s.mp4", 0.8, 1.8)]
    SEG = [3.6, 6.9, 8.7, 10.0]
TEXT = [tuple(t) for t in CFG["text"]]
if V4: TEXT.append(("Đúng mẫu trong giỏ hàng", "Chọn màu ở góc trái nhé!"))
def star(d, cx, cy, r, fill):
    pts = []
    for i in range(8):
        a = math.pi / 4 * i - math.pi / 2; rr = r if i % 2 == 0 else r * 0.28
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, fill=fill)
def text_png(i):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    f = font("Nunito.ttf", int(round(40 * SC)), 900); z = SC
    cy0 = CFG.get("chu_y", 250); y = (cy0[i] if isinstance(cy0, list) else cy0) * z  # 26/12: list = rieng tung doan  # 30/11: video co mat nguoi dat chu thap (vd 990) de khong che mat
    for k, t in enumerate(TEXT[i]):
        b = d.textbbox((0, 0), t, font=f, anchor="lt"); tw, th = b[2] - b[0], b[3] - b[1]
        cx, cy = W // 2, y + k * 62 * z
        d.rounded_rectangle((cx - tw / 2 - 18 * z, cy - 31 * z, cx + tw / 2 + 18 * z, cy + 31 * z), int(10 * z), fill=(255, 243, 210, 232))
        d.text((cx, cy + 1 * z), t, font=f, fill=(92, 38, 46), anchor="mm")
    star(d, 62 * z, 224 * z, 15 * z, (255, 255, 255, 235)); star(d, 90 * z, 260 * z, 8 * z, (255, 190, 215, 235)); star(d, 655 * z, 282 * z, 11 * z, (255, 255, 255, 220))
    im.save(os.path.join(O, f"text{i}.png"))
# ---- icon dong nho, chi du che dau sao ✦ cua Flow (tam ~ (599,1160), rong ~48px) ----
STAR = (599, 1160)
def _face(d, cx, cy, r, eye=(60, 40, 40)):
    for sx in (-1, 1):
        d.ellipse((cx + sx * r * 0.36 - r * 0.07, cy - r * 0.08 - r * 0.09, cx + sx * r * 0.36 + r * 0.07, cy - r * 0.08 + r * 0.09), fill=eye)
        d.ellipse((cx + sx * r * 0.62 - r * 0.15, cy + r * 0.12, cx + sx * r * 0.62 + r * 0.15, cy + r * 0.12 + r * 0.14), fill=(255, 150, 170, 200))
    d.arc((cx - r * 0.13, cy + r * 0.02, cx + r * 0.13, cy + r * 0.28), 20, 160, fill=eye, width=max(2, int(r * 0.05)))
def draw_icon(name, S):
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im); c = S / 2; r = S * 0.30; w = int(S * 0.045)
    W_ = (255, 255, 255, 255)
    def blob(box, fill):  # vien trang quanh hinh
        x0, y0, x1, y1 = box; d.ellipse((x0 - w, y0 - w, x1 + w, y1 + w), fill=W_); d.ellipse(box, fill=fill)
    if name in ("bear", "cat", "bunny"):
        col = {"bear": (176, 112, 78, 255), "cat": (255, 214, 150, 255), "bunny": (255, 236, 242, 255)}[name]
        inner = (255, 170, 190, 255)
        if name == "bear":
            for sx in (-1, 1): blob((c + sx * r * 0.78 - r * 0.32, c - r * 1.0 - r * 0.0, c + sx * r * 0.78 + r * 0.32, c - r * 0.36), col)
        if name == "cat":
            for sx in (-1, 1):
                p = [(c + sx * r * 0.95, c - r * 0.2), (c + sx * r * 0.85, c - r * 1.18), (c + sx * r * 0.25, c - r * 0.8)]
                d.polygon([(x + sx * w, y - w) for x, y in p], fill=W_); d.polygon(p, fill=col)
        if name == "bunny":
            for sx in (-1, 1):
                blob((c + sx * r * 0.45 - r * 0.22, c - r * 1.45, c + sx * r * 0.45 + r * 0.22, c - r * 0.45), col)
                d.ellipse((c + sx * r * 0.45 - r * 0.1, c - r * 1.25, c + sx * r * 0.45 + r * 0.1, c - r * 0.6), fill=inner)
        blob((c - r, c - r * 0.75, c + r, c + r * 1.0), col); _face(d, c, c + r * 0.12, r)
        d.ellipse((c - r * 0.1, c + r * 0.0, c + r * 0.1, c + r * 0.14), fill=(220, 90, 110, 255))
    elif name == "heart":
        pts = []
        for k in range(200):
            t = k / 200 * 2 * math.pi
            pts.append((c + r * 1.05 * 16 * math.sin(t) ** 3 / 16, c - r * 1.05 * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)) / 16 + r * 0.05))
        d.polygon(pts, fill=W_, outline=W_, width=w * 2); d.polygon([(c + (x - c) * 0.88, c + (y - c) * 0.88) for x, y in pts], fill=(255, 92, 140, 255)); _face(d, c, c - r * 0.05, r * 0.8, (255, 255, 255))
    elif name == "cherry":
        for sx in (-1, 1): blob((c + sx * r * 0.55 - r * 0.5, c + r * 0.1, c + sx * r * 0.55 + r * 0.5, c + r * 1.1), (235, 50, 85, 255))
        d.line((c - r * 0.55, c + r * 0.2, c, c - r * 0.9), fill=(70, 150, 80, 255), width=w); d.line((c + r * 0.55, c + r * 0.2, c, c - r * 0.9), fill=(70, 150, 80, 255), width=w)
        d.ellipse((c - r * 0.1, c - r * 1.15, c + r * 0.55, c - r * 0.75), fill=(90, 180, 100, 255))
    elif name == "star":
        pts = []
        for k in range(10):
            a = math.pi / 5 * k - math.pi / 2; rr = r * 1.25 if k % 2 == 0 else r * 0.58
            pts.append((c + rr * math.cos(a), c + rr * math.sin(a)))
        d.polygon(pts, fill=W_, outline=W_, width=w * 2); d.polygon(pts, fill=(255, 214, 90, 255)); _face(d, c, c + r * 0.05, r * 0.8)
    elif name == "new":
        sh = lambda r0, amp: [(c + (r0 + amp * math.sin(12 * a)) * math.cos(a), c + (r0 + amp * math.sin(12 * a)) * math.sin(a) * 0.66) for a in [k * 2 * math.pi / 240 for k in range(240)]]
        d.polygon(sh(S * 0.47, S * 0.035), fill=W_); d.polygon(sh(S * 0.42, S * 0.035), fill=(255, 84, 128, 255))
        f = font("Baloo2.ttf", int(S * 0.26), 800); d.text((c, c + S * 0.01), "NEW!", font=f, fill=W_, stroke_width=max(1, int(S * 0.012)), stroke_fill=(214, 40, 96), anchor="mm")
    return im
ICONS = ["bear", "cat", "bunny", "heart", "cherry", "star", "new"]
def badge_frame(i):
    S0 = 420; ic = draw_icon(ICON, S0)
    ang = [-9, 7, -5, 10][i]; sc = [1.0, 1.07, 0.97, 1.05][i]; dy = [0, -9, 0, -6][i]
    size = int(130 * sc)
    ic = ic.resize((size, size), Image.LANCZOS).rotate(ang, resample=Image.BICUBIC, expand=True)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); im.paste(ic, (STAR[0] - ic.width // 2, STAR[1] - ic.height // 2 + dy), ic)
    d2 = ImageDraw.Draw(im); star(d2, 650, 1110, 9 if i % 2 == 0 else 6, (255, 255, 255, 230)); star(d2, 548, 1196, 6 if i % 2 == 0 else 9, (255, 190, 215, 230))
    im.save(os.path.join(O, f"badge{i}.png"))
def badge_png():
    for i in range(4): badge_frame(i)
if ICON == 'random': ICON = random.choice(ICONS)
# CAT BO BIEU TUONG GEMINI (Trung 26/11/2026: "phong to khung hinh de mat bieu tuong, giu toi da khung hinh"):
# bieu tuong la 2 ngoi sao (to + nho) o goc phai duoi khung 720x1280, vung x 576-647, y 1135-1212 (do tren clip Omni that).
# Cat day khung xuong y<1126 (le 9 px) roi cat ngang cho dung ti le 9:16 (634x1126, can giua) va phong lai 720x1280:
# giu 88% chieu cao + 88% chieu rong, bieu tuong nam han ngoai khung. Khong con can icon che nua.
# Dat "cat_sao": false trong cau hinh de quay lai kieu cu (icon che).
CAT = bool(CFG.get("cat_sao", True)); CROP_H = 1126; CROP_W = 634; CROP_X = (W0 - CROP_W) // 2
print('icon:', 'khong dung (da cat bo bieu tuong)' if CAT else ICON)
NT = len(TEXT)
for i in range(NT): text_png(i)
def glint(i):  # lap lanh 4 khung, nhap nhay
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for k, (x, y, r) in enumerate([(585, 430, 20), (110, 360, 15), (640, 760, 13), (70, 900, 11)]):
        a = [255, 120, 0, 190][(i + k) % 4]; rr = r * [1.0, 0.7, 0.4, 0.85][(i + k) % 4]
        for ang in (0, 90):
            dx, dy = (rr, rr * 0.16) if ang == 0 else (rr * 0.16, rr)
            d.polygon([(x - dx * 2.2 if ang == 0 else x, y if ang == 0 else y - dy * 2.2), (x, y - dy), (x + dx * 2.2 if ang == 0 else x, y if ang == 0 else y + dy * 2.2), (x, y + dy)], fill=(255, 255, 255, a))
        d.ellipse((x - rr * .25, y - rr * .25, x + rr * .25, y + rr * .25), fill=(255, 235, 245, a))
    im.save(os.path.join(O, f"glint{i}.png"))
for i in range(4): glint(i)
badge_png()
parts = []
for k, (fn, a, b, *rieng) in enumerate(CUTS):
    # phan tu thu 4 (tuy chon) = muc cat day rieng cua canh khi logo dong to hon mac dinh (26/11: canh co nen toi, sao len toi y~1091)
    ch = int(rieng[0]) if rieng else CROP_H; cw = int(round(ch * W0 / H0 / 2)) * 2; cx = int(rieng[1]) if len(rieng) > 1 else (W0 - cw) // 2  # phan tu thu 5 = mep trai khung cat
    p = os.path.join(O, f"c{k}.mp4")
    # GIU AM THANH GOC (ASMR do an): fade am 40 ms dau/cuoi moi doan de khong bi 'bup' o cho noi
    fo = max(0.0, b - 0.04)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(a), "-t", str(b), "-i", os.path.join(R, "clips", fn),
                    # 27/11: cat THEO TI LE tren clip GOC (khong thu nho truoc -> giu nguyen do net 1080p cua Vids), roi phong ve khung xuat WxH.
                    # Toa do cat (cw,ch,cx) tinh trong khung 720x1280 -> doi sang phan so iw/ih. Ban truoc cat so px co dinh -> mat nua khung voi clip 1080p.
                    "-vf", (f"crop=trunc(iw*{cw}/{W0}/2)*2:trunc(ih*{ch}/{H0}/2)*2:trunc(iw*{cx}/{W0}):0,scale={W}:{H}:flags=lanczos,setsar=1,fps=24" if CAT else f"scale={W}:{H}:flags=lanczos,setsar=1,fps=24"), "-af", f"afade=t=in:st=0:d=0.04,afade=t=out:st={fo:.3f}:d=0.04,aresample=48000",
                    "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ac", "2", p], check=True)
    parts.append(p)
if V4:
    pp = os.path.join(O, "c_photo.mp4"); dur = SEG[3] - SEG[2]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", "24", "-i", os.path.join(R, "anh_bia.jpg"), "-t", str(dur),
                    "-vf", f"scale=1440:2560,zoompan=z='1.0+0.05*on/{int(dur*24)}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps=24",
                    "-an", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", pp], check=True)
    parts.append(pp)
lst = os.path.join(O, "list.txt")
open(lst, "w").write("".join(f"file '{p.replace(chr(92), '/')}'\n" for p in parts))
cat = os.path.join(O, "cat.mp4")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", cat], check=True)
t = [0] + SEG
inputs = ["-i", cat] + sum([["-loop", "1", "-framerate", "24", "-i", os.path.join(O, f"text{i}.png")] for i in range(NT)], []) + ([] if CAT else ["-stream_loop", "-1", "-framerate", "8", "-i", os.path.join(O, "badge%d.png")])
fc = ""; last = "0:v"
NB = NT + 1  # chi so input badge
if V4:
    inputs += ["-stream_loop", "-1", "-framerate", "8", "-i", os.path.join(O, "glint%d.png")]
    gate = f"lt(t,{SEG[2]})"  # glow/lap lanh chi tren clip AI; anh that giu nguyen
    fc += f"[0:v]split[ga][gb];[gb]gblur=sigma=12,eq=brightness=-0.12:contrast=1.5:saturation=1.0[gg];[ga][gg]blend=all_mode=screen:all_opacity=0.10:enable='{gate}'[gl];"
    fc += f"[gl][{NB+1}:v]overlay=enable='{gate}':shortest=1[gt];"; last = "gt"
for i in range(NT):
    fc += f"[{last}][{i+1}:v]overlay=shortest=1:enable='gte(t,{t[i]})*lt(t,{t[i+1]})'[v{i}];"; last = f"v{i}"
if CAT: fc += f"[{last}]null[vout]"
else: fc += f"[{last}][{NB}:v]overlay=shortest=1" + (f":enable='lt(t,{SEG[2]})'" if V4 else "") + "[vout]"
out = os.path.join(R, f"{CFG['ten']}-ghep-{VER}.mp4")
VO = CFG.get("vo")  # giong doc (tuy chon): ASMR tu ha nho khi co giong (sidechain), to lai khi giong nghi
# 26/11/2026: tach 2 luot. Anh chu dua vao bang -loop 1 (vo han) lam ffmpeg danh roi khung am thanh cua giong khi tron
# chung 1 lenh (mat ca cau giua bai, kiem bang Whisper). Luot 1: chi hinh + chu (-an). Luot 2: tron tieng tu cat.mp4 + giong.
vtmp = os.path.join(O, "hinh_chu.mp4")
subprocess.run(["ffmpeg", "-v", "error", "-y"] + inputs + ["-filter_complex", fc, "-map", "[vout]", "-an", "-c:v", "libx264", "-crf", "17",
                "-pix_fmt", "yuv420p", "-t", str(SEG[-1] + 1.0), vtmp], check=True)
ain = ["-i", vtmp, "-i", cat]
if VO:
    ain += ["-i", VO]
    st = int(float(CFG.get("vo_start", 0.3)) * 1000)
    tempo = float(CFG.get("vo_tempo", 1.0))
    afc = (f"[2:a]aresample=48000,atempo={tempo},adelay={st}|{st},apad,asplit=2[vo1][vo2]"
           f";[1:a]volume={CFG.get('asmr_vol', 0.9)}[asm];[asm][vo1]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=350:makeup=1[duck]"
           f";[duck][vo2]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,loudnorm=I=-15:TP=-1.5:LRA=11[aout]")
else:
    afc = "[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
subprocess.run(["ffmpeg", "-v", "error", "-y"] + ain + ["-filter_complex", afc, "-map", "0:v", "-map", "[aout]", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "192k", "-shortest", out], check=True)
print(out)
