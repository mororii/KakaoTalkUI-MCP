"""A stand-in user who keeps typing, to see whether any key goes astray while tools run.

    python.exe -B dev/focus/typist.py <folder> [<max seconds>]

Opens a plain window, puts it in front once, then presses an unassigned key (0xE8, types nothing
anywhere) every 40 ms like someone typing fast, wherever the keyboard happens to be. Each press
carries a number, so the window knows which presses reached it and how late. A press that does not
arrive went to another window: that is the typo a real user would get.
Writes <folder>/ready.json when typing has begun and <folder>/typist.json at the end; stops when
<folder>/stop appears. Only for a PC nobody is typing on at that moment.
"""
import ctypes
import json
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

u = ctypes.WinDLL('user32', use_last_error=True)
k = ctypes.WinDLL('kernel32', use_last_error=True)
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WndClass(ctypes.Structure):
    _fields_ = [('style', wintypes.UINT), ('lpfnWndProc', WNDPROC), ('cbClsExtra', ctypes.c_int),
                ('cbWndExtra', ctypes.c_int), ('hInstance', wintypes.HINSTANCE), ('hIcon', wintypes.HANDLE),
                ('hCursor', wintypes.HANDLE), ('hbrBackground', wintypes.HANDLE), ('lpszMenuName', wintypes.LPCWSTR),
                ('lpszClassName', wintypes.LPCWSTR)]


u.GetForegroundWindow.restype = wintypes.HWND
u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
u.GetWindowThreadProcessId.restype = wintypes.DWORD
u.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
u.DefWindowProcW.restype = ctypes.c_ssize_t
u.CreateWindowExW.restype = wintypes.HWND
u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                              ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
u.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
for name in ('SetForegroundWindow', 'DestroyWindow', 'IsWindow'):
    getattr(u, name).argtypes = [wintypes.HWND]

KEY, EVERY = 0xE8, 0.040
arrived = {}          # press number -> when its key-down reached this window
without_focus = [0]   # key-downs that came as WM_SYSKEYDOWN: the window was active but had lost the keyboard focus


class GuiThreadInfo(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.DWORD), ('flags', wintypes.DWORD), ('hwndActive', wintypes.HWND),
                ('hwndFocus', wintypes.HWND), ('hwndCapture', wintypes.HWND), ('hwndMenuOwner', wintypes.HWND),
                ('hwndMoveSize', wintypes.HWND), ('hwndCaret', wintypes.HWND), ('rcCaret', wintypes.RECT)]


def focus_state(thread, window):
    """'ok', or what the typist's thread holds instead of the keyboard focus."""
    info = GuiThreadInfo(cbSize=ctypes.sizeof(GuiThreadInfo))
    if not u.GetGUIThreadInfo(thread, ctypes.byref(info)):
        return 'unknown'
    if info.hwndFocus == window:
        return 'ok'
    return ('active' if info.hwndActive == window else 'not active') + (', no focus' if not info.hwndFocus else ', focus elsewhere')


def thread_of(hwnd):
    return u.GetWindowThreadProcessId(hwnd, None) if hwnd else 0


def class_of(hwnd):
    text = ctypes.create_unicode_buffer(64)
    u.GetClassNameW(hwnd, text, 64)
    return text.value


def to_front(hwnd):
    if u.SetForegroundWindow(hwnd):
        time.sleep(0.03)
    if u.GetForegroundWindow() != hwnd:
        front, me = thread_of(u.GetForegroundWindow()), k.GetCurrentThreadId()
        if front and front != me and u.AttachThreadInput(me, front, True):
            try:
                u.SetForegroundWindow(hwnd)
            finally:
                u.AttachThreadInput(me, front, False)
        time.sleep(0.03)
    return u.GetForegroundWindow() == hwnd


@WNDPROC
def on_message(hwnd, message, wparam, lparam):
    if message == 0x0100 and wparam == KEY:                 # WM_KEYDOWN
        arrived.setdefault((lparam >> 16) & 0xFF, []).append(time.perf_counter())
        return 0
    if message == 0x0104 and wparam == KEY:                 # WM_SYSKEYDOWN: active, but no window has the focus
        without_focus[0] += 1
        return 0
    if message == 0x0002:                                   # WM_DESTROY
        u.PostQuitMessage(0)
        return 0
    return u.DefWindowProcW(hwnd, message, wparam, lparam)


def main():
    folder = Path(sys.argv[1])
    limit = float(sys.argv[2]) if len(sys.argv) > 2 else 120
    ctypes.windll.winmm.timeBeginPeriod(1)
    before = u.GetForegroundWindow()
    name = 'KakaoTalkUiMcpTypist'
    u.RegisterClassW(ctypes.byref(WndClass(lpfnWndProc=on_message, lpszClassName=name, hbrBackground=6)))
    sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    window = u.CreateWindowExW(0, name, '타자 측정 중 (KakaoTalkUI MCP, 저절로 닫힙니다)', 0x10CF0000,
                               sw // 5, sh // 5, sw * 3 // 5, sh * 3 // 5, None, None, None, None)
    in_front = to_front(window)
    sent, stop, last_tick, main_thread = [], folder / 'stop', [0], k.GetCurrentThreadId()

    def typing():
        end = time.monotonic() + limit
        number = 0
        while time.monotonic() < end and not stop.exists():
            number += 1
            front = u.GetForegroundWindow()
            sent.append((number, time.perf_counter(), front == window,
                         focus_state(main_thread, window) if front == window else class_of(front)))
            u.keybd_event(KEY, number % 256, 0, 0)
            u.keybd_event(KEY, number % 256, 2, 0)
            last_tick[0] = k.GetTickCount()
            time.sleep(EVERY)
        time.sleep(0.3)
        u.PostMessageW(window, 0x0010, 0, 0)                # WM_CLOSE

    (folder / 'ready.json').write_text(json.dumps(dict(hwnd=window, in_front=in_front)))
    threading.Thread(target=typing, daemon=True).start()
    message = wintypes.MSG()
    while u.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        u.TranslateMessage(ctypes.byref(message))
        u.DispatchMessageW(ctypes.byref(message))
    # Pair every press with its arrival (numbers repeat every 256 presses, both lists are in order).
    lost, late = [], []
    start = sent[0][1] if sent else 0
    for number, when, was_front, other in sent:
        times = arrived.get(number % 256, [])
        if times and 0 <= times[0] - when < 2.0:
            late.append((times.pop(0) - when) * 1000)
        else:
            lost.append(dict(at_s=round(when - start, 2), front_was_typist=was_front, front_class=other))
    late.sort()
    (folder / 'typist.json').write_text(json.dumps(dict(
        in_front_at_start=in_front, last_press_tick=last_tick[0], pressed=len(sent), arrived=len(late), lost=len(lost),
        came_without_focus=without_focus[0],
        late_ms=dict(median=round(late[len(late) // 2], 1), p99=round(late[int(len(late) * 0.99)], 1),
                     worst=round(late[-1], 1)) if late else None,
        over_20ms=sum(1 for value in late if value > 20), lost_presses=lost[:60]), ensure_ascii=False, indent=1))
    if before and u.IsWindow(before):
        to_front(before)


if __name__ == '__main__':
    main()
