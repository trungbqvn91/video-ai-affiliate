"""Giong Adam cho 15 video -> spN/giong/<kieu>.wav (nen khoang lang). Gui mot luot, luu ma lenh, khong gui lai."""
import json
import os
import subprocess
import sys
import time
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
R = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, R)
sys.path.insert(0, r"D:\CLAUDE\video-factory\research\kich-ban-win")
import genmax_tts as g  # noqa: E402
from kich import V  # noqa: E402

NEN = ("silenceremove=start_periods=1:start_threshold=-40dB:stop_periods=-1:stop_duration=0.12:stop_threshold=-33dB:"
       "stop_silence=0.06,atempo=1.15,aresample=48000")
key = g.khoa()
TF = os.path.join(R, "giong-tasks.json")
ids = json.load(open(TF)) if os.path.exists(TF) else {}


def duong(sp, k, duoi):
    os.makedirs(os.path.join(R, sp, "giong"), exist_ok=True)
    return os.path.join(R, sp, "giong", k + duoi)


for (sp, k), (the, doan) in V.items():
    ma = f"{sp}-{k}"
    if ma in ids or os.path.exists(duong(sp, k, ".mp3")):
        continue
    cau = the + " " + " ".join(d[0] for d in doan)
    open(duong(sp, k, ".txt"), "w", encoding="utf-8").write(cau)
    body = {"text": cau, "model_id": "eleven_v3", "provider": "elevenlabs", "language_code": "vi",
            "voice_settings": {"speed": 1.15, "stability": 0}}
    ids[ma] = g.goi("POST", f"/v1/text-to-speech/{g.ADAM}", body, key)["id"]
    json.dump(ids, open(TF, "w"))
    time.sleep(2)
print("da gui", len(ids), flush=True)
t0 = time.time()
while time.time() - t0 < 1800:
    thieu = [(sp, k) for sp, k in V if not os.path.exists(duong(sp, k, ".mp3"))]
    if not thieu:
        break
    for sp, k in thieu:
        d = g.goi("GET", "/v1/history/" + ids[f"{sp}-{k}"], None, key)
        st = d.get("status")
        if st in ("completed", "done", "success", "succeeded"):
            url = d.get("audio_url") or (d.get("result") or {}).get("audio_url")
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            open(duong(sp, k, ".mp3"), "wb").write(urllib.request.urlopen(req, timeout=120).read())
            print("xong", sp, k, int(time.time() - t0), "s", flush=True)
        elif st in ("failed", "error"):
            sys.exit(f"Genmax loi {sp}-{k}: {json.dumps(d, ensure_ascii=False)[:300]}")
    time.sleep(15)
for sp, k in V:
    mp3, wav = duong(sp, k, ".mp3"), duong(sp, k, ".wav")
    if not os.path.exists(mp3):
        sys.exit(f"qua 30 phut chua co {sp}-{k}")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp3, "-af", NEN, wav], check=True)
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", wav],
                             capture_output=True, text=True).stdout)
    print(sp, k, f"{d:.2f}s")
