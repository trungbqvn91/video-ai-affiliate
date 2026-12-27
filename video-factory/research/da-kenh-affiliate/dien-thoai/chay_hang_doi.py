"""Chay hang doi tu dong (24/12/2026, Trung: sang nay khong dieu phoi duoc, Claude tu dieu phoi).
Moi vong: chuan-bi -> TU KIEM man dang (caption khop file, chip san pham khop ten, cong khai, nhan AI BAT)
-> khop het thi 'duyet' (bam Dang); lech bat ky muc nao thi DUNG, giu nguyen man hinh de nguoi xem.
  python -X utf8 chay_hang_doi.py [--toi-da N] [--tk kenh_chinh1]
Mac dinh chay tu viec dau tien trong hang (hang_doi.py tu xep theo cum tai khoan)."""
import argparse, json, os, re, subprocess, sys, time

HD = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("--toi-da", type=int, default=100)
a = ap.parse_args()


def hd(*args):
    p = subprocess.run([sys.executable, "-X", "utf8", os.path.join(HD, "hang_doi.py"), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=HD)
    return p.returncode, (p.stdout + p.stderr)


def doc_hang():
    return json.load(open(os.path.join(HD, "hang_doi.json"), encoding="utf-8"))


def kiem(j, log):
    """Tra ve danh sach loi (rong = dat)."""
    import uiautomator2 as u2
    d = u2.connect()
    xml = d.dump_hierarchy()
    txt = " ".join(re.findall(r'text="([^"]*)"', xml))
    loi = []
    cap = open(j["caption"], encoding="utf-8-sig").read().strip()
    dau = re.sub(r"\s+", " ", cap)[:28]
    if dau not in re.sub(r"\s+", " ", txt):
        loi.append("caption tren man hinh khong khop file")
    ten = j["ten"].lower()[:8]
    if ten not in txt.lower():
        loi.append("chip san pham khong chua '%s'" % ten)
    if "Ai cũng có thể xem bài đăng này" not in txt:
        loi.append("khong phai che do cong khai")
    if "sau: true" not in log:
        loi.append("nhan AI khong bao BAT")
    return loi


n = 0
while n < a.toi_da:
    ma, out = hd("chuan-bi")
    if ma == 4:  # 26/12: chuan-bi hong nhat thoi (chua bam Dang) -> khoi dong lai app, thu lai DUNG 1 lan
        print(out.strip()[-1200:], flush=True)
        ds = doc_hang()
        hong = re.findall(r"#(\d+) LOI", out)
        if hong:
            for x in ds:
                if x["id"] == int(hong[-1]):
                    x["tt"], x["ghi"] = "cho", "tu thu lai " + time.strftime("%H:%M")
            json.dump(ds, open(os.path.join(HD, "hang_doi.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            subprocess.run(["adb", "shell", "am", "force-stop", "com.ss.android.ugc.trill"], timeout=30)
            time.sleep(20)
            ma, out = hd("chuan-bi")
    last = out.strip().splitlines()[-1] if out.strip() else ""
    if "het viec" in out:
        print("HET VIEC trong hang doi"); break
    if ma != 0:
        print("DUNG chuan-bi ma", ma, "|", last); break
    m = re.search(r"#(\d+) XEM", out)
    if not m:
        print("DUNG: khong doc duoc ma viec |", last); break
    jid = int(m.group(1))
    j = next(x for x in doc_hang() if x["id"] == jid)
    for lan in range(4):  # 24/12: uiautomator2 thinh thoang RemoteDisconnected -> thu lai, khong sap ca vong
        try:
            loi = kiem(j, out)
            break
        except Exception as e:  # noqa: BLE001
            print("kiem loi ket noi, thu lai:", type(e).__name__, flush=True)
            time.sleep(5)
    else:
        print(f"DUNG #{jid}: khong kiem duoc man dang"); break
    if loi:
        print(f"DUNG #{jid}: " + "; ".join(loi)); break
    ma, out2 = hd("duyet")
    print(f"#{jid} {j['tk']} {j['ten']}: ", (out2.strip().splitlines() or [""])[-1])
    if ma != 0:
        print("DUNG sau duyet ma", ma); break
    n += 1
    time.sleep(20)  # 26/12: de app xu ly xong bai vua dang roi moi chuan bi bai sau
print("da dang", n, "viec")
