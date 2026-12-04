"""Who has the keyboard while the MCP works? Second harness: the stand-in program is its own process.

    <bundle>/python/python.exe -B focus_probe2.py --mode baseline|lock [--steps open,read,photo,file,text]
                                                  [--snippet file.ps1 --text ...] --out <new folder>

This process plays the MCP server: a background process whose child is the KakaoTalk worker. The stand-in
program (standin.py) is started as a separate process, comes to the front and "types". In lock mode this
process itself holds the foreground lock while a step runs, as the product would. Self chat only; prints
aliases, counts and times.
"""
import argparse
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / 'dev'))
import rooms  # noqa: E402

u = ctypes.WinDLL('user32', use_last_error=True)
k = ctypes.WinDLL('kernel32', use_last_error=True)
u.GetForegroundWindow.restype = wintypes.HWND
u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
u.GetWindowThreadProcessId.restype = wintypes.DWORD


class Locker(threading.Thread):
    """Holds the foreground lock while self.on is set; every 250 ms it checks that Windows has not released it."""

    def __init__(self):
        super().__init__(daemon=True)
        self.on, self.quit = threading.Event(), threading.Event()
        self.holding, self.taken, self.failed, self.how, self.lost_at = False, 0, 0, set(), []

    def take(self):
        if u.LockSetForegroundWindow(1):
            return 'plain'
        pid = wintypes.DWORD()
        front = u.GetWindowThreadProcessId(u.GetForegroundWindow(), ctypes.byref(pid))
        me, got = k.GetCurrentThreadId(), False
        if front and front != me and u.AttachThreadInput(me, front, True):
            try:
                got = bool(u.LockSetForegroundWindow(1))
            finally:
                u.AttachThreadInput(me, front, False)
        return 'attached' if got else None

    def run(self):
        u.GetForegroundWindow()   # gives this thread a message queue
        while not self.quit.is_set():
            if self.on.is_set():
                if self.holding and not u.LockSetForegroundWindow(2):
                    self.lost_at.append(time.time_ns())
                how = self.take()
                self.holding = bool(how)
                if how:
                    self.taken += 1
                    self.how.add(how)
                else:
                    self.failed += 1
                time.sleep(0.25)
            else:
                if self.holding:
                    u.LockSetForegroundWindow(2)
                    self.holding = False
                time.sleep(0.01)
        if self.holding:
            u.LockSetForegroundWindow(2)


class Pusher(threading.Thread):
    """While self.on is set: a KakaoTalk window that shows up above the window in front is put right behind it,
    without activating anything (the user's window stays on top and keeps the keyboard)."""

    def __init__(self, kakao_pid):
        super().__init__(daemon=True)
        self.kakao, self.on, self.quit, self.pushed, self.refused = kakao_pid, threading.Event(), threading.Event(), 0, 0
        u.GetTopWindow.restype = wintypes.HWND
        u.GetTopWindow.argtypes = [wintypes.HWND]
        u.GetWindow.restype = wintypes.HWND
        u.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
        u.IsWindowVisible.argtypes = [wintypes.HWND]
        u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]

    def run(self):
        pid = wintypes.DWORD()
        while not self.quit.is_set():
            if self.on.is_set():
                front = u.GetForegroundWindow()
                u.GetWindowThreadProcessId(front, ctypes.byref(pid))
                if front and pid.value != self.kakao:
                    above, hwnd = [], u.GetTopWindow(None)
                    while hwnd and hwnd != front:
                        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                        if pid.value == self.kakao and u.IsWindowVisible(hwnd):
                            above.append(hwnd)
                        hwnd = u.GetWindow(hwnd, 2)
                    for hwnd in above:
                        if u.SetWindowPos(hwnd, front, 0, 0, 0, 0, 0x0013):   # NOSIZE | NOMOVE | NOACTIVATE
                            self.pushed += 1
                        else:
                            self.refused += 1
            time.sleep(0.01)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['baseline', 'lock'], default='baseline')
    parser.add_argument('--steps', default='open,read,photo')
    parser.add_argument('--snippet', type=Path)
    parser.add_argument('--text', default='')
    parser.add_argument('--behind', action='store_true', help='also put KakaoTalk windows that show up on top behind the window in front')
    parser.add_argument('--over', action='store_true', help="put the stand-in window where KakaoTalk's windows are")
    parser.add_argument('--out', type=Path, required=True)
    options = parser.parse_args()
    options.out.mkdir(parents=True, exist_ok=False)
    from kakao_mcp import delivery, qt_controller as qt
    names = rooms.aliases()
    room = names['SELF']
    running = qt.is_kakaotalk_running()
    kakao_pid, main_hwnd = running['pid'], running['hwnd']
    room_hwnds = {hwnd for hwnd in [qt.find_chat_window(room)] if hwnd}     # also starts the worker, before the stand-in

    standin = subprocess.Popen([sys.executable, '-B', str(HERE / 'standin.py'), str(kakao_pid), str(options.out), '150']
                               + (['over-kakao'] if options.over else []), creationflags=0x08000000)
    ready = options.out / 'ready.json'
    for _ in range(100):
        if ready.exists() and ready.stat().st_size:
            break
        time.sleep(0.05)
    probe = json.loads(ready.read_text())
    locker = Locker()
    locker.start()
    pusher = Pusher(kakao_pid)
    pusher.start()

    def start_position():
        (options.out / 'front').write_text('1')
        for _ in range(60):
            if not (options.out / 'front').exists():
                break
            time.sleep(0.02)
        time.sleep(0.35)
        return u.GetForegroundWindow() == probe['hwnd']

    attachment = options.out / '창전환측정.txt'
    attachment.write_text('KakaoTalkUI MCP 창 전환 측정용 파일\n', encoding='utf-8')

    def do(name):
        if name == 'open':
            return {'hwnd_found': bool(delivery.resolve(room).hwnd)}
        if name == 'read':
            result = qt.read_chat_messages(room, 'background', 30)
            return {'success': result['success'], 'messages': len((result.get('parsed') or {}).get('messages', []))}
        if name == 'photo':
            data = qt.save_media(room, str(options.out / 'photo'), ('photo', 'bundle'), limit=1)
            files = [path for post in data.get('posts', []) for path in post.get('files', [])]
            return {'saved': len(files), 'on_disk': sum(Path(path).is_file() for path in files)}
        if name == 'file':
            result = delivery.deliver('file', [(room, str(attachment))])
            return {'success': result['success'], 'status': [row['status'] for row in result['results']]}
        if name == 'text':
            result = delivery.deliver('text', [(room, '[MCP 테스트] 창 전환 측정 (' + options.mode + ')')])
            return {'success': result['success'], 'status': [row['status'] for row in result['results']]}
        raise ValueError(name)

    report = dict(mode=options.mode, standin_in_front_at_start=probe['in_front'], own_process_started_standin=True, steps=[])
    spans = []
    try:
        if options.snippet:
            if not qt.find_chat_window(room):
                delivery.resolve(room)
                time.sleep(0.8)
            room_hwnds.update(hwnd for hwnd in [qt.find_chat_window(room)] if hwnd)
            request = REPO / 'dev' / 'private' / 'focus-req.json'
            answer = options.out / 'prims.json'
            request.write_text(json.dumps(dict(room=room, process_id=kakao_pid, standin=probe['hwnd'], text=options.text),
                                          ensure_ascii=False), encoding='utf-8')
            start_position()
            if options.mode == 'lock':
                locker.on.set()
                time.sleep(0.06)
            begin = time.time_ns()
            done = subprocess.run(
                [str(Path(os.environ['SystemRoot'], 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')), '-NoLogo',
                 '-NoProfile', '-Sta', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(REPO / 'dev' / 'ps_run.ps1'),
                 str(request), str(options.snippet), str(answer)],
                env=dict(os.environ, KAKAO_MCP_UIA_SCRIPT=str(REPO / 'src' / 'kakao_mcp' / 'qt_uia.ps1')),
                capture_output=True, timeout=150, creationflags=0x08000000)
            end = time.time_ns()
            locker.on.clear()
            request.unlink(missing_ok=True)
            spans.append(('snippet', begin, end, {'exit': done.returncode}))
            if answer.is_file():
                data = json.loads(rooms.mask(answer.read_text(encoding='utf-8-sig'), names))
                report['snippet_error'] = data.get('error')
                report['prims'] = data.get('data') or {}
        for name in ([] if options.snippet else options.steps.split(',')):
            if name == 'open' and qt.find_chat_window(room):
                qt.close_chat_window(room)
                time.sleep(0.6)
            at_start = start_position()
            if options.behind:
                pusher.on.set()
            if options.mode == 'lock':
                locker.on.set()
                time.sleep(0.06)
            begin = time.time_ns()
            try:
                outcome = do(name)
            except Exception as error:
                outcome = {'error': rooms.mask(str(error), names)[:200]}
            end = time.time_ns()
            locker.on.clear()
            pusher.on.clear()
            outcome['standin_in_front_before'] = at_start
            spans.append((name, begin, end, outcome))
            room_hwnds.update(hwnd for hwnd in [qt.find_chat_window(room)] if hwnd)
            time.sleep(0.7)
    finally:
        locker.quit.set()
        pusher.quit.set()
        (options.out / 'stop').write_text('1')
        try:
            standin.wait(8)
        except subprocess.TimeoutExpired:
            standin.kill()

    record = json.loads((options.out / 'standin.json').read_text())

    def kind(hwnd, is_kakao, cls):
        if hwnd == probe['hwnd']:
            return 'standin'
        if not hwnd:
            return 'none'
        if not is_kakao:
            return 'other'
        if hwnd == main_hwnd:
            return 'kakao:main'
        if hwnd in room_hwnds:
            return 'kakao:room'
        return 'kakao:dialog' if cls == '#32770' else 'kakao:new'

    events = [(at, kind(hwnd, is_kakao, cls)) for at, hwnd, is_kakao, cls in record['front']]
    for name, begin, end, outcome in spans:
        before = [e for e in events if e[0] <= begin]
        current, stamp, held, takes = (before[-1][1] if before else 'unknown'), begin, {}, 0
        inside = [e for e in events if begin < e[0] <= end]
        for at, what in inside + [(end, None)]:
            held[current] = held.get(current, 0) + (at - stamp)
            if what and what.startswith('kakao') and not current.startswith('kakao'):
                takes += 1
            stamp, current = at, what or current
        samples = [s for s in record['samples'] if begin <= s[0] <= end]
        in_front = [s for s in samples if s[1]]
        row = dict(step=name, seconds=round((end - begin) / 1e9, 2), kakao_took_front=takes,
                   timeline_ms=' > '.join(f'{(at - begin) // 1_000_000}:{what}' for at, what in inside),
                   front_ms={key: value // 1_000_000 for key, value in sorted(held.items())},
                   kakao_over_standin_while_it_is_in_front_ms=20 * sum(1 for s in in_front if s[2]),
                   kakao_windows_behind_standin=[min(s[3] for s in in_front), max(s[3] for s in in_front)] if in_front else None,
                   standin_lost_keyboard_while_in_front_ms=20 * sum(1 for s in in_front if not s[4]),
                   alt_key_at_ms=[(at - begin) // 1_000_000 for at in record['alt'] if begin <= at <= end][:4],
                   cursor_moves=sum(1 for at in record['moves'] if begin <= at <= end),
                   lock_released_found_at_ms=[(at - begin) // 1_000_000 for at in locker.lost_at if begin <= at <= end],
                   result=outcome)
        report['steps'].append(row)
    report.update(keys_typed_into_standin=record['keys'],
                  put_behind=dict(done=pusher.pushed, refused=pusher.refused),
                  lock=dict(taken=locker.taken, failed=locker.failed, lost=len(locker.lost_at), how=sorted(locker.how)))
    (options.out / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items() if key not in ('steps', 'prims')}, ensure_ascii=False))
    for row in (report.get('prims') or {}).get('rows', []):
        print(json.dumps(row, ensure_ascii=False))
    if report.get('prims'):
        print('snippet failure:', report['prims'].get('failure'))
    for row in report['steps']:
        print(json.dumps(row, ensure_ascii=False))


if __name__ == '__main__':
    main()
