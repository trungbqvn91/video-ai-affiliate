"""Khoa dung chung cho Chrome/Flow (cong CDP 9333): CUNG file .flow.lock voi make_raw.py (cung dinh dang '<pid> <gio>').
Nhieu tien trinh (make_raw, make_clip, tao_dieu) khong duoc cung dieu khien Flow mot luc: Flow chan 'hoat dong bat thuong'.
Dung:  with FlowLock(): ...   (tien trinh khac dang giu khoa => thoat ngay, khong cho; khoa cua tien trinh da chet => don va lay)."""
import datetime
import os
import subprocess
import sys

_P = os.environ.get("FLOW_CDP_PORT", "9333")  # 29/11/2026: khoa RIENG theo cong/tai khoan (9333 giu ten cu .flow.lock)
LOCK = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".flow.lock" if _P == "9333" else f".flow-{_P}.lock")


def _song(pid):
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    except Exception:
        return True


class FlowLock:
    def __enter__(self):
        if os.path.exists(LOCK):
            try:
                pid = int(open(LOCK).read().split()[0])
            except Exception:
                pid = 0
            if pid and pid != os.getpid() and _song(pid):
                sys.exit(f"Chrome/Flow dang duoc tien trinh {pid} dung (khoa {LOCK}). DUNG, khong dung chung.")
            os.remove(LOCK)
        with open(LOCK, "x") as fh:
            fh.write(f"{os.getpid()} {datetime.datetime.now().isoformat(timespec='seconds')}")
        return self

    def __exit__(self, *a):
        try:
            if int(open(LOCK).read().split()[0]) == os.getpid():
                os.remove(LOCK)
        except Exception:
            pass
