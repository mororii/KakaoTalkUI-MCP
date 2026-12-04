"""Run tool calls and record, for each one, how long a KakaoTalk window was in front of the user's program.

    python dev/focus/watch.py [--old] '[["kakao_open_room", {"room_name": "@SELF"}], ...]'

The watcher only looks: nothing is put in front and no key is typed (unlike focus_probe2.py, whose
stand-in window disturbs a user who is typing). A call that starts with KakaoTalk already in front
says nothing about focus and is marked "kakao_first". --old runs the built bundle's code
(dist/KakaoTalkUI-MCP/app) instead of src, for a before/after comparison.

"@SELF", "@R1" ... come from dev/private (see dev/rooms.py). Full results go to
dev/private/watch-<n>-<tool>.json; printed are statuses, counts and times only.
"""
import asyncio
import ctypes
import inspect
import json
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
OLD = '--old' in sys.argv
ARGUMENTS = [value for value in sys.argv[1:] if value != '--old']
sys.path.insert(0, str(ROOT / ('dist/KakaoTalkUI-MCP/app' if OLD else 'src')))
sys.path.insert(1, str(ROOT / 'dev'))
import rooms  # noqa: E402

PRIVATE = ROOT / 'dev' / 'private'
u = ctypes.WinDLL('user32')
u.GetForegroundWindow.restype = wintypes.HWND
u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
u.GetWindowThreadProcessId.restype = wintypes.DWORD
u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]


class GuiThreadInfo(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.DWORD), ('flags', wintypes.DWORD), ('hwndActive', wintypes.HWND),
                ('hwndFocus', wintypes.HWND), ('hwndCapture', wintypes.HWND), ('hwndMenuOwner', wintypes.HWND),
                ('hwndMoveSize', wintypes.HWND), ('hwndCaret', wintypes.HWND), ('rcCaret', wintypes.RECT)]


class LastInput(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.UINT), ('dwTime', wintypes.DWORD)]


def owner(hwnd):
    pid = wintypes.DWORD()
    thread = u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) if hwnd else 0
    return pid.value, thread


def focus_of(thread):
    info = GuiThreadInfo(cbSize=ctypes.sizeof(GuiThreadInfo))
    return info.hwndFocus if u.GetGUIThreadInfo(thread, ctypes.byref(info)) else None


def idle_ms():
    info = LastInput(cbSize=ctypes.sizeof(LastInput))
    u.GetLastInputInfo(ctypes.byref(info))
    return (ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF


class Watch(threading.Thread):
    """Who is in front, sampled about every 2 ms, and whether the user's window kept its keyboard focus."""

    def __init__(self, kakao_pid):
        super().__init__(daemon=True)
        self.kakao, self.done, self.events, self.focus_lost = kakao_pid, False, [], 0.0
        self.window = u.GetForegroundWindow()
        pid, self.thread = owner(self.window)
        self.kakao_first = pid == kakao_pid
        self.user_window = self.kind(self.window).split(' ')[0] if self.window else 'none'
        self.focus = focus_of(self.thread)
        self.idle = idle_ms()

    def who(self, hwnd):
        return 'none' if not hwnd else 'kakao' if owner(hwnd)[0] == self.kakao else 'user'

    @staticmethod
    def kind(hwnd):
        """Which window came forward: its window class and size, never its title."""
        name, box = ctypes.create_unicode_buffer(64), wintypes.RECT()
        u.GetClassNameW(hwnd, name, 64)
        u.GetWindowRect(hwnd, ctypes.byref(box))
        return f'{name.value} {box.right - box.left}x{box.bottom - box.top}'

    def run(self):
        last, before = None, time.perf_counter()
        self.began, self.seen = before, []
        while not self.done:
            now, hwnd = time.perf_counter(), u.GetForegroundWindow()
            who = self.who(hwnd)
            if who != last:
                self.events.append((now, who))
                last = who
                if who == 'kakao':
                    self.seen.append(f'{round((now - self.began) * 1000)}ms {self.kind(hwnd)}')
            if hwnd == self.window and self.focus and focus_of(self.thread) != self.focus:
                self.focus_lost += now - before
            before = now
            time.sleep(0.002)
        self.events.append((time.perf_counter(), 'end'))

    def summary(self):
        spans = [(b[0] - a[0]) * 1000 for a, b in zip(self.events, self.events[1:]) if a[1] == 'kakao']
        return dict(kakao_first=self.kakao_first, user_window=self.user_window, idle_s=round(self.idle / 1000), takes=len(spans),
                    kakao_ms=round(sum(spans)), longest_ms=round(max(spans, default=0)),
                    focus_lost_ms=round(self.focus_lost * 1000), **({'came_forward': self.seen} if self.seen else {}))


def shown(tool, result):
    """Counts and statuses only."""
    out = {}
    for key in ('status', 'code', 'confirmation', 'read_method', 'sent_count'):
        if key in result:
            out[key] = result[key]
    for key in ('messages', 'images', 'files', 'results', 'participants', 'rooms', 'posts'):
        if isinstance(result.get(key), list):
            out[key] = len(result[key])
    if isinstance(result.get('results'), list) and tool.startswith('kakao_send'):
        out['results'] = [row.get('status') for row in result['results']]
    if 'error' in result:
        out['error'] = rooms.mask(str(result['error']))[:160]
    return out


def main():
    ctypes.windll.winmm.timeBeginPeriod(1)
    from kakao_mcp import server, delivery, qt_controller, __version__
    pids = {pid for pid, _, _ in qt_controller._qt_windows()}
    if len(pids) != 1:
        raise SystemExit(f'expected one KakaoTalk, found {len(pids)}')
    calls = rooms.substitute(json.loads(ARGUMENTS[0]))
    print(f"code: {'bundle' if OLD else 'src'} {__version__} | calls {len(calls)}")
    failures = 0
    for index, (tool, kwargs) in enumerate(calls, 1):
        watch = Watch(next(iter(pids)))
        watch.start()
        started = time.perf_counter()
        try:
            result = getattr(server, tool)(**kwargs)
            if inspect.isawaitable(result):
                result = asyncio.run(result)
        except Exception as error:
            result = {'error': str(error), 'code': delivery.error_code(error)}
        seconds = time.perf_counter() - started
        time.sleep(0.5)   # a window that comes forward just after the call still counts
        watch.done = True
        watch.join()
        (PRIVATE / f'watch-{index}-{tool}.json').write_text(
            json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
        failed = 'error' in result or result.get('success') is False
        failures += failed
        note = rooms.mask(json.dumps(kwargs, ensure_ascii=False))
        note = ''.join(part for part in note.split('"') if part.startswith('<') and part.endswith('>'))
        print(f"{'FAIL' if failed else 'ok  '} {seconds:6.2f}s {tool} {note} "
              f"{json.dumps(shown(tool, result), ensure_ascii=False)} | front: {json.dumps(watch.summary())}")
    print(f'calls {len(calls)}, failures {failures}')
    try:
        from kakao_mcp.qt_bridge import bridge
        bridge.close()
    except Exception:
        pass


if __name__ == '__main__':
    main()
