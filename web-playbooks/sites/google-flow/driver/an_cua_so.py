"""Day cua so Chrome cua 1 cong CDP XUONG DUOI CUNG, khong lay tieu diem, khong thu nho (Trung 30/11/2026).
Cua so khong che man hinh; bam bieu tuong Chrome tren thanh tac vu la hien len xem duoc.
Dung: python -X utf8 an_cua_so.py <cong> [hwnd_dang_lam_viec]   (--xem: chi in trang thai)"""
import ctypes
import subprocess
import sys
from ctypes import wintypes

u = ctypes.windll.user32
u.GetForegroundWindow.restype = wintypes.HWND
u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
u.SetForegroundWindow.argtypes = [wintypes.HWND]
u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
HWND_BOTTOM = wintypes.HWND(1)
NOSIZE, NOMOVE, NOACTIVATE = 0x1, 0x2, 0x10


def pid_cua_cong(cong):
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Where-Object { $_.CommandLine -match "
          f"'--remote-debugging-port={cong}(\\D|$)' -and $_.CommandLine -notmatch '--type=' }} | ForEach-Object {{ $_.ProcessId }}")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout
    return {int(x) for x in out.split()}


def cua_so(pids):
    ds = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        p = wintypes.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(p))
        cls = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(h, cls, 64)
        if p.value in pids and cls.value == "Chrome_WidgetWin_1" and u.IsWindowVisible(h) and u.GetWindowTextLengthW(h):
            ds.append(h)
        return True

    u.EnumWindows(cb, 0)
    return ds


def an(cong, truoc=None):
    ds = cua_so(pid_cua_cong(cong))
    for h in ds:
        if u.IsIconic(h):
            u.ShowWindow(h, 4)  # SW_SHOWNOACTIVATE: bo thu nho ma khong lay tieu diem
        r = wintypes.RECT()
        u.GetWindowRect(h, ctypes.byref(r))
        if r.right <= 0 or r.left <= -2000:  # dang o ngoai man hinh (luc moi mo) -> dua ve, van nam duoi cung
            u.SetWindowPos(h, HWND_BOTTOM, 100, 40, 0, 0, NOSIZE | NOACTIVATE)
        else:
            u.SetWindowPos(h, HWND_BOTTOM, 0, 0, 0, 0, NOSIZE | NOMOVE | NOACTIVATE)
    if truoc and u.GetForegroundWindow() in ds:
        u.SetForegroundWindow(wintypes.HWND(truoc))  # tra tieu diem ve cua so nguoi dung dang lam
    return ds


if __name__ == "__main__":
    cong = int(sys.argv[1])
    if "--xem" in sys.argv:
        fg = u.GetForegroundWindow()
        for h in cua_so(pid_cua_cong(cong)):
            r = wintypes.RECT()
            u.GetWindowRect(h, ctypes.byref(r))
            print("hwnd", h, "vi tri", r.left, r.top, "| thu nho", bool(u.IsIconic(h)), "| dang o truoc", h == fg)
    else:
        truoc = int(sys.argv[2]) if len(sys.argv) > 2 else None
        print("da day xuong duoi", len(an(cong, truoc)), "cua so")
