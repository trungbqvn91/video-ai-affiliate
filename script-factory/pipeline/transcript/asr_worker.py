#!/usr/bin/env python3
"""ASR worker cho bước 2 (Transcript) — chạy faster-whisper, in JSON ra stdout.

Cách dùng:  python asr_worker.py <duong-dan-audio.wav> [model-size]

In ra ĐÚNG 1 dòng JSON: {"ok": true, "language": ..., "language_probability": ...,
"segments": [{"start": .., "end": .., "text": .., "avg_logprob": ..}, ...]}
hoặc {"ok": false, "error": "..."} khi lỗi — Node phía trên chỉ cần parse JSON, không
cần biết gì về faster-whisper.
"""
import json
import sys


def main():
    if len(sys.argv) < 2:
        print(json.dumps({"ok": False, "error": "thiếu đường dẫn audio"}))
        return 1

    audio_path = sys.argv[1]
    model_size = sys.argv[2] if len(sys.argv) > 2 else "tiny"

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print(json.dumps({"ok": False, "error": "chưa cài faster-whisper (pip install faster-whisper)"}))
        return 1

    try:
        model = WhisperModel(model_size, device="cpu", compute_type="int8")
        segments, info = model.transcribe(audio_path, language=None)
        seg_list = [
            {
                "start": round(s.start, 3),
                "end": round(s.end, 3),
                "text": s.text.strip(),
                "avg_logprob": s.avg_logprob,
            }
            for s in segments
        ]
        print(json.dumps({
            "ok": True,
            "language": info.language,
            "language_probability": info.language_probability,
            "duration": info.duration,
            "segments": seg_list,
        }))
        return 0
    except Exception as e:  # noqa: BLE001 — worker biên giới tiến trình, phải bắt hết để trả JSON có cấu trúc
        print(json.dumps({"ok": False, "error": str(e)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
