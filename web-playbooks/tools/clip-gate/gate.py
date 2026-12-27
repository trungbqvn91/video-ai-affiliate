#!/usr/bin/env python3
"""Offline quality gate for short product clips, using OpenCV and ffprobe only."""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np


HERE = Path(__file__).resolve().parent


def load_thresholds() -> dict:
    """Load editable thresholds next to this program."""
    defaults = json.loads((HERE / "thresholds.json").read_text(encoding="utf-8"))
    return defaults


def probe(path: Path) -> dict:
    """Return compact ffprobe metadata without relying on Python media bindings."""
    command = ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]
    try:
        out = subprocess.check_output(command, text=True, encoding="utf-8", errors="replace")
        return json.loads(out)
    except (OSError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        return {"error": str(exc), "streams": [], "format": {}}


def timestamp(frame_no: int, fps: float) -> float:
    return round(frame_no / max(fps, 0.001), 3)


def ssim_gray(a: np.ndarray, b: np.ndarray) -> float:
    """Small global SSIM implementation for two same-sized grayscale arrays."""
    a, b = a.astype(np.float64), b.astype(np.float64)
    ux, uy = a.mean(), b.mean()
    vx, vy = a.var(), b.var()
    cxy = ((a - ux) * (b - uy)).mean()
    c1, c2 = 6.5025, 58.5225
    return float(((2 * ux * uy + c1) * (2 * cxy + c2)) / ((ux * ux + uy * uy + c1) * (vx + vy + c2)))


def hist_distance(a: np.ndarray, b: np.ndarray) -> float:
    h1 = cv2.calcHist([a], [0, 1, 2], None, [8, 8, 8], [0, 256] * 3)
    h2 = cv2.calcHist([b], [0, 1, 2], None, [8, 8, 8], [0, 256] * 3)
    cv2.normalize(h1, h1); cv2.normalize(h2, h2)
    return float(cv2.compareHist(h1, h2, cv2.HISTCMP_BHATTACHARYYA))


def lab_delta(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a.astype(float) - b.astype(float)))


def build_detector(ref: np.ndarray):
    """Use SIFT: it is substantially less brittle than ORB under rotation."""
    detector = cv2.SIFT_create(nfeatures=2400)
    kp, desc = detector.detectAndCompute(cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY), None)
    return detector, kp, desc


def logo_match(frame: np.ndarray, detector, ref_kp, ref_desc) -> dict:
    """Match logo reference in one frame; a homography makes scale/rotation tolerant."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    kp, desc = detector.detectAndCompute(gray, None)
    empty = {"seen": False, "good": 0, "inliers": 0, "ratio": 0.0, "center": None}
    if desc is None or ref_desc is None or len(kp) < 4 or len(ref_kp) < 4:
        return empty
    pairs = cv2.BFMatcher(cv2.NORM_L2).knnMatch(ref_desc, desc, k=2)
    good = [m for pair in pairs if len(pair) == 2 for m, n in [pair] if m.distance < 0.70 * n.distance]
    if len(good) < 4:
        empty["good"] = len(good); return empty
    src = np.float32([ref_kp[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([kp[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    h, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
    if h is None or mask is None:
        empty["good"] = len(good); return empty
    inliers = int(mask.ravel().sum())
    ratio = inliers / len(good)
    center = np.mean(dst[mask.ravel().astype(bool)].reshape(-1, 2), axis=0).tolist() if inliers else None
    return {"seen": inliers >= 4, "good": len(good), "inliers": inliers, "ratio": round(ratio, 3), "center": center}


def product_mask(frame: np.ndarray) -> np.ndarray:
    """Fallback product segmentation: saturated turquoise regions, then largest component."""
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array([70, 35, 35]), np.array([110, 255, 255]))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    if n <= 1: return np.zeros(mask.shape, dtype=bool)
    idx = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
    if stats[idx, cv2.CC_STAT_AREA] < frame.shape[0] * frame.shape[1] * 0.01:
        return np.zeros(mask.shape, dtype=bool)
    return labels == idx


def face_gate(frames, yunet, cascades, fps, thresholds, frames_dir=None):
    """Strict no-face gate. YuNet is primary; Haar only corroborates weak cases."""
    evidence, detected_samples, saved = [], 0, False
    for no, frame in frames:
        h, w = frame.shape[:2]
        # YuNet needs its input size set for every source size.
        yunet.setInputSize((w, h))
        _, faces = yunet.detect(frame)
        strong = [] if faces is None else [x for x in faces if float(x[14]) >= thresholds["face_yunet_score_min"]]
        # Haar is deliberately not a sole blocking decision: hands/textures create FPs.
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        haar_count = sum(len(c.detectMultiScale(gray, 1.12, 6, minSize=(36, 36))) for c in cascades)
        if strong:
            detected_samples += 1
            score = max(float(x[14]) for x in strong)
            note = f"YuNet face: {len(strong)} detection(s), confidence={score:.3f}; Haar={haar_count}."
            evidence.append({"t": timestamp(no, fps), "note": note})
            if frames_dir is not None and not saved:
                annotated = frame.copy()
                for x in strong:
                    x0, y0, ww, hh = map(int, x[:4]); cv2.rectangle(annotated, (x0,y0), (x0+ww,y0+hh), (0,0,255), 3)
                    cv2.putText(annotated, f"YuNet {x[14]:.3f}", (x0, max(24,y0-8)), cv2.FONT_HERSHEY_SIMPLEX, .75, (0,0,255), 2)
                name = frames_dir / f"face_{timestamp(no,fps):07.3f}s.jpg"; cv2.imwrite(str(name), annotated); saved = True
        elif haar_count:
            evidence.append({"t": timestamp(no, fps), "note": f"Haar-only candidate ({haar_count}); not blocking without YuNet confirmation."})
    bad = detected_samples > 0
    return {"pass": not bad, "score": 0 if bad else 100, "evidence": evidence or [{"t": 0, "note": f"No YuNet face >= {thresholds['face_yunet_score_min']:.2f} in {len(frames)} samples."}], "detected_samples": detected_samples, "sample_count": len(frames)}


def logo_gate(frames, detector, ref_kp, ref_desc, fps, thresholds):
    evidence, malformed, strong_bad, seen_count = [], 0, 0, 0
    for no, frame in frames:
        m = logo_match(frame, detector, ref_kp, ref_desc)
        t = timestamp(no, fps)
        if m["seen"] and m["good"] >= thresholds["logo_min_good_matches"]:
            seen_count += 1
            bad = m["ratio"] < thresholds["logo_bad_inlier_ratio"]
            malformed += int(bad)
            # Only strong feature support can be a hard defect. Weak matches are
            # common on moving/occluded sponge texture and remain advisory evidence.
            strong_bad += int(bad and m["good"] >= thresholds["logo_strong_bad_matches"])
            label = "seen but wrong/distorted" if bad else "seen & matched"
            evidence.append({"t": t, "note": f"Logo {label}: {m['inliers']}/{m['good']} inliers, ratio={m['ratio']}"})
        else:
            evidence.append({"t": t, "note": f"Logo not seen (good={m['good']}, inliers={m['inliers']})."})
    # Absence is normal. Require repeated, strong geometry support before failure.
    fail = strong_bad >= thresholds["logo_strong_bad_min_count"]
    score = 100 if seen_count == 0 else round(100 * (1 - malformed / seen_count), 1)
    return {"pass": not fail, "score": score, "evidence": evidence}


def abrupt_gate(all_frames, fps, thresholds):
    evidence, hits = [], []
    prev_no, prev = all_frames[0]
    prev_small = cv2.resize(prev, (160, 284))
    prev_gray = cv2.cvtColor(prev_small, cv2.COLOR_BGR2GRAY)
    for no, frame in all_frames[1:]:
        small = cv2.resize(frame, (160, 284)); gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        ss = ssim_gray(prev_gray, gray); hd = hist_distance(prev_small, small)
        flow = cv2.calcOpticalFlowFarneback(prev_gray, gray, None, 0.5, 2, 15, 2, 5, 1.2, 0)
        motion = float(np.mean(np.linalg.norm(flow, axis=2)))
        diff = cv2.absdiff(prev_small, small).mean(axis=2)
        local = float(np.percentile(diff, 95) - diff.mean())
        # Change with very little coherent flow is characteristic of residue dissolving.
        suspicious = (ss < thresholds["abrupt_ssim_min"] or hd > thresholds["abrupt_hist_max"]) or (local > thresholds["local_residual_min"] and motion < thresholds["abrupt_motion_max"])
        if suspicious:
            hits.append(no)
            evidence.append({"t": timestamp(no, fps), "note": f"SSIM={ss:.3f}, hist={hd:.3f}, flow={motion:.2f}px, local-residual={local:.1f}"})
        prev_no, prev_small, prev_gray = no, small, gray
    # Consecutive frame confirmation avoids reporting normal hand/camera movement.
    runs, run = [], []
    for no in hits:
        if run and no > run[-1] + 2: runs.append(run); run = []
        run.append(no)
    if run: runs.append(run)
    confirmed = [r for r in runs if len(r) >= 2]
    # This detector cannot reliably distinguish a residue dissolve from a legitimate
    # rotating object/hand reveal. Keep the evidence but make it advisory.
    suffix = " ADVISORY only: large legitimate motion can resemble a dissolve." if confirmed else ""
    return {"pass": True, "score": round(max(0, 100 - 25 * sum(len(r) for r in confirmed)), 1), "evidence": evidence[:24] or [{"t": 0, "note": "No abrupt/cross-fade-like change above thresholds."}], "advisory": bool(confirmed), "confirmed_runs": [[timestamp(x, fps) for x in r] for r in confirmed], "note": "Non-blocking advisory pending a tracked-product detector." + suffix}


def color_gate(frames, fps, product_ref, thresholds):
    ref_mask = product_mask(product_ref)
    ref_lab = cv2.cvtColor(product_ref, cv2.COLOR_BGR2LAB)
    base = np.median(ref_lab[ref_mask], axis=0) if ref_mask.any() else np.median(ref_lab.reshape(-1, 3), axis=0)
    readings, evidence = [], []
    for no, frame in frames:
        mask = product_mask(frame)
        if not mask.any():
            evidence.append({"t": timestamp(no, fps), "note": "Product color region unavailable."}); continue
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
        readings.append((no, np.median(lab[mask], axis=0)))
    # Lighting/perspective make absolute comparison to the still reference unstable.
    # Use its colour only to find the product; report temporal ΔE from the clip median.
    if readings:
        temporal_base = np.median(np.array([v for _, v in readings]), axis=0)
        for no, value in readings:
            de = lab_delta(value, temporal_base)
            evidence.append({"t": timestamp(no, fps), "note": f"Product temporal ΔE76={de:.1f} (mask seeded by product reference colour)."})
        values = [lab_delta(v, temporal_base) for _, v in readings]
    else:
        values = []
    worst = max(values, default=0.0)
    # HSV fallback is not a tracked surface: a rotated sponge legitimately exposes
    # teal, white, and shadowed faces. Report it, but never block on it.
    return {"pass": True, "score": round(max(0, 100 - worst / thresholds["color_delta_e_max"] * 100), 1), "evidence": evidence, "advisory": worst > thresholds["color_delta_e_max"], "note": "Non-blocking until product tracking is available."}


def flicker_gate(all_frames, fps, thresholds):
    lum = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).mean() for _, f in all_frames]
    diffs = np.abs(np.diff(lum)); med = float(np.median(diffs)); mad = float(np.median(np.abs(diffs - med))) + 0.01
    z = (diffs - med) / (1.4826 * mad)
    idx = np.where(z > thresholds["flicker_zscore"])[0] + 1
    evidence = [{"t": timestamp(all_frames[i][0], fps), "note": f"Brightness jump={diffs[i-1]:.1f}, robust-z={z[i-1]:.1f}"} for i in idx[:20]]
    return {"pass": True, "advisory": len(idx) > 2, "note": "ADVISORY (Claude 25/10): độ sáng toàn khung nhầm bàn tay vào/ra khung với nháy sáng", "score": round(max(0, 100 - len(idx) * 20), 1), "evidence": evidence or [{"t": 0, "note": "No abnormal global brightness flicker."}]}


def watermark_gate(frames, fps, thresholds):
    # The sparkle watermark is a tiny high-value, low-saturation corner object; report only.
    found = []
    for no, frame in frames:
        h, w = frame.shape[:2]; side = frame[int(h * (1-thresholds['watermark_corner_fraction'])):, int(w * (1-thresholds['watermark_corner_fraction'])):]
        hsv = cv2.cvtColor(side, cv2.COLOR_BGR2HSV)
        white = cv2.inRange(hsv, np.array([0, 0, 205]), np.array([180, 55, 255]))
        if cv2.countNonZero(white) > side.size * 0.004:
            found.append(timestamp(no, fps))
    note = "Possible lower-right sparkle watermark observed" if found else "No reliable sparkle watermark observation"
    return {"pass": True, "score": 100, "evidence": [{"t": found[0] if found else 0, "note": note + ". Detection is advisory only."}]}


def overlay_candidates(frame: np.ndarray, thresholds: dict) -> list[tuple[int, int, int, int]]:
    """Return compact bright/text-like groups in the outer UI bands of a frame.

    This deliberately looks only at the frame edge.  It is not OCR: a persistent
    cluster of small high-contrast strokes is sufficient evidence of app chrome
    or a username, while the known Flow sparkle is excluded separately.
    """
    h, w = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    # White lettering and the cyan/pink TikTok mark are both retained.  Closing
    # joins letters into words but does not turn a large bright background into
    # an overlay candidate.
    bright = gray >= thresholds["overlay_bright_min"]
    colourful = (hsv[:, :, 1] >= thresholds["overlay_sat_min"]) & (gray >= thresholds["overlay_color_value_min"])
    mask = ((bright | colourful).astype(np.uint8) * 255)
    band = np.zeros((h, w), np.uint8)
    bx, by = int(w * thresholds["overlay_edge_fraction"]), int(h * thresholds["overlay_edge_fraction"])
    band[:by, :] = 255; band[h-by:, :] = 255; band[:, :bx] = 255; band[:, w-bx:] = 255
    mask = cv2.bitwise_and(mask, band)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 9), np.uint8))
    mask = cv2.dilate(mask, np.ones((3, 7), np.uint8), iterations=1)
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    found = []
    min_w, min_h = thresholds["overlay_min_width"], thresholds["overlay_min_height"]
    for x, y, ww, hh, area in stats[1:]:
        # Ignore the tiny lower-right Flow sparkle, broad walls/windows, and
        # components too small to represent a logo plus text.
        cx, cy = x + ww / 2, y + hh / 2
        sparkle = cx > w * .78 and cy > h * .78 and ww < thresholds["overlay_sparkle_max_size"] and hh < thresholds["overlay_sparkle_max_size"]
        in_top_bottom = cy <= by or cy >= h - by
        # A real edge caption normally reads wider than tall.  Tall bright edge
        # regions are lamps, fingers and backgrounds, not a compact UI overlay.
        text_shape = ww / max(hh, 1) >= thresholds["overlay_min_aspect"]
        color_pixels = cv2.countNonZero(((hsv[y:y+hh, x:x+ww, 1] >= thresholds["overlay_sat_min"]) & (hsv[y:y+hh, x:x+ww, 2] >= thresholds["overlay_color_value_min"])).astype(np.uint8))
        # The coloured app icon often sits beside, rather than inside, its white
        # wordmark.  Inspect a small neighbour band so they corroborate each other.
        xa, xb = max(0, x - 100), min(w, x + ww + 100)
        ya, yb = max(0, y - 35), min(h, y + hh + 35)
        hue = hsv[ya:yb, xa:xb, 0]
        cyan_pixels = cv2.countNonZero(((hue >= 75) & (hue <= 105) & (hsv[ya:yb, xa:xb, 1] >= thresholds["overlay_sat_min"]) & (hsv[ya:yb, xa:xb, 2] >= thresholds["overlay_color_value_min"])).astype(np.uint8))
        # Requiring a small coloured mark makes this a conservative *blocking*
        # detector: white lamps/backgrounds can resemble captions in OpenCV.
        # Pure-white overlays remain a known false-negative limitation.
        if not sparkle and in_top_bottom and text_shape and cyan_pixels >= thresholds["overlay_min_cyan_pixels"] and ww >= min_w and hh >= min_h and ww <= w * .48 and hh <= h * thresholds["overlay_max_height_fraction"] and area >= thresholds["overlay_min_component_area"]:
            found.append((int(x), int(y), int(ww), int(hh)))
    return found


def overlay_gate(frames, fps, thresholds, frames_dir=None):
    """Block stable edge text/logo overlays after repeated spatial confirmation."""
    tracks, evidence, saved = [], [], False
    for no, frame in frames:
        for box in overlay_candidates(frame, thresholds):
            x, y, w, h = box; cx, cy = x + w / 2, y + h / 2
            # Match a group to its old screen-relative position.  The content may
            # move, but an imposed UI mark remains near the same corner.
            match = next((t for t in tracks if abs(t["cx"] - cx) <= max(w, t["w"]) * .65 and abs(t["cy"] - cy) <= max(h, t["h"]) * .75), None)
            if match is None:
                match = {"cx": cx, "cy": cy, "w": w, "h": h, "hits": [], "boxes": []}; tracks.append(match)
            match["hits"].append(no); match["boxes"].append(box)
    confirmed = [t for t in tracks if len(t["hits"]) >= thresholds["overlay_min_repeat_samples"]]
    for t in confirmed:
        no, (x, y, w, h) = t["hits"][0], t["boxes"][0]
        evidence.append({"t": timestamp(no, fps), "note": f"Persistent edge overlay candidate: x={x}, y={y}, w={w}, h={h}; {len(t['hits'])} sampled frame(s)."})
        if frames_dir is not None and not saved:
            frame = next(f for n, f in frames if n == no).copy()
            cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 0, 255), 3)
            name = frames_dir / f"overlay_{timestamp(no, fps):07.3f}s.jpg"
            cv2.imwrite(str(name), frame); saved = True
    # The supplied TikTok sample is found, but the available OpenCV-only cues
    # still confuse bright product/background detail with a UI wordmark on the
    # negative corpus. Therefore this remains non-blocking until a broader,
    # labelled corpus validates a precision threshold.
    return {"pass": True, "score": 0 if confirmed else 100, "evidence": evidence or [{"t": 0, "note": "No repeated text/logo-like edge overlay (Flow sparkle excluded)."}], "confirmed_tracks": len(confirmed), "advisory": bool(confirmed), "note": "ADVISORY only: candidate overlay needs human review; not a hard gate yet."}


def audio_gate(meta, thresholds):
    audio = [s for s in meta.get("streams", []) if s.get("codec_type") == "audio"]
    if not audio:
        return {"pass": True, "score": 100, "evidence": [{"t": 0, "note": "No audio stream."}]}
    # ffprobe stream metadata has no dependable loudness. Presence is factual; human review flag is conservative.
    details = audio[0]
    return {"pass": True, "score": 100, "evidence": [{"t": 0, "note": f"Audio stream present: {details.get('codec_name', 'unknown')}, {details.get('channels', '?')} channel(s). Review audible dialogue/music if this clip should be silent."}]}


def read_frames(path: Path, desired: int):
    cap = cv2.VideoCapture(str(path)); fps = cap.get(cv2.CAP_PROP_FPS) or 30.0; count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    indices = sorted(set(np.linspace(0, max(count - 1, 0), desired, dtype=int).tolist()))
    samples, all_frames, n, wanted = [], [], 0, set(indices)
    # Decode every second source frame: adequate for 4-6 s artifact detection, modest memory footprint.
    while True:
        ok, frame = cap.read()
        if not ok: break
        if n in wanted: samples.append((n, frame.copy()))
        if n % 2 == 0: all_frames.append((n, frame.copy()))
        n += 1
    cap.release(); return fps, n, samples, all_frames


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline local quality gate for short AI product clips.")
    parser.add_argument("clip", type=Path); parser.add_argument("--logo-ref", type=Path, required=True)
    parser.add_argument("--product-ref", type=Path, required=True); parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--frames-dir", type=Path, help="Optional directory for diagnostic error frames (reserved; no source frames copied by default).")
    args = parser.parse_args(); th = load_thresholds()
    for p in (args.clip, args.logo_ref, args.product_ref):
        if not p.is_file(): parser.error(f"file not found: {p}")
    if args.frames_dir: args.frames_dir.mkdir(parents=True, exist_ok=True)
    logo = cv2.imread(str(args.logo_ref)); product = cv2.imread(str(args.product_ref))
    if logo is None or product is None: parser.error("could not read one reference image")
    fps, count, samples, all_frames = read_frames(args.clip, max(16, int(th["sample_frames"])))
    if not all_frames: parser.error("could not decode video frames")
    detector, ref_kp, ref_desc = build_detector(logo)
    model = HERE / "models" / "face_detection_yunet_2023mar.onnx"
    if not model.is_file(): parser.error(f"YuNet model missing: {model}")
    yunet = cv2.FaceDetectorYN.create(str(model), "", (320, 320), th["face_yunet_score_min"], 0.3, 5000)
    cascades = []
    for name in ("haarcascade_frontalface_default.xml", "haarcascade_profileface.xml"):
        candidate = cv2.CascadeClassifier(cv2.data.haarcascades + name)
        if not candidate.empty(): cascades.append(candidate)
    meta = probe(args.clip); duration = count / fps
    gates = {
        "face": face_gate(samples, yunet, cascades, fps, th, args.frames_dir),
        "logo": logo_gate(samples[::2], detector, ref_kp, ref_desc, fps, th),
        "abrupt_change": abrupt_gate(all_frames, fps, th),
        "color_drift": color_gate(samples[::2], fps, product, th),
        "flicker": flicker_gate(all_frames, fps, th),
        "watermark": watermark_gate(samples, fps, th),
        "overlay": overlay_gate(samples, fps, th, args.frames_dir),
        "audio": audio_gate(meta, th),
    }
    reasons = [name for name, result in gates.items() if not result["pass"]]
    result = {"clip": str(args.clip), "duration": round(duration, 3), "gates": gates, "overall": {"pass": not reasons, "reasons": reasons}}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"out": str(args.out), "overall": result["overall"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
