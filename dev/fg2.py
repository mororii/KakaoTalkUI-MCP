"""개발용: 지금 맨 앞 창이 카카오톡 것인지 출력한다. --away 를 주면 카카오톡이 아닌 가장 위 창을 앞으로 보낸다.

창 제목은 출력하지 않는다.
"""
import sys
import time
from pathlib import Path

import win32api
import win32con
import win32gui
import win32process


def exe_of(hwnd):
    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    try:
        handle = win32api.OpenProcess(0x1000, False, pid)
        try:
            return Path(win32process.GetModuleFileNameEx(handle, 0)).name
        finally:
            handle.Close()
    except Exception:
        return '?'


if '--away' in sys.argv:
    found = []

    def visit(hwnd, _):
        if (win32gui.IsWindowVisible(hwnd) and not win32gui.IsIconic(hwnd) and win32gui.GetWindowText(hwnd)
                and not win32gui.GetWindow(hwnd, win32con.GW_OWNER)
                and exe_of(hwnd).lower() not in {'kakaotalkui.exe', 'kakaotalk.exe', 'explorer.exe', '?'}
                and not (win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOOLWINDOW)):
            found.append(hwnd)

    win32gui.EnumWindows(visit, None)
    if found:
        win32api.keybd_event(18, 0, 0, 0)
        win32api.keybd_event(18, 0, 2, 0)
        try:
            win32gui.SetForegroundWindow(found[0])
        except Exception as error:
            print('could not move away:', type(error).__name__)
    time.sleep(0.4)

h = win32gui.GetForegroundWindow()
print('foreground', h, exe_of(h))
