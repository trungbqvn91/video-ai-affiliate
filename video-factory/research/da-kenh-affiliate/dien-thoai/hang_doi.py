"""HANG DOI DANG (18/12/2026, Trung duyet: cam may la dang het, GIAI DOAN DAU van kiem o buoc cuoi).
  them     --nen tiktok|shopee --tk <tai khoan> --video X.mp4 --caption cap.txt [--pid ID --ten "..." --khop "a|b"]
  xem                        danh sach
  chuan-bi                   chuan bi viec dang cho tiep theo, DUNG truoc nut Dang, in anh can xem
  chuan-bi --nut-y 608       (tiktok, sau khi xem cho-chon-sp.png) gan SP + bat nhan AI
  duyet                      (sau khi XEM anh) bam Dang viec dang cho duyet
  bo                         bo viec dang cho duyet (ve 'loi', khong dang)
Chong dang trung: cung noi dung video (sha1) khong duoc dang lai tren cung nen (moi tai khoan) -> tu choi.
Trang thai: cho -> chon-sp -> cho-duyet -> da-dang (van phai doi chieu ho so) | loi. Du lieu: hang_doi.json."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")
H = os.path.dirname(os.path.abspath(__file__))
F = os.path.join(H, "hang_doi.json")
ANH = os.path.join(H, "hang-doi-anh")
TT = os.path.join(H, "tiktok", "dang_tiktok_dt.py")
BAT_AI = r"D:\CLAUDE\video-factory\runs\kenh1-0712\bat_ai.py"
SP = os.path.join(H, "dang_shopee.py")
TK_SHOPEE = {"shopee_tk1": "chinh", "shopee_tk2": "kep"}

ap = argparse.ArgumentParser()
ap.add_argument("lenh", choices=["them", "xem", "chuan-bi", "duyet", "bo"])
for k in ("nen", "tk", "video", "caption", "pid", "ten", "khop", "nut-y", "nhac"):
    ap.add_argument("--" + k)
a = ap.parse_args()
ds = json.load(open(F, encoding="utf-8")) if os.path.exists(F) else []


def luu():
    json.dump(ds, open(F + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(F + ".tmp", F)


def bam_sha(p):
    return hashlib.sha1(open(p, "rb").read()).hexdigest()


def chay(script, *args, so_dong=6):
    r = subprocess.run([sys.executable, "-X", "utf8", script, *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    print("\n".join(l for l in (r.stdout or "").splitlines()[-so_dong:]))
    return r.returncode


def dung(msg, ma=2):
    print(msg)
    sys.exit(ma)


def dang_do():
    v = [j for j in ds if j["tt"] in ("chon-sp", "cho-duyet", "dang-bam")]
    return v[0] if v else None


if a.lenh == "xem":
    for j in ds:
        print(f"#{j['id']:<3} {j['tt']:<9} {j['nen']:<6} {j['tk']:<12} {os.path.relpath(j['video'], 'D:/CLAUDE/video-factory')} {j.get('ghi', '')}")
    dung(f"{len(ds)} viec", 0)

if a.lenh == "them":
    if a.nen not in ("tiktok", "shopee") or not (a.tk and a.video and a.caption):
        dung("can --nen tiktok|shopee --tk --video --caption")
    if a.nen == "tiktok" and not (a.pid and a.ten and a.khop):
        dung("tiktok can --pid --ten --khop")
    # 23/12: TikTok chan ten hien thi SP co tu cam ('Khay gia may 28cm' -> "khong duoc chua cac tu bi cam"), mat 1 vong gan lai
    if a.ten and (len(a.ten) > 30 or any(t in a.ten.lower().split() for t in ("giả", "nhái", "fake", "replica", "rep", "auth", "copy"))):
        dung("TU CHOI --ten: >30 ky tu hoac co tu bi TikTok cam (gia/nhai/fake/rep...) -> doi ten khac")
    if a.nen == "shopee" and a.tk not in TK_SHOPEE:
        dung(f"tai khoan shopee phai la {list(TK_SHOPEE)}")
    video, cap = os.path.abspath(a.video), os.path.abspath(a.caption)
    for p in (video, cap):
        if not os.path.isfile(p):
            dung("khong co tep " + p)
    # 18/12 Trung: video khong bat buoc >= 15 s (cang dai cang tot) -> chi canh bao
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video], capture_output=True, text=True)
    dai = float(r.stdout.strip() or 0)
    if dai < 15:
        print(f"CANH BAO: video dai {dai:.1f} s (< 15 s)")
    # 18/12 Trung: moi video TikTok dang tu nay phai co #TTSEcampus (chien dich TikTok)
    if a.nen == "tiktok" and "#ttsecampus" not in open(cap, encoding="utf-8").read().lower():
        dung("TU CHOI: caption thieu #TTSEcampus")
    if a.nen == "tiktok" and open(cap, encoding="utf-8").read().count("#") > 5:
        dung("TU CHOI: qua 5 hashtag (TikTok cat cai thua, co the mat #TTSEcampus)")
    # 20/12: TikTok go hashtag #phongngu khoi video kenh_chinh1 ("lien quan noi dung vi pham, khong khoi phuc")
    if a.nen == "tiktok" and "#phongngu" in open(cap, encoding="utf-8").read().lower():
        dung("TU CHOI: #phongngu bi TikTok han che, doi hashtag khac")
    s = bam_sha(video)
    trung = [j for j in ds if j["sha"] == s and j["nen"] == a.nen and j["tt"] != "loi"]
    if trung:
        dung(f"TU CHOI: video nay da co trong hang doi {a.nen} (#{trung[0]['id']}, {trung[0]['tk']}, {trung[0]['tt']})")
    ds.append({"id": len(ds) + 1, "tt": "cho", "nen": a.nen, "tk": a.tk, "video": video, "caption": cap,
               "pid": a.pid, "ten": a.ten, "khop": a.khop, "sha": s, "them_luc": time.strftime("%d/%m %H:%M")})
    luu()
    dung(f"da them #{len(ds)}", 0)

j = dang_do()
if a.lenh == "bo":
    if not j:
        dung("khong co viec nao dang do")
    j["tt"], j["ghi"] = "loi", "bo tay"
    luu()
    dung(f"da bo #{j['id']} (neu app con man dang: thoat bang Back -> 'Huy bo', KHONG luu nhap)", 0)


def thu_muc(j):
    p = os.path.join(ANH, str(j["id"]))
    os.makedirs(p, exist_ok=True)
    return p


def loi(j, msg):
    j["tt"], j["ghi"] = "loi", msg
    luu()
    dung(f"#{j['id']} LOI: {msg}", 4)


def du_hom_nay(x):
    """23/12 Trung: SP lam lai dang 1 luot/ngay = toi da 3 video cung SP cung kenh moi ngay; du roi thi de mai."""
    if x["nen"] != "tiktok" or not x.get("pid"):
        return False
    nay = time.strftime("%Y-%m-%d")
    n = sum(1 for y in ds if y["tt"] == "da-dang" and y.get("pid") == x["pid"] and y["tk"] == x["tk"]
            and time.strftime("%Y-%m-%d", time.localtime(y.get("dang_luc", 0))) == nay)
    return n >= 3


if a.lenh == "chuan-bi":
    if j and j["tt"] == "cho" and du_hom_nay(j):
        dung(f"#{j['id']} SP {j['pid']} da dang du 3 video hom nay tren @{j['tk']} -> de ngay mai (Trung 23/12)")
    if j and j["tt"] == "dang-bam":
        dung(f"#{j['id']} bi ngat luc bam Dang -> KIEM HO SO tren app truoc, roi 'bo'")
    if j and j["tt"] == "cho-duyet":
        dung(f"#{j['id']} dang cho duyet (duyet | bo)")
    if j is None:
        cho = [x for x in ds if x["tt"] == "cho" and not du_hom_nay(x)]
        if not cho:
            dung("het viec", 0)
        # theo cum tai khoan: uu tien cung nen + tai khoan voi bai vua dang
        xong = [x for x in ds if x["tt"] == "da-dang"]
        cuoi = max(xong, key=lambda x: x.get("dang_luc", 0)) if xong else None
        cho.sort(key=lambda x: (not (cuoi and (x["nen"], x["tk"]) == (cuoi["nen"], cuoi["tk"])), x["nen"], x["tk"], x["id"]))
        j = cho[0]
    anh = thu_muc(j)
    if j["nen"] == "shopee":
        if chay(SP, "chuan-bi", "--tk", TK_SHOPEE[j["tk"]], "--video", j["video"], "--caption", j["caption"], "--anh", anh):
            loi(j, "shopee chuan-bi that bai")
        j["tt"] = "cho-duyet"
        luu()
        dung(f"#{j['id']} XEM {os.path.join(anh, 'man-dang.png')} roi: hang_doi.py duyet", 0)
    if j["tt"] == "cho":
        if chay(TT, "chuan-bi", "--video", j["video"], "--caption", j["caption"], "--san-pham", j["pid"], "--tai-khoan", j["tk"], "--anh", anh, *(["--nhac-nen", j["nhac"]] if j.get("nhac") else [])):
            loi(j, "tiktok chuan-bi that bai")
        j["tt"] = "chon-sp"
        luu()
    args = ["gan-sp", "--anh", anh, "--ten-hien-thi", j["ten"], "--link-pid", j["pid"], "--san-pham", j["khop"].split("|")[0], "--tu-dong-nut"]
    if a.nut_y:
        args += ["--nut-y", a.nut_y]
    if os.environ.get("THI_TRUONG") == "1":  # 23/12: SP o muc 'Thi truong san pham' (chua trung bay) -> hop thoai xac nhan thap hon
        args += ["--thi-truong"]
    ma = chay(TT, *args)
    if ma == 5:
        dung(f"#{j['id']} XEM {os.path.join(anh, 'cho-chon-sp.png')} (doi chieu ten + hinh: {j['khop']}) roi: hang_doi.py chuan-bi --nut-y <y>", 0)
    if ma:
        loi(j, f"gan-sp ma {ma}")
    if chay(BAT_AI, anh):
        loi(j, "khong bat duoc nhan AI")
    j["tt"] = "cho-duyet"
    luu()
    dung(f"#{j['id']} XEM {os.path.join(anh, 'man-dang.png')} roi: hang_doi.py duyet", 0)

if a.lenh == "duyet":
    if not j or j["tt"] != "cho-duyet":
        dung("khong co viec nao cho duyet")
    anh = thu_muc(j)
    j["tt"] = "dang-bam"  # ghi truoc khi bam: neu bi ngat thi khong bao gio tu dang lai
    luu()
    ma = chay(SP if j["nen"] == "shopee" else TT, "dang", "--anh", anh)
    if ma:
        j["tt"], j["ghi"] = "dang-bam", f"ma {ma}: CHUA xac nhan - kiem ho so/nhap truoc"
        luu()
        dung(f"#{j['id']} CHUA XAC NHAN (ma {ma}). Kiem ho so va ban nhap tren app, roi 'bo'.", 5)
    j["tt"], j["dang_luc"] = "da-dang", time.time()
    j["ghi"] = "can doi chieu ho so/MCP"
    luu()
    dung(f"#{j['id']} da bam Dang. Doi chieu ho so/MCP.", 0)
