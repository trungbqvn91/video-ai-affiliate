"""XEP CANH KHONG LAP (25/12/2026). Kenh1 bi loi 23/12 'Noi dung khong co tinh tuong tac': hinh tinh hoac CANH QUAY BI LAP LAI.
Cach cu: loi dai hon ~2,6 s hoac clip dung 2 lan -> chieu lai dung doan vua chieu (166/270 video). Nay moi doan clip chi chieu MOT lan/video;
thieu thi muon phan chua dung cua clip khac (uu tien clip chua co trong video).  xep(...) cho ghep.py; do_lap(cuts) cho chot kiem."""
import random

MIN = 0.7   # doan ngan nhat (giay)


def do_lap(cuts):
    """Tong so giay hinh bi chieu lai. cuts = [[file, bat_dau, dai, ...], ...]"""
    tong = 0.0
    for i, c in enumerate(cuts):
        for b in cuts[:i]:
            if b[0] == c[0]:
                tong += max(0.0, min(b[1] + b[2], c[1] + c[2]) - max(b[1], c[1]))
    return round(tong, 2)


def xep(doan, dai_clip, lech=0.0):
    """Thu nhieu cach xep (co dinh hat giong nen chay lai ra y het), lay cach khong co manh vun va it cat nhat."""
    r, tot = random.Random(7), None
    for lan in range(400):
        try:
            kq = _xep(doan, dai_clip, (lech, lech / 2, 0.0)[lan % 3], r if lan > 2 else None)
        except SystemExit:
            continue
        ds = [m for s in kq for m in s]
        diem = (sum(max(0.0, MIN - m[2]) for m in ds) > 0.02, len(ds), lan)
        if tot is None or diem < tot[0]:
            tot = (diem, kq)
        if lan >= 2 and not tot[0][0] and tot[0][1] <= len(doan) + 2:
            break
    if tot is None:
        raise SystemExit("KHONG DU HINH de ghep khong lap: can them clip")
    return tot[1]


def _xep(doan, dai_clip, lech, r):
    """doan = [(giay, 'AB' clip uu tien)]; dai_clip = {'A': 4.0}. Tra ve [[(clip, bat_dau, dai), ...] theo tung doan]."""
    trong = {c: [(0.0, d)] for c, d in dai_clip.items()}        # khoang chua chieu
    can = {c: 0.0 for c in dai_clip}                             # nhu cau cua cac doan, de khong lay mat phan doan sau can
    chia = []
    for d, cs in doan:
        cs = cs if d > 2.4 else cs[:1]
        chia.append({c: d / len(cs) for c in cs})
        for c in cs:
            can[c] += d / len(cs)
    ty = {c: min(1.0, dai_clip[c] / can[c]) if can[c] else 1.0 for c in can}  # clip dung nhieu lan: chia deu cho cac doan

    if r:
        ty = {c: ty[c] * r.uniform(0.5, 1.0) for c in ty}

    def con(c):
        return max((b - a for a, b in trong[c]), default=0.0)

    def lay(c, d, dau):
        a, b = max(trong[c], key=lambda k: k[1] - k[0])
        d = min(d, b - a)
        st = min(max(a, lech), b - d) if dau and a == 0 and lech > 0 and ty[c] > 0.99 else a
        trong[c].remove((a, b))
        trong[c] += [k for k in ((a, st), (st + d, b)) if k[1] - k[0] > 0.05]
        return (c, round(st, 3), round(d, 3))

    ra = []
    for (d, _), uu in zip(doan, chia):
        manh, thieu = [], d
        for c, x in uu.items():
            x = min(x * ty[c], con(c), thieu)
            can[c] -= uu[c]
            if 0 < thieu - x < MIN:
                x = thieu if con(c) >= thieu else thieu - MIN
            if x >= MIN - 1e-6:
                manh.append(lay(c, x, True))
                thieu -= manh[-1][2]
        while thieu > 0.02:
            truoc = manh[-1][0] if manh else (ra[-1][-1][0] if ra else "")
            ung = sorted(trong, key=lambda c: (c == truoc, len(trong[c]) != 1 or trong[c][0] != (0.0, dai_clip[c]) or can[c] > 0.05, -(con(c) - max(0.0, can[c])) * (r.uniform(0.3, 1) if r else 1)))
            c = next((c for c in ung if con(c) - max(0.0, can[c]) >= min(MIN, thieu)), None) or max(trong, key=con)
            x = min(thieu, con(c) - max(0.0, can[c]) if con(c) - max(0.0, can[c]) >= min(MIN, thieu) else con(c))
            if 0 < thieu - x < MIN and x - (MIN - (thieu - x)) >= MIN:
                x = thieu - MIN
            if x <= 0.02:
                raise SystemExit("KHONG DU HINH de ghep khong lap: can them clip")
            manh.append(lay(c, x, False))
            thieu -= manh[-1][2]
        ra.append(manh)
    return ra
