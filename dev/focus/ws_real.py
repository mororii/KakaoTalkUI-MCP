"""One real run of the workspace: KakaoTalk moves there, the tools work there, its picture is taken, it comes back.

    python dev/focus/ws_real.py [--no-ask]

KakaoTalk exits and starts twice. A test message goes to the chat with oneself only ("@SELF" of dev/private).
Printed are counts, times and codes; names and texts go to dev/private/workspace-trial/. Whatever happens,
KakaoTalk is brought back to the user's screen at the end.
"""
import asyncio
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
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(1, str(ROOT / 'dev'))
import rooms  # noqa: E402
import ws_trace  # noqa: E402
from kakao_mcp import desktops, server, workspace  # noqa: E402

PRIVATE = ROOT / 'dev' / 'private' / 'workspace-trial'
TRACE = PRIVATE / 'trace.txt'
u = ctypes.windll.user32
u.GetForegroundWindow.restype = wintypes.HWND


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.UINT), ('dwTime', wintypes.DWORD)]


def idle_s():
    info = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    u.GetLastInputInfo(ctypes.byref(info))
    return round((ctypes.windll.kernel32.GetTickCount() - info.dwTime) / 1000)


class Front(threading.Thread):
    """Looks only: how often and how long a KakaoTalk window was the front window on the user's screen."""

    def __init__(self):
        super().__init__(daemon=True)
        self.phase, self.done, self.images, self.spans = 'before', False, {}, {}

    def is_kakao(self, hwnd):
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value not in self.images:
            self.images[pid.value] = Path(desktops.image_path(pid.value)).name.lower()
        return self.images[pid.value] in ('kakaotalk.exe', 'kakaotalkui.exe')

    def run(self):
        last, since = False, 0.0
        while not self.done:
            now, hwnd = time.perf_counter(), u.GetForegroundWindow()
            kakao = bool(hwnd) and self.is_kakao(hwnd)
            if kakao and not last:
                since = now
            if last and not kakao:
                self.spans.setdefault(self.phase, []).append(round((now - since) * 1000))
            last = kakao
            time.sleep(0.01)
        if last:
            self.spans.setdefault(self.phase, []).append(round((time.perf_counter() - since) * 1000))

    def summary(self):
        return {phase: {'times': len(spans), 'ms': sum(spans), 'longest_ms': max(spans)} for phase, spans in self.spans.items()}


def call(tool, **arguments):
    """Through the server, the way an AI tool calls it. Gives (seconds, answer)."""
    began = time.perf_counter()
    reply = asyncio.run(server.app.call_tool(tool, rooms.substitute(arguments)))
    seconds = round(time.perf_counter() - began, 2)
    text = reply.content[0].text if hasattr(reply, 'content') else reply[0].text
    answer = json.loads(text)
    count = len(list(PRIVATE.glob('*.json'))) + 1
    (PRIVATE / f'{count:02d}-{tool}.json').write_text(json.dumps(answer, ensure_ascii=False, indent=1), encoding='utf-8')
    return seconds, answer


def brief(answer):
    out = {key: answer[key] for key in ('status', 'code', 'screen', 'locked', 'running', 'seconds', 'read_method', 'confirmation',
                                        'window_restored') if key in answer}
    if isinstance(answer.get('results'), list):
        out['results'] = [[row.get('status'), row.get('confirmation')] for row in answer['results'] if isinstance(row, dict)]
    for key in ('messages', 'chats', 'rooms'):
        if isinstance(answer.get(key), list):
            out[key] = len(answer[key])
    if 'error' in answer:
        out['error'] = rooms.mask(str(answer['error']))[:200]
    return out


def ask_code():
    """The lock code from the user, typed into a small window. Kept in this process's environment only."""
    asked = subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(HERE / 'ws_ask_code.ps1')],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
    if asked.returncode != 0:
        raise SystemExit('cancelled: nothing was started')
    code = asked.stdout.strip()
    if code and not workspace.lock_code({'KAKAOTALKUI_LOCK_PIN': code}):
        raise SystemExit('the lock code must be 4 to 8 digits: nothing was started')
    if code:
        os.environ['KAKAOTALKUI_LOCK_PIN'] = code
    return bool(code)


def picture(seconds=6):
    """What the viewer gets from KakaoTalk on the workspace. The viewer itself runs on a desktop nobody sees."""
    state, log = PRIVATE / 'view.json', PRIVATE / 'view-windows.jsonl'
    for path in (state, log):
        path.unlink(missing_ok=True)
    image = Path(workspace.state().get('exe') or 'KakaoTalkUI.exe').name
    desktops.make('KakaoTalkUiMcpTestB')
    viewer = desktops.start([sys.executable, '-X', 'utf8', '-B', str(HERE / 'ws_view.py'), '--desktop', workspace.NAME,
                             '--image', image, '--quiet', '--seconds', str(seconds), '--state', str(state), '--log', str(log)],
                            desktop='KakaoTalkUiMcpTestB',
                            environment={key: value for key, value in os.environ.items() if key != 'KAKAOTALKUI_LOCK_PIN'})
    viewer.wait(seconds + 20)
    alive = viewer.poll() is None
    if alive:
        viewer.kill()
    viewer.close()
    try:
        seen = json.loads(state.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        return {'error': f'no state from the viewer: {error}', 'viewer_had_to_be_stopped': alive}
    return {key: seen.get(key) for key in ('size', 'colours', 'frames', 'layers', 'captures', 'changed', 'capture_ms', 'error')}


def traced_helper():
    """The helper on the workspace, started so that its worker writes its waits down (see ws_trace)."""
    desktops.make(workspace.NAME)
    code = ('import sys; sys.path[:0] = [sys.argv[1], sys.argv[2]]; import ws_trace; ws_trace.install(sys.argv[3]); '
            'from kakao_mcp import workspace_backend; workspace_backend.main()')
    return desktops.start([sys.executable, '-X', 'utf8', '-c', code, str(ROOT / 'src'), str(HERE), str(TRACE)],
                          desktop=workspace.NAME, pipes=True, environment=dict(os.environ, **{workspace.BACKEND: '1'}))


def windows_there(self_name):
    """KakaoTalk's windows on the workspace: which, where, and whether one is the front window there."""
    def look():
        found, front = [], u.GetForegroundWindow()
        for _, hwnd, title in workspace._windows_here():
            box = wintypes.RECT()
            if u.IsWindowVisible(hwnd) and u.GetWindowRect(hwnd, ctypes.byref(box)) and box.right - box.left > 50:
                kind = 'main' if title in workspace.MAIN_TITLES else 'room' if title == self_name else 'other'
                found.append([kind, [box.left, box.top, box.right, box.bottom], hwnd == front, hwnd])
        return found[:6], bool(front)
    return desktops.on(workspace.NAME, look)


def main():
    ctypes.windll.winmm.timeBeginPeriod(1)
    PRIVATE.mkdir(parents=True, exist_ok=True)
    for old in list(PRIVATE.glob('*.json')) + [TRACE]:
        old.unlink(missing_ok=True)
    if '@SELF' == rooms.substitute('@SELF'):
        raise SystemExit('dev/private has no name for @SELF: nothing was started')
    here = '--here' in sys.argv           # the same rounds on the user's screen, nothing moved: for comparing times
    report = {'started': time.strftime('%H:%M:%S'), 'idle_s_at_start': idle_s(), 'where': 'users screen' if here else 'workspace'}
    if workspace.place() != 'normal':
        raise SystemExit(f'KakaoTalk must be on the user\'s screen to start, it is: {workspace.place()}')
    if not here:
        report['lock_code_given'] = ask_code() if '--no-ask' not in sys.argv else bool(workspace.lock_code())
    if here:
        ws_trace.install(TRACE)
    else:
        workspace.backend.start = traced_helper
    self_name = rooms.substitute('@SELF')
    before = desktops.placement(workspace._main(workspace._windows_here()))
    front = Front()
    front.start()
    stamp = time.strftime('%H%M%S')
    steps = report.setdefault('steps', [])

    def step(tool, **arguments):
        began = int(time.time() * 1000)
        seconds, answer = call(tool, **arguments)
        row = [front.phase, tool, seconds, brief(answer)]
        if tool in ('kakao_open_room', 'kakao_send_message', 'kakao_read_messages'):
            row.append(ws_trace.summary(TRACE, began, int(time.time() * 1000)))
        steps.append(row)
        return answer

    try:
        if not here:
            # 1. In: by the setting (the first call moves KakaoTalk), or by asking when the user took it out before.
            os.environ['KAKAOTALKUI_SCREEN'] = 'hidden'
            front.phase = 'move in'
            if workspace.state().get('out'):
                moved = step('kakao_workspace', action='hide')
                report['hide_answer'] = {key: moved.get(key) for key in ('screen', 'locked', 'window_restored', 'seconds', 'code')}
            first = step('kakao_health_check')
            report['on_workspace_after_first_call'] = workspace.place() == 'workspace'
            report['windows_on_users_screen'] = len(workspace._windows_here())
            if not report['on_workspace_after_first_call']:
                return report
            state = workspace.state()
            report['remembered'] = {'out': state.get('out'), 'exe': Path(state.get('exe', '')).name, 'placement': state.get('placement') == before}
        # 2. The tools. Two rounds: the first one after a start is the slow one.
        def one_round(number, name):
            front.phase = name
            text = f'작업 공간 시험 {stamp}-{number} 가나다 abc'
            if number == 3:
                # The same on the main monitor: KakaoTalk was put back where the user keeps it, on another one.
                main_there = workspace._main(workspace._windows_there())
                desktops.on(workspace.NAME, desktops.place_window, main_there, {'show': 1, 'box': [200, 100, 714, 908]})
                time.sleep(1)
            step('kakao_list_chats', max_chats=5)
            step('kakao_open_room', room_name='@SELF')
            if not here:
                found, any_front = windows_there(self_name)
                if number == 3:
                    for kind, _, _, hwnd in found:
                        if kind == 'room':
                            desktops.on(workspace.NAME, desktops.place_window, hwnd, {'show': 1, 'box': [760, 100, 1260, 900]})
                    time.sleep(1)
                    found, any_front = windows_there(self_name)
                report[f'round_{number}_windows'] = {'windows': [row[:3] for row in found], 'a_front_window_there': any_front}
            sent = step('kakao_send_message', room_name='@SELF', message=text)
            read = step('kakao_read_messages', room_name='@SELF', max_messages=5)
            last = (read.get('messages') or [{}])[-1]
            report[f'round_{number}_sent_text_is_last_read'] = text in json.dumps(last, ensure_ascii=False)
            report[f'round_{number}_send'] = sent.get('success')
            step('kakao_list_open_rooms')
            if number == 2 and not here:
                held = workspace.forward('__drafts__', {})
                report['drafts_there'] = {'open': held.get('open'), 'with_text': len(held.get('rooms') or []), 'unknown': len(held.get('unknown') or []), 'error': held.get('error')}
                chats = step('kakao_list_chats', max_chats=3)
                report['chat_list_shows_the_new_text'] = text in json.dumps(chats, ensure_ascii=False)
                front.phase = 'picture'
                report['picture_with_a_room_open'] = picture()
            step('kakao_close_room', room_name='@SELF')

        def save():
            report['kakaotalk_in_front_on_users_screen'] = front.summary()
            (PRIVATE / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')

        for number in ((1, 2) if here else (1, 2, 3)):
            one_round(number, f'round {number}')
        if '--stay' in sys.argv and not here:
            # KakaoTalk stays on the workspace for more rounds on request ("round" in the command file; a changed
            # worker script is taken up by itself, "helper" starts the helper again for changed Python). "out",
            # or ten minutes without a command, goes on to bring KakaoTalk back.
            number, command = 3, PRIVATE / 'command.txt'
            command.unlink(missing_ok=True)
            save()
            idle_until = time.monotonic() + 600
            while time.monotonic() < idle_until:
                if not command.exists():
                    time.sleep(0.5)
                    continue
                word = command.read_text(encoding='utf-8').strip()
                command.unlink()
                if word == 'out':
                    break
                if word == 'helper':
                    workspace.backend.close()
                if word in ('round', 'helper'):
                    number += 1
                    one_round(number, f'again {number}')
                    report['last_round'] = number
                    save()
                idle_until = time.monotonic() + 600
        if here:
            return report
        front.phase = 'status'
        report['status_there'] = brief(step('kakao_workspace', action='status'))
        report['first_call'] = brief(first)
        # 3. Out again, the way "카카오톡 꺼내줘" does it.
        front.phase = 'move out'
        shown = step('kakao_workspace', action='show')
        report['show_answer'] = {key: shown.get(key) for key in ('screen', 'locked', 'window_restored', 'seconds', 'code')}
        report['show_lock_failure'] = (shown.get('lock') or {}).get('code')
        report['back_on_users_screen'] = workspace.place() == 'normal'
        main_window = workspace._main(workspace._windows_here())
        report['window_where_it_was'] = bool(main_window) and desktops.placement(main_window) == before
        front.phase = 'after'
        os.environ['KAKAOTALKUI_SCREEN'] = 'normal'
        time.sleep(3)
        report['health_after'] = brief(step('kakao_health_check'))
        return report
    finally:
        if workspace.place() == 'workspace':        # whatever went wrong, the user gets KakaoTalk back
            try:
                workspace.show(discard_drafts=True)
                report['brought_back_at_the_end'] = workspace.place()
            except Exception as error:
                report['COULD_NOT_BRING_BACK'] = str(error)
        workspace.backend.close()
        front.done = True
        front.join()
        report['kakaotalk_in_front_on_users_screen'] = front.summary()
        report['ended'] = time.strftime('%H:%M:%S')
        (PRIVATE / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
        print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
