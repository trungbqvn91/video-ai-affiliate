"""To anh: moi hang 1 canh (ref + 4 ung vien). Dung: python -X utf8 to_anh.py sp1
Chon:  python -X utf8 to_anh.py sp1 A2 B1 C4 ...  -> chep vao neo/A.png, B.png ..."""
import os
import shutil
import sys

from PIL import Image, ImageDraw

R = os.path.dirname(os.path.abspath(__file__))
sp = sys.argv[1]
E = os.path.join(R, sp, "exp")
if sys.argv[2:]:
    import hashlib
    import json
    import time
    os.makedirs(os.path.join(R, sp, "neo"), exist_ok=True)
    gp = os.path.join(E, "gate.json")
    if not os.path.exists(gp):
        sys.exit("CHUA CHAY chot kiem anh (research/kich-ban-win/kiem_anh.py ... --ai): khong cho chon anh neo")
    gate = json.load(open(gp, encoding="utf-8"))
    sp_nguon = os.path.join(R, sp, "neo", "_nguon.json")
    nguon = json.load(open(sp_nguon, encoding="utf-8")) if os.path.exists(sp_nguon) else {}
    specs = {s["name"]: s for s in json.load(open(os.path.join(E, "specs.json"), encoding="utf-8"))}
    for x in sys.argv[2:]:
        g = gate.get(x)
        if g is None or g["muc"] == "FAIL":
            sys.exit(f"{x}: " + ("khong co trong gate.json" if g is None else "FAIL - " + "; ".join(g["ly_do"])) + " -> khong duoc chon")
        dst = os.path.join(R, sp, "neo", x[:-1] + ".png")
        shutil.copyfile(os.path.join(E, x + ".png"), dst)
        nguon[x[:-1]] = {"tu": x, "muc": g["muc"], "ly_do": g["ly_do"], "sha256": hashlib.sha256(open(dst, "rb").read()).hexdigest(),
                         "lenh": specs.get(x[:-1], {}).get("prompt"), "tham_chieu": specs.get(x[:-1], {}).get("refs"),
                         "luc": time.strftime("%Y-%m-%dT%H:%M:%S")}
        print("chon", sp, x, g["muc"], "; ".join(g["ly_do"]))
    json.dump(nguon, open(sp_nguon, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    sys.exit()
canh = sorted({f[:-5] for f in os.listdir(E) if f.endswith(".png")})
W, H = 270, 480
to = Image.new("RGB", (W * 4, H * len(canh)), "white")
for r, c in enumerate(canh):
    for i in range(4):
        p = os.path.join(E, f"{c}{i + 1}.png")
        if os.path.exists(p):
            im = Image.open(p).convert("RGB")
            im.thumbnail((W, H))
            to.paste(im, (i * W, r * H))
            d = ImageDraw.Draw(to)
            d.rectangle((i * W, r * H, i * W + 34, r * H + 18), fill="black")
            d.text((i * W + 6, r * H + 4), f"{c}{i + 1}", fill="white")
to.save(os.path.join(R, sp, "to.jpg"), quality=88)
print(os.path.join(R, sp, "to.jpg"), canh)

