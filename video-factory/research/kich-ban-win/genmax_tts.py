r"""Tao giong doc qua Genmax (ElevenLabs/MiniMax/CapCut). Khoa doc tu D:\CLAUDE\_shared-keys.env, KHONG in khoa.
Dung: python -X utf8 genmax_tts.py <file_loi.txt> <ra.mp3> [--voice pNInz6obpgDQGcFmaJgB] [--model eleven_v3 (multilingual_v2 KHONG nhan tieng Viet)] [--provider elevenlabs] [--lang vi] [--speed 1.0] [--stability 0.5]
Mac dinh: giong Adam goc ElevenLabs, model eleven_v3 (multilingual_v2 KHONG nhan tieng Viet), tieng Viet.
API (docs genmax.io/docs): POST /v1/text-to-speech/{voice_id} -> 202 {id,status}; poll GET /v1/history/{id} -> audio url."""
import argparse, json, re, sys, time, urllib.request
sys.stdout.reconfigure(encoding="utf-8")
B = "https://api.genmax.io"
ADAM = "pNInz6obpgDQGcFmaJgB"

def khoa():
    env = open(r"D:\CLAUDE\_shared-keys.env", encoding="utf-8").read()
    return re.search(r"^GENMAX_API_KEY_?\w*=(.+)$", env, re.M).group(1).strip().strip('"')

def goi(method, path, body=None, key=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(B + path, data=data, method=method,
        headers={"xi-api-key": key, "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(r, timeout=120) as x:
        return json.loads(x.read())

def tao_giong(text, ra, voice=ADAM, model="eleven_v3", provider="elevenlabs", lang="vi", speed=1.0, stability=0.5, cho_toi_da=300):
    key = khoa()
    vs = {"speed": speed}
    if provider == "elevenlabs":
        vs["stability"] = stability
    body = {"text": text, "model_id": model, "provider": provider, "language_code": lang, "voice_settings": vs}
    t = goi("POST", f"/v1/text-to-speech/{voice}", body, key)
    tid = t["id"]
    t0 = time.time()
    while time.time() - t0 < cho_toi_da:
        time.sleep(3)
        d = goi("GET", f"/v1/history/{tid}", None, key)
        st = d.get("status")
        if st in ("completed", "done", "success", "succeeded"):
            url = d.get("audio_url") or (d.get("result") or {}).get("audio_url")
            if not url:
                raise RuntimeError("xong nhung khong thay audio_url: " + json.dumps(d, ensure_ascii=False)[:400])
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            open(ra, "wb").write(urllib.request.urlopen(req, timeout=120).read())
            return {"id": tid, "credit": d.get("credits_deducted"), "ra": ra}
        if st in ("failed", "error"):
            raise RuntimeError("Genmax bao loi: " + json.dumps(d, ensure_ascii=False)[:400])
    raise TimeoutError(f"qua {cho_toi_da}s chua xong, task {tid}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("loi"); ap.add_argument("ra")
    ap.add_argument("--voice", default=ADAM); ap.add_argument("--model", default="eleven_v3")
    ap.add_argument("--provider", default="elevenlabs"); ap.add_argument("--lang", default="vi")
    ap.add_argument("--speed", type=float, default=1.0); ap.add_argument("--stability", type=float, default=0.5)
    a = ap.parse_args()
    text = open(a.loi, encoding="utf-8-sig").read().strip()
    print(json.dumps(tao_giong(text, a.ra, a.voice, a.model, a.provider, a.lang, a.speed, a.stability), ensure_ascii=False))
