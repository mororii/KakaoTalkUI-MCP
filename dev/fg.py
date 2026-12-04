"""개발용: 지금 맨 앞 창이 카카오톡 것인지와 창 번호만 출력한다."""
import win32gui, win32process, win32api
from pathlib import Path
h = win32gui.GetForegroundWindow()
pid = win32process.GetWindowThreadProcessId(h)[1]
try:
    handle = win32api.OpenProcess(0x1000, False, pid)
    exe = Path(win32process.GetModuleFileNameEx(handle, 0)).name
    handle.Close()
except Exception:
    exe = '?'
print('foreground', h, exe)
