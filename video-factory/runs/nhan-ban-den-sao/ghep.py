"""Ghep 15 video theo kich.V: cat canh theo moc loi (faster-whisper) -> spN/v<kieu>-ghep-a.mp4.
Dung: python -X utf8 ghep.py [sp1:A sp1:B ...]   (khong doi so = moi video du clip)"""
import json
import os
import re
import subprocess
import sys

from faster_whisper import WhisperModel

sys.stdout.reconfigure(encoding="utf-8")
R = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, R)
from kich import V  # noqa: E402

sys.path.insert(0, r"D:\CLAUDE\video-factory\research\kich-ban-win")
from xep_canh import xep  # noqa: E402

GHEP = r"D:\CLAUDE\video-factory\research\kich-ban-win\ghep_review.py"
DAU, DAI_MIN = 0.15, 15.2
LECH = {"A": 0.0, "B": 0.9, "C": 1.8, "D": 0.45, "E": 1.35, "F": 2.25}  # moi video lay doan khac cua cung mot clip
CAT_SAU = {}  # clip co sao Gemini nhap nhay cao hon muc cat thuong


def dai(f):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f],
                                capture_output=True, text=True).stdout)


def chu(s):
    return len(re.sub(r"\W", "", s))


_J = os.path.join(R, "sp.json")
NGUOI = set((json.load(open(_J, encoding="utf-8")).get("nguoi") or {}).get("canh", [])) if os.path.exists(_J) else set()
chon = [tuple(a.split(":")) for a in sys.argv[1:]] or list(V)
model = WhisperModel("small", compute_type="int8")
for sp, k in chon:
    goc = os.path.join(R, sp).replace("\\", "/")
    doan = V[(sp, k)][1]
    thieu = sorted({c for d in doan for c in d[2] if not os.path.exists(f"{goc}/clips/{c}.mp4")})
    if thieu:
        print(sp, k, "THIEU CLIP", "".join(thieu))
        continue
    wav = f"{goc}/giong/{k}.wav"
    words = [w for s in model.transcribe(wav, language="vi", word_timestamps=True)[0] for w in s.words]
    tong_w, tong = sum(chu(w.word) for w in words), sum(chu(b[0]) for b in doan)
    tempo = round(min(0.93, max(0.85, dai(wav) / 14.4)), 3)  # giong ngan thi doc cham lai cho do trong duoi
    moc, cong = [], 0
    for b in doan[:-1]:
        cong += chu(b[0])
        dich, c = cong / tong * tong_w, 0
        for i, w in enumerate(words):
            c += chu(w.word)
            if c >= dich:
                sau = words[i + 1].start if i + 1 < len(words) else w.end
                moc.append(DAU + (w.end + sau) / 2 / tempo)
                break
    moc = [0.0] + moc + [max(DAU + dai(wav) / tempo + 0.4, DAI_MIN)]
    cuts, seg, text, t = [], [], [], 0.0
    # 25/12: moi doan clip chi chieu 1 lan/video (TikTok phat "canh quay bi lap lai") -> xep_canh.py
    co = {c: min(4.0, dai(f"{goc}/clips/{c}.mp4") - 0.03) for c in "ABCDEF" if os.path.exists(f"{goc}/clips/{c}.mp4")}
    for (loi, ch, clips), manh in zip(doan, xep([(moc[i + 1] - moc[i], d[2]) for i, d in enumerate(doan)], co, LECH[k])):
        for c, st, dd in manh:
            cuts.append([c + ".mp4", st, dd, CAT_SAU.get((sp, c), 1126)])
            t += dd
            seg.append(round(t, 3))
            text.append(ch)
    cfg = {"R": goc, "ten": f"v{k}", "cuts": cuts, "seg": seg, "text": text, "vo": wav, "vo_start": DAU, "vo_tempo": tempo,
           "asmr_vol": 0.0, "chu_y": [560 if c[0][:-4] in NGUOI else 260 for c, _ in zip(cuts, seg)]}  # canh co nguoi: chu ngang nguc, khong de mat
    json.dump(cfg, open(f"{goc}/cfg{k}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    subprocess.run([sys.executable, "-X", "utf8", GHEP, "a", "random", f"{goc}/cfg{k}.json"], check=True)
    print(sp, k, "tong", round(t, 2), "tempo", tempo, [f"{c[0][0]}:{c[2]}" for c in cuts], flush=True)

