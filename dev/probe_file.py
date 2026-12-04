"""개발용: 나와의 채팅에 파일을 붙여넣은 뒤 화면 변화를 기록한다.

사용: python dev/probe_file.py <파일> [--clip hdrop|shell] [--script probe_file_paste.ps1]
"""
import json
import os
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import win32clipboard
import win32gui
import win32process

ROOT = Path(__file__).resolve().parent.parent
PRIVATE = ROOT / 'dev' / 'private'
sys.path.insert(0, str(ROOT / 'src'))
from kakao_mcp import delivery  # noqa: E402


def option(flag, default):
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default


@contextmanager
def shell_clipboard(path):
    """탐색기에서 Ctrl+C 한 것과 같은 셸 자료 개체를 클립보드에 올린다."""
    import pythoncom
    from win32com.shell import shell
    pythoncom.OleInitialize()
    desktop = shell.SHGetDesktopFolder()
    parent = shell.SHParseDisplayName(os.path.dirname(path), 0)[0]
    folder = desktop.BindToObject(parent, None, shell.IID_IShellFolder)
    child = folder.ParseDisplayName(0, None, os.path.basename(path))[1]
    data = folder.GetUIObjectOf(0, [child], pythoncom.IID_IDataObject, 0)[1]
    pythoncom.OleSetClipboard(data)
    pythoncom.OleFlushClipboard()
    yield win32clipboard.GetClipboardSequenceNumber()


def windows(pid):
    rows = []

    def visit(hwnd, _):
        try:
            if win32process.GetWindowThreadProcessId(hwnd)[1] == pid and win32gui.IsWindowVisible(hwnd):
                rect = win32gui.GetWindowRect(hwnd)
                rows.append((hwnd, win32gui.GetClassName(hwnd), win32gui.GetWindow(hwnd, 4),
                             rect[2] - rect[0], rect[3] - rect[1]))
        except Exception:
            pass
        return True
    win32gui.EnumWindows(visit, None)
    return rows


name = (PRIVATE / 'self_room.txt').read_text(encoding='utf-8').strip()
path = str(Path(sys.argv[1]).resolve())
clip = option('--clip', 'hdrop')
script = option('--script', 'probe_file_paste.ps1')
room = delivery.resolve(name)
room.verify()
request = PRIVATE / 'probe-request.json'
output = PRIVATE / 'probe-output.json'
output.unlink(missing_ok=True)
seen, stop = {}, threading.Event()
before = {row[0] for row in windows(room.pid)}


def watch():
    started = time.perf_counter()
    while not stop.is_set():
        for row in windows(room.pid):
            if row[0] not in before and row[0] not in seen:
                seen[row[0]] = dict(t=round(time.perf_counter() - started, 2), cls=row[1],
                                    owner_is_room=row[2] == room.hwnd, owner=row[2], w=row[3], h=row[4])
        time.sleep(.05)


manager = shell_clipboard(path) if clip == 'shell' else delivery.file_clipboard(path)
with manager as sequence:
    request.write_text(json.dumps(dict(room.arguments(), path=path, sequence=sequence), ensure_ascii=False),
                       encoding='utf-8')
    env = dict(os.environ, KAKAO_MCP_UIA_SCRIPT=str(ROOT / 'src/kakao_mcp/qt_uia.ps1'))
    thread = threading.Thread(target=watch, daemon=True)
    thread.start()
    done = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Sta', '-File', str(ROOT / 'dev' / script),
                           '-RequestPath', str(request), '-OutputPath', str(output)],
                          stdin=subprocess.DEVNULL, capture_output=True, env=env, creationflags=0x08000000)
    stop.set()
(PRIVATE / 'probe-stderr.log').write_bytes(done.stderr)
(PRIVATE / 'probe-stdout.log').write_bytes(done.stdout)
print(json.dumps({'exit': done.returncode, 'output_exists': output.is_file(), 'stderr_bytes': len(done.stderr),
                  'new_windows': list(seen.values()), 'windows_now': len(windows(room.pid))}))
delivery.bridge.close()
