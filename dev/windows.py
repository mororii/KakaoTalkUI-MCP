"""카카오톡 프로세스의 최상위 창을 요약한다(제목은 길이만)."""
import json
import sys
from pathlib import Path

import win32gui
import win32process

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from kakao_mcp import qt_controller

pid = qt_controller.is_kakaotalk_running()['pid']
rows = []


def visit(hwnd, _):
    try:
        _, owner_pid = win32process.GetWindowThreadProcessId(hwnd)
    except Exception:
        return True
    if owner_pid != pid:
        return True
    rect = win32gui.GetWindowRect(hwnd)
    rows.append(dict(hwnd=hwnd, cls=win32gui.GetClassName(hwnd), visible=bool(win32gui.IsWindowVisible(hwnd)),
                     owner=win32gui.GetWindow(hwnd, 4), title_len=len(win32gui.GetWindowText(hwnd)),
                     w=rect[2] - rect[0], h=rect[3] - rect[1], enabled=bool(win32gui.IsWindowEnabled(hwnd))))
    return True


win32gui.EnumWindows(visit, None)
show_all = '--all' in sys.argv
out = [row for row in rows if show_all or row['visible']]
print(json.dumps({'foreground': win32gui.GetForegroundWindow(), 'count': len(rows), 'windows': out}, ensure_ascii=False))
