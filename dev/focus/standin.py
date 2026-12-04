"""The program "the user is working in", as its own process (see focus_probe2.py).

    python.exe -B standin.py <kakao pid> <folder> <seconds>

Shows a plain window, keeps it in front at the start, types an unassigned key into it every 0.6 s while it is in
front (so Windows sees a user who is typing here), and records every few ms which window is in front, whether a
KakaoTalk window lies over it, and whether it still holds the keyboard focus. Stops when <folder>/stop exists.
"""
import ctypes
import json
import sys
import time
from ctypes import wintypes
from pathlib import Path

u = ctypes.WinDLL('user32', use_last_error=True)
k = ctypes.WinDLL('kernel32', use_last_error=True)
u.GetForegroundWindow.restype = wintypes.HWND
u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
u.GetWindowThreadProcessId.restype = wintypes.DWORD
u.CreateWindowExW.restype = wintypes.HWND
u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                              ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
u.GetTopWindow.restype = wintypes.HWND
u.GetTopWindow.argtypes = [wintypes.HWND]
u.GetWindow.restype = wintypes.HWND
u.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
for name in ('IsWindow', 'IsWindowVisible', 'IsIconic', 'SetForegroundWindow', 'DestroyWindow'):
    getattr(u, name).argtypes = [wintypes.HWND]
u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
u.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.DWORD), ('flags', wintypes.DWORD), ('hwndActive', wintypes.HWND),
                ('hwndFocus', wintypes.HWND), ('hwndCapture', wintypes.HWND), ('hwndMenuOwner', wintypes.HWND),
                ('hwndMoveSize', wintypes.HWND), ('hwndCaret', wintypes.HWND), ('rcCaret', wintypes.RECT)]


def pid_of(hwnd):
    pid = wintypes.DWORD()
    tid = u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value, tid


def class_of(hwnd):
    text = ctypes.create_unicode_buffer(128)
    u.GetClassNameW(hwnd, text, 128)
    return text.value


def rect_of(hwnd):
    r = wintypes.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def to_front(hwnd):
    if u.GetForegroundWindow() == hwnd:
        return True
    if u.SetForegroundWindow(hwnd):
        time.sleep(0.02)
        if u.GetForegroundWindow() == hwnd:
            return True
    _, front = pid_of(u.GetForegroundWindow())
    me = k.GetCurrentThreadId()
    if front and front != me and u.AttachThreadInput(me, front, True):
        try:
            u.SetForegroundWindow(hwnd)
        finally:
            u.AttachThreadInput(me, front, False)
    time.sleep(0.02)
    return u.GetForegroundWindow() == hwnd


def main():
    kakao, folder, seconds = int(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3])
    sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    w, h = int(sw * 0.62), int(sh * 0.62)
    x, y = (sw - w) // 2, (sh - h) // 2
    if len(sys.argv) > 4 and sys.argv[4] == 'over-kakao':
        # lie exactly where KakaoTalk's windows are, so a window it opens would show up over this one
        boxes, hwnd = [], u.GetTopWindow(None)
        while hwnd:
            if u.IsWindowVisible(hwnd) and not u.IsIconic(hwnd) and pid_of(hwnd)[0] == kakao:
                boxes.append(rect_of(hwnd))
            hwnd = u.GetWindow(hwnd, 2)
        boxes = [b for b in boxes if b[2] - b[0] > 40 and b[3] - b[1] > 40]
        if boxes:
            x, y = min(b[0] for b in boxes) - 60, min(b[1] for b in boxes) - 60
            w, h = max(b[2] for b in boxes) + 60 - x, max(b[3] for b in boxes) + 60 - y
    probe = u.CreateWindowExW(0, 'STATIC', '창 전환 측정 중 (KakaoTalkUI MCP, 저절로 닫힙니다)', 0x10CF0000,
                              x, y, w, h, None, None, None, None)
    in_front = to_front(probe)
    (folder / 'ready.json').write_text(json.dumps(dict(hwnd=probe, pid=k.GetCurrentProcessId(), in_front=in_front)))
    me = k.GetCurrentThreadId()
    front_events, samples, alt, moves, keys, retaken = [], [], [], [], 0, 0
    message = wintypes.MSG()
    last, last_sample, last_key, cursor = None, 0.0, 0.0, None
    stop, want_front = folder / 'stop', folder / 'front'
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and u.IsWindow(probe) and not stop.exists():
        while u.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
            u.TranslateMessage(ctypes.byref(message))
            u.DispatchMessageW(ctypes.byref(message))
        now = time.time_ns()
        front = u.GetForegroundWindow()
        if front != last:
            front_events.append((now, front or 0, pid_of(front)[0] == kakao if front else False, class_of(front) if front else ''))
            last = front
        if front == probe and now - last_key > 600_000_000:
            u.keybd_event(0xE8, 0, 0, 0)
            u.keybd_event(0xE8, 0, 2, 0)
            last_key = now
            keys += 1
        if u.GetAsyncKeyState(0x12) & 0x8001:
            alt.append(now)
        point = wintypes.POINT()
        u.GetCursorPos(ctypes.byref(point))
        if cursor is not None and (point.x, point.y) != cursor:
            moves.append(now)
        cursor = (point.x, point.y)
        if now - last_sample > 20_000_000:
            above, below, over = True, 0, 0
            pl, pt, pr, pb = rect_of(probe)
            hwnd = u.GetTopWindow(None)
            while hwnd:
                if hwnd == probe:
                    above = False
                elif u.IsWindowVisible(hwnd) and not u.IsIconic(hwnd) and pid_of(hwnd)[0] == kakao:
                    l, t, r, b = rect_of(hwnd)
                    if l < pr and r > pl and t < pb and b > pt and (r - l) > 40 and (b - t) > 40:
                        over, below = over + above, below + (not above)
                hwnd = u.GetWindow(hwnd, 2)
            info = GUITHREADINFO(ctypes.sizeof(GUITHREADINFO))
            focus = bool(u.GetGUIThreadInfo(me, ctypes.byref(info))) and info.hwndFocus == probe and info.hwndActive == probe
            samples.append((now, front == probe, over, below, focus))
            last_sample = now
        if want_front.exists():          # the driver asks for the start position between steps
            retaken += to_front(probe)
            try:
                want_front.unlink()
            except OSError:
                pass
        time.sleep(0.004)
    (folder / 'standin.json').write_text(json.dumps(dict(front=front_events, samples=samples, alt=alt, moves=moves,
                                                          keys=keys, retaken=retaken)))
    if u.IsWindow(probe):
        u.DestroyWindow(probe)


if __name__ == '__main__':
    main()
