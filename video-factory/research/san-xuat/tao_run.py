"""DUNG THU MUC CHAY CHO 1 SP TU 1 TEP sp.json (23/12/2026).
Truoc day moi SP phai: chep 5 tep tu run cu, cat anh tham chieu tay, sua khoi D trong spec.py, viet kich.py, viet 3 caption
-> 3-4 lenh PowerShell/SP, de sot (NEN 'woman hands' cho SP nam, caption thieu #TTSEcampus, tu 'tri' bi kiem_loi bat sau khi da long giong).

Dung:  python -X utf8 research/san-xuat/tao_run.py <thu muc run> <sp.json>
Sau do: lam_ngay.py <run> anh -> chon -> clip -> (giong.py + ghep.py trong run) -> kiem_truoc_dang.py <run>

sp.json:
{
 "pid": "1739...",
 "ref": [{"anh": "runs/khao-sat-.../khao-sat/<pid>-mota.png", "khung": [l, t, r, b]}],   # ti le 0..1, CHI lam tham chieu
 "tay": "adult Vietnamese woman hands",            # hoac "adult Vietnamese hands" (SP nam/xe/dung cu)
 "mota": "The product is ... Setting: ...",
 "canh": {"A": ["<anh>", "<chuyen dong clip>"], "B": [...], ...},
 "ghi_chu": "SP, nguon, dieu duoc noi (dong dau kich.py)",
 "video": {"A": {"cam_xuc": "[excited]", "cau": [["loi", ["CHU MAN HINH"], "A"], ...], "caption": "#TTSEcampus ..."}, ...}
}
"""
import json
import os
import re
import shutil
import subprocess
import sys

from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
VF = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MAU = os.path.join(VF, "runs", "nhan-ban-den-sao")  # run mau: ghep.py/giong.py/to_anh.py dung chung, da chay that 23/12
CAM = [r"\bgiá\b.*\d", r"\d+\s*k\b", r"\d[\d.]*\s*(đ|đồng|vnd)", "số 1", "số một", "tốt nhất", "rẻ nhất", "shop ghi", "theo shop",
       r"\btrị\b", r"\bchữa\b", "khỏi bệnh", "100%", "cam kết"]

SPEC = '''"""Sinh tu sp.json boi research/san-xuat/tao_run.py - sua sp.json roi chay lai tao_run, dung sua tay tep nay."""
import json
import os
import sys
import time

from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
R = os.path.dirname(os.path.abspath(__file__))
S = json.load(open(os.path.join(R, "sp.json"), encoding="utf-8"))
NEN = ("First-person smartphone photo, vertical 9:16, realistic, no face, no added text, no captions, no watermark, "
       + S.get("tay", "adult Vietnamese woman hands") + " with exactly five fingers each. ")
DUOI = (" Keep the hands, the objects, the background exactly as in the starting image; nothing appears, disappears or changes shape. "
        "Adult hands only with five fingers, no face, no added text. Realistic smartphone footage, camera almost still. "
        "Silent video: no sound is needed, no speech, no music.")
# "nguoi": {"anh": <anh mat>, "khung": [l,t,r,b], "canh": ["A","D"]} = cac canh CO NGUOI MAU (Trung 24/12: dung LinhVP02, cam anh cut dau)
NG = S.get("nguoi") or {}
NEN_NG = ("Photo of one adult Vietnamese woman, vertical 9:16, realistic smartphone photo. She is the same person as in the LAST reference image: "
          "copy her face, bangs, dark hair tied back and natural makeup exactly, but NOT her clothes. Her ENTIRE head, hair and face are inside the frame "
          "with clear empty space above her head; never crop the head, never hide the face. Mouth closed with a soft smile, natural hands with exactly five "
          "fingers each, fully dressed, modest pose. No added text, no captions, no watermark. ")
DUOI_NG = (" Same woman, same face, same clothes and same background as in the starting image; her whole head stays inside the frame the whole time. "
           "Mouth stays closed, she does not talk. Nothing appears, disappears or changes shape. Camera almost still, realistic smartphone footage, no added text. "
           "Silent video: no sound is needed, no speech, no music.")
d = os.path.join(R, "sp1")
for x in ("ref", "exp", "prompts"):
    os.makedirs(os.path.join(d, x), exist_ok=True)
ten = []
for i, f in enumerate(sorted(os.listdir(os.path.join(R, S["pid"], "listing")))):
    shutil_src = os.path.join(R, S["pid"], "listing", f)
    Image.open(shutil_src).convert("RGB").save(os.path.join(d, "ref", f"r{i}.png"))
    ten.append(f"ref/r{i}.png")
CN = set(NG.get("canh", []))
if NG:  # canh con lai cua SP thoi trang: AI hay tu ve than nguoi cut dau
    NEN += "Only the two hands and forearms are visible; there is NO person, no torso, no shoulders and no legs anywhere in the image, and nobody is wearing the product. "
if NG:
    im = Image.open(NG["anh"]).convert("RGB")
    w, h = im.size
    l, t, r, b = NG.get("khung", [0, 0, 1, 1])
    im.crop((int(l * w), int(t * h), int(r * w), int(b * h))).save(os.path.join(d, "ref", "nguoi.png"))
SJ = os.path.join(d, "exp", "specs.json")
cu = {s["name"]: s for s in json.load(open(SJ, encoding="utf-8"))} if os.path.exists(SJ) else {}
moi = []
for k, v in S["canh"].items():
    s = {"name": k, "refs": ten + (["ref/nguoi.png"] if k in CN else []),
         "prompt": (NEN_NG if k in CN else NEN) + S["mota"].rstrip() + " " + v[0]}
    c = cu.get(k, {})  # canh khong doi loi lenh thi giu "luc" cu -> kiem_anh khong bao nham ANH CU (24/12)
    s["luc"] = c["luc"] if c.get("luc") and (c.get("prompt"), c.get("refs")) == (s["prompt"], s["refs"]) else time.time()
    moi.append(s)
json.dump(moi, open(SJ, "w", encoding="utf-8"), indent=1)
for k, v in S["canh"].items():
    open(os.path.join(d, "prompts", k + ".txt"), "w", encoding="utf-8").write(v[1] + (DUOI_NG if k in CN else DUOI))
print("sp1 ok", len(S["canh"]), "canh")
'''

KICH = '''"""Sinh tu sp.json boi research/san-xuat/tao_run.py."""
import json
import os

_S = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sp.json"), encoding="utf-8"))
V = {("sp1", k): (v["cam_xuc"], [(c[0], c[1], c[2]) for c in v["cau"]]) for k, v in _S["video"].items()}
'''


def kiem(s):
    loi = []
    canh = set(s["canh"])
    for k, v in s["canh"].items():  # Trung 24/12: anh nguoi mau bi cut dau -> cam
        if re.search(r"neck down|chin down|no head|headless", v[0], re.I):
            loi.append(f"canh {k}: khung hinh cat dau nguoi mau -> dung 'nguoi' (LinhVP02) thay tron dau, hoac chi quay ban tay")
    for k in (s.get("nguoi") or {}).get("canh", []):
        if k not in canh:
            loi.append(f"nguoi.canh co {k} nhung khong co canh do")
    for k, v in s["video"].items():
        cap = v["caption"].strip()
        tags = re.findall(r"#\w+", cap)
        if not tags or tags[0].lower() != "#ttsecampus":
            loi.append(f"video {k}: caption phai co #TTSEcampus la hashtag DAU TIEN")
        if len(tags) > 5:
            loi.append(f"video {k}: {len(tags)} hashtag (>5, TikTok cat cai thua)")
        for c in v["cau"]:
            for ch in c[2]:
                if ch not in canh:
                    loi.append(f"video {k}: cau '{c[0][:30]}...' dung canh {ch} khong co trong 'canh'")
        chu = " ".join([cap] + [c[0] for c in v["cau"]] + [" ".join(c[1]) for c in v["cau"]]).lower()
        for p in CAM:
            if re.search(p, chu):
                loi.append(f"video {k}: co cum bi cam/nhay cam '{p}' (gia chinh xac, so 1, tri/chua, shop ghi...)")
    if "woman" in s.get("tay", "woman") and re.search(r"\b(man's|men|male)\b", s["mota"] + json.dumps(s["canh"])):
        loi.append("tay = woman nhung mo ta co nguoi nam -> dat 'tay': 'adult Vietnamese hands'")
    return loi


def main():
    run, sj = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    s = json.load(open(sj, encoding="utf-8"))
    loi = kiem(s)
    if loi:
        print("\n".join("LOI: " + x for x in loi))
        sys.exit(4)
    os.makedirs(run, exist_ok=True)
    for f in ("ghep.py", "giong.py", "to_anh.py"):
        if not os.path.exists(os.path.join(run, f)):
            shutil.copy2(os.path.join(MAU, f), os.path.join(run, f))
    if os.path.abspath(sj) != os.path.join(run, "sp.json"):
        shutil.copy2(sj, os.path.join(run, "sp.json"))
    json.dump({"sp1": s["pid"]}, open(os.path.join(run, "ngay.json"), "w"))
    open(os.path.join(run, "spec.py"), "w", encoding="utf-8").write(SPEC)
    open(os.path.join(run, "kich.py"), "w", encoding="utf-8").write(KICH)
    lst = os.path.join(run, s["pid"], "listing")
    os.makedirs(lst, exist_ok=True)
    for i, r in enumerate(s["ref"], 1):
        im = Image.open(os.path.join(VF, r["anh"]) if not os.path.isabs(r["anh"]) else r["anh"]).convert("RGB")
        w, h = im.size
        l, t, rr, b = r.get("khung", [0, 0, 1, 1])
        im.crop((int(l * w), int(t * h), int(rr * w), int(b * h))).save(os.path.join(lst, f"anh{i:02d}.jpg"))
    dang = os.path.join(run, "sp1", "dang")
    os.makedirs(dang, exist_ok=True)
    for k, v in s["video"].items():
        open(os.path.join(dang, f"cap{k}.txt"), "w", encoding="utf-8").write(v["caption"].strip())
    subprocess.run([sys.executable, "-X", "utf8", os.path.join(run, "spec.py")], check=True)
    print(f"XONG {run}: {len(s['ref'])} anh tham chieu ({lst}) - XEM anh tham chieu truoc khi chay 'anh'")


if __name__ == "__main__":
    main()
