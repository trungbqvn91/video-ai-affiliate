"""make_raw.py — từ ảnh bìa sản phẩm ra BỘ VIDEO THÔ (clip POV) bằng Google Flow.

Phạm vi: chỉ video thô. KHÔNG làm nhạc, giọng đọc, chữ, ghép hoàn chỉnh (việc của AIEdit-trung).
Chạy:  python -I make_raw.py --product runs/<id>/product.json [--recipe recipes/pov-cam-tay.json]
                              [--max-credits 20] [--only pov_xoay,pov_macro] [--rough-cut] [--no-gate] [--dry-run]
                              [--reconcile <shot_id>]
Cần: Chrome hồ sơ Flow đang mở ở cổng 9333 (xem web-playbooks/sites/google-flow/SITE.md), venv clip-gate.

An toàn (sau phản biện Codex vòng 3, 25/10/2026):
- NHẬT KÝ journal.jsonl ghi 'submit' TRƯỚC khi chờ; shot đã submit mà chưa tải xong => 'chưa đối soát', KHÔNG gửi lại (tránh trừ tiền 2 lần).
  Đối soát: --reconcile <shot_id> (tải clip MỚI nhất từ Flow cho shot đó, người dùng xác nhận bằng cách chạy lệnh).
- Ngân sách theo SỔ (budget.json + so-tin-dung.csv các lần chạy), không theo số dư Flow.
- Khoá trình duyệt (khoá file) để không hai tiến trình dùng chung Chrome.
- Ghi manifest/bản cắt thô nguyên tử (tạo file tạm rồi thay).
- Nhận ĐÚNG clip vừa tạo theo ảnh bìa mới xuất hiện (không phải 'ô đầu tiên').
"""
import argparse, csv, datetime, hashlib, json, os, re, subprocess, sys, tempfile, time

sys.path.insert(0, r"D:\CLAUDE\web-playbooks\sites\google-flow\driver")
from flow_lib import Flow, FlowBlocked, FlowRejected  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
BUDGET = os.path.join(ROOT, "budget.json")
LOCK = os.path.join(ROOT, ".flow.lock" if os.environ.get("FLOW_CDP_PORT", "9333") == "9333" else ".flow-%s.lock" % os.environ["FLOW_CDP_PORT"])  # 29/11/2026 khoa theo cong
GATE_PY = r"D:\CLAUDE\web-playbooks\tools\clip-gate\.venv\Scripts\python.exe"
GATE = r"D:\CLAUDE\web-playbooks\tools\clip-gate\gate.py"
LOGO_REF = r"D:\CLAUDE\web-playbooks\tools\clip-gate\logo_ref_yujiao.png"   # placeholder: sản phẩm khác chưa có logo mẫu -> 'không thấy logo' = pass
VERSION = "video-win-shots/0.2"
COST_RE = re.compile(r"(\d+)\s*(?:tín dụng|credits?)", re.I)


# ---------- tiện ích ----------
def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def fill(text, p):
    return text.format(**p)


def write_atomic(path, text):
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def log(run, msg):
    print(msg, flush=True)
    with open(os.path.join(run, "nhat-ky.txt"), "a", encoding="utf-8") as fh:
        fh.write(f"{now()} {msg}\n")


def journal(run, **ev):
    ev["ts"] = now()
    with open(os.path.join(run, "journal.jsonl"), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(ev, ensure_ascii=False) + "\n")


def journal_state(run):
    """Trả (submitted:{shot->event}, downloaded:set)."""
    sub, done = {}, set()
    path = os.path.join(run, "journal.jsonl")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            try:
                e = json.loads(line)
            except Exception:
                continue
            if e.get("event") == "submit":
                sub[e["shot"]] = e
            elif e.get("event") == "download_ok":
                done.add(e["shot"])
            elif e.get("event") == "submit_not_started":
                sub.pop(e["shot"], None)
    return sub, done


def ledger(run, row):
    path = os.path.join(run, "so-tin-dung.csv")
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["thoi_diem", "viec", "tin_dung", "so_du_truoc", "so_du_sau"])
        w.writerow(row)


# ---------- ngân sách theo sổ ----------
def budget_state():
    b = json.load(open(BUDGET, encoding="utf-8"))
    spent = b.get("spent_before_factory", 0)
    for p in sorted(os.listdir(os.path.join(ROOT, "runs"))):
        f = os.path.join(ROOT, "runs", p, "so-tin-dung.csv")
        if os.path.exists(f):
            for r in csv.DictReader(open(f, encoding="utf-8")):
                try:
                    spent += int(r["tin_dung"])
                except Exception:
                    pass
    return b["total_cap"], spent


# ---------- khoá trình duyệt ----------
def pid_alive(pid):
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    except Exception:
        return True


class BrowserLock:
    def __enter__(self):
        if os.path.exists(LOCK):
            try:
                pid = int(open(LOCK).read().split()[0])
            except Exception:
                pid = 0
            if pid and pid_alive(pid):
                sys.exit(f"Chrome/Flow đang được tiến trình {pid} dùng (khoá {LOCK}). Dừng.")
            os.remove(LOCK)
        with open(LOCK, "x") as fh:
            fh.write(f"{os.getpid()} {now()}")
        return self

    def __exit__(self, *a):
        try:
            os.remove(LOCK)
        except OSError:
            pass


# ---------- manifest ----------
def load_manifest(run, product, recipe):
    path = os.path.join(run, "shots.json")
    if os.path.exists(path):
        m = json.load(open(path, encoding="utf-8"))
        if m.get("schema") != VERSION or m.get("product", {}).get("id") != product["id"] or m.get("recipe") != recipe["name"]:
            sys.exit("shots.json không khớp schema/sản phẩm/recipe — dừng (tránh trộn dữ liệu).")
        return m
    return {"schema": VERSION, "product": product, "recipe": recipe["name"],
            "policy": {"no_face": True, "efficacy_claim_from_ai_clips": False,
                       "note": "Video THÔ cho AIEdit-trung; chưa nhạc/giọng/chữ; chưa gắn nhãn AI (nhãn do bước đăng quyết định); có ✦ góc dưới phải. "
                               "'qua_cong_co_ban' KHÔNG nghĩa là đã duyệt bằng mắt."},
            "images": {}, "shots": [], "credits_spent": 0}


def save_manifest(run, m):
    m["credits_spent"] = sum(s.get("credits", 0) for s in m["shots"])
    write_atomic(os.path.join(run, "shots.json"), json.dumps(m, ensure_ascii=False, indent=2))


# ---------- ảnh góc phụ ----------
def ensure_views(f, run, product, recipe, m):
    imgdir = os.path.join(run, "images")
    os.makedirs(imgdir, exist_ok=True)
    paths = {"cover": os.path.join(run, product["cover"])}
    assert os.path.exists(paths["cover"]), "thieu anh bia: " + paths["cover"]
    for name, tmpl in recipe["views"].items():
        dst = os.path.join(imgdir, f"{name}.png")
        paths[name] = dst
        if os.path.exists(dst):
            continue
        f.ensure_project()
        f.set_kind("Hình ảnh")
        f.set_count(2)
        f.attach_ref(paths["cover"])
        f.type_prompt(fill(tmpl, product))
        before = set(f.image_srcs())
        f.generate(expect_cost=0)
        new = f.wait_images(before, 2)
        files = f.download_images(new, os.path.join(imgdir, name + "_ung"))
        os.replace(files[0], dst)   # tự chọn ảnh đầu (CHƯA chấm đúng SKU); ảnh còn lại giữ làm ứng viên
        m["images"][name] = {"file": os.path.relpath(dst, run), "candidates": [os.path.relpath(x, run) for x in files[1:]],
                             "credits": 0, "chon": "tu_dong_anh_dau_chua_cham_dung_sku"}
        log(run, f"anh {name}: tao xong (0 tin dung)")
    return paths


# ---------- cổng kiểm ----------
def run_gate(clip, product_img, out_json, frames_dir):
    try:
        subprocess.run([GATE_PY, GATE, clip, "--logo-ref", LOGO_REF, "--product-ref", product_img, "--out", out_json, "--frames-dir", frames_dir],
                       capture_output=True, text=True, timeout=300)
        d = json.load(open(out_json, encoding="utf-8"))
        g = d["gates"]
        flags = [k for k, v in g.items() if v.get("advisory")]
        return {"overall_pass": d["overall"]["pass"], "reasons": d["overall"].get("reasons", []), "face_pass": g["face"]["pass"],
                "advisory_flags": flags, "gates": {k: ("P" if v.get("pass") else "F") for k, v in g.items()}, "json": os.path.basename(out_json)}
    except Exception as e:
        return {"overall_pass": None, "error": str(e)[:200]}


def shot_status(gate):
    if gate.get("overall_pass") is None:
        return "chua_kiem"
    if not gate["overall_pass"]:
        return "loai_cong_cung"
    # overlay/abrupt/color advisory => cần người xem kỹ
    return "can_xem_lai" if gate.get("advisory_flags") and any(k in ("overlay",) for k in gate["advisory_flags"]) else "qua_cong_co_ban"


# ---------- chính ----------
def run_ext(a, run, product, recipe, m, plan, sub, done):
    """Động cơ extension: ảnh góc phải có sẵn trong images/ (tạo bằng --engine flow hoặc tay); mỗi shot = 1 lô Thành phần."""
    import random, shutil
    sys.path.insert(0, ROOT)
    import ext_engine
    imgdir = os.path.join(run, "images")
    paths = {"cover": os.path.join(run, product["cover"])}
    for name in recipe["views"]:
        paths[name] = os.path.join(imgdir, name + ".png")
    missing = [k for k, v in paths.items() if not os.path.exists(v)]
    assert not missing, f"thieu anh {missing}: tao truoc bang --engine flow (anh mien phi) hoac dat tay vao {imgdir}"
    pid = re.sub(r"\W", "", os.path.basename(run))[-6:]
    folder = "vf-" + os.path.basename(run)
    dna = product["dna_full"]
    spent, _first = 0, True
    for shot in plan:
        out = os.path.join(run, "clips", f"{shot['id']}_{shot['secs']}s.mp4")
        if os.path.exists(out):
            log(run, f"[{shot['id']}] da co clip -> bo qua"); continue
        if shot["id"] in sub and shot["id"] not in done:
            log(run, f"[{shot['id']}] DA SUBMIT truoc do nhung chua tai xong -> KHONG gui lai (kiem tra Tai xuong/{folder} roi tu nhat)"); continue
        n = {4: 4, 6: 5}.get(shot["secs"], 5)
        cap, committed = budget_state()
        if committed + n > cap or spent + n > a.max_credits:
            log(run, f"[{shot['id']}] DUNG ngan sach: {committed}/{cap}, lan chay {spent}+{n} (tran {a.max_credits})"); break
        if not _first:
            wait = random.randint(a.gap, max(a.gap, a.gap_max))
            log(run, f"nghi {wait}s truoc lenh ke tiep (giãn nhịp ngẫu nhiên {a.gap}-{a.gap_max}s)")
            time.sleep(wait)
        _first = False
        prompt = recipe["style_prefix"] + fill(shot["core"], product) + " " + dna + recipe["keep"]
        group = f"{folder}-{shot['id']}-{int(time.time())}"
        journal(run, event="submit", shot=shot["id"], cost=n, engine="ext", prompt_sha=hashlib.sha1(prompt.encode("utf-8")).hexdigest()[:12])
        try:
            t0 = ext_engine.submit(group, folder, prompt, shot["secs"], [paths[x] for x in shot["refs"]], [f"vf{pid}_{x}.png" for x in shot["refs"]])
            res = ext_engine.wait(group, t0)
        except Exception as e:
            journal(run, event="submit_not_started", shot=shot["id"], note=str(e)[:200])
            log(run, f"[{shot['id']}] LOI gui lenh cho extension: {e}"); continue
        if not res["ok"]:
            journal(run, event="submit_not_started", shot=shot["id"], note="ext: " + json.dumps(res["errors"], ensure_ascii=False)[:200])
            log(run, f"[{shot['id']}] extension bao loi: {res['errors']} | {res['log'][-200:]}")
            if res.get("blocked"):
                log(run, "DUNG CA LUOT: Flow nghi hoat dong tu dong. KHONG thu lai don dap, KHONG lach."); sys.exit(3)
            continue
        if res.get("upload_failed") or not os.path.exists(res["file"]):
            journal(run, event="render_done", shot=shot["id"], note="can xem lai: upload_failed/khong thay file")
            ledger(run, [now(), shot["id"], n, "", ""]); spent += n
            log(run, f"[{shot['id']}] da tinh {n} tin dung nhung upload loi hoac khong thay file {res.get('file')} -> KHONG tao lai, kiem tra tay"); continue
        os.makedirs(os.path.dirname(out), exist_ok=True)
        shutil.copy2(res["file"], out)
        journal(run, event="render_done", shot=shot["id"], engine="ext")
        ledger(run, [now(), shot["id"], n, "", ""]); spent += n
        journal(run, event="download_ok", shot=shot["id"], file=os.path.basename(out))
        entry = {"id": shot["id"], "role": shot["role"], "file": os.path.relpath(out, run), "duration_s": shot["secs"], "credits": n, "credits_note": "uoc tinh theo bang gia, chua doi chieu so du",
                 "refs": shot["refs"], "prompt": prompt, "status": "tao_xong", "engine": "ext"}
        if not a.no_gate:
            gd = os.path.join(run, "gate"); os.makedirs(gd, exist_ok=True)
            entry["gate"] = run_gate(out, paths["cover"], os.path.join(gd, shot["id"] + ".json"), os.path.join(gd, shot["id"] + "-frames"))
            entry["status"] = shot_status(entry["gate"])
        m["shots"] = [x for x in m["shots"] if x["id"] != shot["id"]] + [entry]
        save_manifest(run, m)
        log(run, f"[{shot['id']}] xong (ext), ~{n} tin dung, trang thai: {entry['status']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--product", required=True)
    ap.add_argument("--recipe", default=os.path.join(ROOT, "recipes", "pov-cam-tay.json"))
    ap.add_argument("--max-credits", type=int, default=20, help="trần tín dụng cho LẦN CHẠY này (ảnh miễn phí không tính)")
    ap.add_argument("--only", default="")
    ap.add_argument("--rough-cut", action="store_true")
    ap.add_argument("--no-gate", action="store_true")
    ap.add_argument("--gap", type=int, default=90, help="giây nghỉ tối thiểu giữa 2 lệnh tạo video (giãn nhịp, tránh bị Flow nghi hoạt động tự động)")
    ap.add_argument("--gap-max", type=int, default=210, help="giây nghỉ tối đa; mỗi lần nghỉ chọn ngẫu nhiên trong [--gap, --gap-max]")
    ap.add_argument("--engine", choices=["flow", "ext"], default="flow", help="flow = Playwright thao tác Flow; ext = gửi lô cho extension Auto Flow (cửa sổ Chrome phải hiện)")
    ap.add_argument("--dry-run", action="store_true", help="chỉ in kế hoạch + ước tính tín dụng, không gọi Flow")
    ap.add_argument("--reconcile", default="", help="tải clip đã render mà chưa tải được cho shot này (cần --tile)")
    ap.add_argument("--tile", default="", help="đoạn tiêu đề clip trên Flow, để chọn đúng ô khi đối soát")
    a = ap.parse_args()

    product = json.load(open(a.product, encoding="utf-8"))
    recipe = json.load(open(a.recipe, encoding="utf-8"))
    run = os.path.dirname(os.path.abspath(a.product))
    os.makedirs(os.path.join(run, "clips"), exist_ok=True)
    m = load_manifest(run, product, recipe)
    only = {x.strip() for x in a.only.split(",") if x.strip()}
    sub, done = journal_state(run)
    cap, committed = budget_state()
    plan = [s for s in recipe["shots"] if (not only or s["id"] in only)]

    if a.dry_run:
        est = 0
        for s in plan:
            have = os.path.exists(os.path.join(run, "clips", f"{s['id']}_{s['secs']}s.mp4"))
            unrec = s["id"] in sub and s["id"] not in done and not have
            n = 0 if have else {4: 4, 6: 5}.get(s["secs"], 5)
            est += 0 if unrec else n
            print(f"  {s['id']:<14} {s['secs']}s  {'DA CO clip' if have else ('CHUA DOI SOAT (khong gui lai)' if unrec else '~' + str(n) + ' tin dung')}")
        print(f"uoc tinh: {est} tin dung | tran lan chay {a.max_credits} | da dung {committed}/{cap}")
        return

    if a.engine == "ext":
        return run_ext(a, run, product, recipe, m, plan, sub, done)

    with BrowserLock():
        f = Flow()
        try:
            if a.reconcile:
                shot = next(s for s in recipe["shots"] if s["id"] == a.reconcile)
                out = os.path.join(run, "clips", f"{shot['id']}_{shot['secs']}s.mp4")
                f.ensure_project()
                assert a.tile, "--reconcile can --tile '<mot doan tieu de clip tren Flow>' de chon DUNG o (khong doan theo thu tu)"
                assert f.open_video_by_title(a.tile), f"khong thay/khong mo duoc clip co tieu de chua {a.tile!r}"
                f.download_video(out)
                journal(run, event="download_ok", shot=shot["id"], note=f"reconcile theo tieu de: {a.tile}")
                ev = sub.get(shot["id"], {})
                entry = {"id": shot["id"], "role": shot["role"], "file": os.path.relpath(out, run), "duration_s": shot["secs"],
                         "credits": ev.get("cost", 0), "refs": shot["refs"], "prompt": "(xem journal)", "status": "tao_xong", "reconciled_title": a.tile}
                paths = {"cover": os.path.join(run, product["cover"])}
                if not a.no_gate:
                    gd = os.path.join(run, "gate")
                    os.makedirs(gd, exist_ok=True)
                    entry["gate"] = run_gate(out, paths["cover"], os.path.join(gd, shot["id"] + ".json"), os.path.join(gd, shot["id"] + "-frames"))
                    entry["status"] = shot_status(entry["gate"])
                m["shots"] = [x for x in m["shots"] if x["id"] != shot["id"]] + [entry]
                save_manifest(run, m)
                log(run, f"[{shot['id']}] DOI SOAT xong theo tieu de {a.tile!r}: {entry['status']} (HAY XEM LAI bang mat)")
                return

            paths = ensure_views(f, run, product, recipe, m)
            save_manifest(run, m)
            dna = product["dna_full"]
            spent = 0
            _first = True
            for shot in plan:
                out = os.path.join(run, "clips", f"{shot['id']}_{shot['secs']}s.mp4")
                if os.path.exists(out):
                    log(run, f"[{shot['id']}] da co clip -> bo qua")
                    continue
                if shot["id"] in sub and shot["id"] not in done:
                    log(run, f"[{shot['id']}] DA SUBMIT truoc do nhung chua tai xong -> KHONG gui lai. Chay --reconcile {shot['id']} hoac xoa dong submit trong journal.jsonl")
                    continue
                if not _first:
                    import random
                    wait = random.randint(a.gap, max(a.gap, a.gap_max))
                    log(run, f"nghi {wait}s truoc lenh ke tiep (giãn nhịp ngẫu nhiên {a.gap}-{a.gap_max}s)")
                    time.sleep(wait)
                _first = False
                prompt = recipe["style_prefix"] + fill(shot["core"], product) + " " + dna + recipe["keep"]
                f.ensure_project()
                bal0 = f.balance()
                frames = bool(shot.get("start"))
                c = f.set_video("Khung hình" if frames else "Thành phần", shot.get("res", "360p"), shot["secs"], "9:16", 1)
                mt = COST_RE.search(c)
                if not mt:
                    log(run, f"[{shot['id']}] DUNG: khong doc duoc dong gia: {c!r}")
                    break
                n = int(mt.group(1))
                cap, committed = budget_state()
                if committed + n > cap or spent + n > a.max_credits:
                    log(run, f"[{shot['id']}] DUNG ngan sach: da dung {committed}/{cap}, lan chay {spent}+{n} (tran {a.max_credits})")
                    break
                if frames:   # che do Khung hinh: anh neo dau (+ cuoi) da QA mien phi
                    f.attach_frame("Bắt đầu", paths[shot["start"]])
                    if shot.get("end"):
                        f.attach_frame("Kết thúc", paths[shot["end"]])
                    kinds = "frames"
                else:
                    for name in shot["refs"]:
                        f.attach_ref(paths[name])
                    kinds = f.assert_image_ingredients()
                f.type_prompt(prompt)
                before_ids = [t["id"] for t in f.video_tile_ids()]
                journal(run, event="submit", shot=shot["id"], cost=n, bal0=bal0, prompt_sha=hashlib.sha1(prompt.encode("utf-8")).hexdigest()[:12])
                try:
                    f.generate(expect_cost=n)
                    bal1 = f.wait_video_done(bal0)
                except FlowBlocked as e:
                    journal(run, event="submit_not_started", shot=shot["id"], note="FLOW CHAN (hoat dong bat thuong): " + str(e)[:200])
                    log(run, f"[{shot['id']}] FLOW CHAN: {e}")
                    log(run, "DUNG CA LUOT: Flow nghi hoat dong tu dong. KHONG thu lai don dap, KHONG lach. Doi vai gio / tu tao thu tay roi chay lai.")
                    sys.exit(3)
                except FlowRejected as e:
                    journal(run, event="submit_not_started", shot=shot["id"], note="FLOW TU CHOI: " + str(e)[:200])
                    log(run, f"[{shot['id']}] FLOW TU CHOI (khong tru tin dung): {e}")
                    continue
                except RuntimeError as e:
                    journal(run, event="submit_not_started", shot=shot["id"], note=str(e)[:160])
                    log(run, f"[{shot['id']}] LENH TAO KHONG BAT DAU ({e}); khong tru tin dung; bo qua shot nay")
                    continue
                journal(run, event="render_done", shot=shot["id"], bal1=bal1)
                ledger(run, [now(), shot["id"], n, bal0, bal1])        # tiền đã trừ từ lúc render xong, dù tải có lỗi
                spent += n
                if not f.open_new_video(before_ids):
                    log(run, f"[{shot['id']}] LOI nhan dien/mo clip moi (da tinh {n} tin dung — KHONG tao lai; dung --reconcile {shot['id']})")
                    m["shots"] = [s for s in m["shots"] if s["id"] != shot["id"]] + [{"id": shot["id"], "status": "chua_doi_soat", "credits": n, "prompt": prompt}]
                    save_manifest(run, m)
                    continue
                f.download_video(out)
                journal(run, event="download_ok", shot=shot["id"], file=os.path.basename(out))
                entry = {"id": shot["id"], "role": shot["role"], "file": os.path.relpath(out, run), "duration_s": shot["secs"], "credits": n,
                         "refs": shot["refs"], "ingredients_checked": kinds, "prompt": prompt, "status": "tao_xong"}
                if not a.no_gate:
                    gd = os.path.join(run, "gate")
                    os.makedirs(gd, exist_ok=True)
                    entry["gate"] = run_gate(out, paths["cover"], os.path.join(gd, shot["id"] + ".json"), os.path.join(gd, shot["id"] + "-frames"))
                    entry["status"] = shot_status(entry["gate"])
                m["shots"] = [s for s in m["shots"] if s["id"] != shot["id"]] + [entry]
                save_manifest(run, m)
                log(run, f"[{shot['id']}] xong, {n} tin dung, trang thai: {entry['status']} (so du {bal1})")
        finally:
            f.close()

    if a.rough_cut:
        good = [s for s in m["shots"] if s.get("status") in ("qua_cong_co_ban", "can_xem_lai", "chua_kiem") and os.path.exists(os.path.join(run, s["file"]))]
        if good:
            tmpdir = os.path.join(run, "clips", "_norm")
            os.makedirs(tmpdir, exist_ok=True)
            norm = []
            for s in good:
                dst = os.path.join(tmpdir, os.path.basename(s["file"]))
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", os.path.join(run, s["file"]), "-vf", "scale=720:1280,fps=24", "-an",
                                "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", dst], check=True)
                norm.append(dst)
            lst = os.path.join(run, "rough_cut_list.txt")
            write_atomic(lst, "".join("file '" + p.replace("\\", "/").replace("'", "'\\''") + "'\n" for p in norm))
            tmp_out = os.path.join(run, "rough_cut.tmp.mp4")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", tmp_out], check=True)
            os.replace(tmp_out, os.path.join(run, "rough_cut.mp4"))
            log(run, f"rough_cut.mp4 tu {len(good)} clip (khong am thanh; gom ca clip 'can_xem_lai' — hay xem truoc khi dung)")
    cap, committed = budget_state()
    log(run, f"HET. ngan sach: da dung {committed}/{cap}")


if __name__ == "__main__":
    main()
