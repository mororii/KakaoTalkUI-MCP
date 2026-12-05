"""What Claude Code met at 19:19: KakaoTalk is hidden with the tool and the next calls come three seconds later, over the
same connection, to the INSTALLED server. While that runs, KakaoTalk's windows on both desktops are written down four
times a second (shown or hidden, size; no titles). Nothing is sent. At the end KakaoTalk is taken out again.

    python after_hide.py <install folder> <repo root> [dry]

dry: KakaoTalk is not moved. One call, and the windows as they are now.
Printed: one line per step (seconds, codes, masked error text), and each change of the windows.
"""
import asyncio
import ctypes as C
import json
import subprocess
import sys
import threading
import time
from ctypes import wintypes as W
from pathlib import Path

APP, ROOT = Path(sys.argv[1]), Path(sys.argv[2])
MODE = sys.argv[3] if len(sys.argv) > 3 else ''
DRY = MODE == 'dry'
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'dev' / 'focus'))
sys.path.insert(0, str(ROOT / 'dev'))
import ws_final as f  # noqa: E402,F401  (changes sys.argv)
from ws_final import ENV, b, installed  # noqa: E402
import rooms  # noqa: E402
from kakao_mcp import desktops, qt_controller, workspace  # noqa: E402

u = C.WinDLL('user32')
u.IsWindowVisible.argtypes = u.IsIconic.argtypes = [W.HWND]
u.GetWindowRect.argtypes = [W.HWND, C.POINTER(W.RECT)]
MAIN = {'카카오톡', 'KakaoTalk'}
SELF = rooms.substitute('@SELF')
BEGAN = time.monotonic()
lines, stop = [], threading.Event()


def say(step, **facts):
    print(time.strftime('%H:%M:%S'), f'+{time.monotonic() - BEGAN:5.1f}s', step, json.dumps(facts, ensure_ascii=False), flush=True)


def census():
    """KakaoTalk's top-level windows on the desktop of this thread, hidden ones too: a short text, and the pids."""
    kinds, pids = {}, set()
    for pid, hwnd, title in qt_controller._qt_windows():
        box = W.RECT()
        u.GetWindowRect(hwnd, C.byref(box))
        size = f'{box.right - box.left}x{box.bottom - box.top}'
        state = 'min' if u.IsIconic(hwnd) else 'shown' if u.IsWindowVisible(hwnd) else 'hidden'
        key = f"{'MAIN' if title in MAIN else 'other'}:{state}" + (f':{size}' if title in MAIN or state != 'hidden' else '')
        kinds[key] = kinds.get(key, 0) + 1
        pids.add(pid)
    return ' '.join(f'{key}×{count}' if count > 1 else key for key, count in sorted(kinds.items())) or '-', sorted(pids)


def there():
    if not desktops.exists(workspace.NAME):
        return '-', []
    try:
        return desktops.on(workspace.NAME, census)
    except Exception as error:
        return f'({type(error).__name__})', []


def watch():
    last = None
    while not stop.is_set():
        now = (census()[0], there()[0])
        if now != last:
            last = now
            say('  windows', users_screen=now[0], workspace=now[1])
        stop.wait(0.25)


def uia(where, pid=None):
    """UI Automation's list of KakaoTalk's top-level windows, asked on that desktop."""
    if pid is None:
        text, pids = census() if where == 'here' else there()
        if len(pids) != 1:
            return [f'{len(pids)} KakaoTalk programs there']
        pid = pids[0]
    command = ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(HERE / 'uia_children.ps1'), str(pid)]
    if where == 'here':
        done = subprocess.run(command, capture_output=True, timeout=60, creationflags=0x08000000)
        out = done.stdout
    else:
        started = desktops.start(command, desktop=workspace.NAME, pipes=True)
        started.stdin.close()
        out = started.stdout.read()
        started.wait(30)
        started.close()
    return [line.strip() for line in out.decode('utf-8', 'replace').splitlines() if line.startswith('uia')]


def told(data, *more):
    keys = ('_seconds', '_failed', 'code', 'screen', 'next_call', 'view', 'unlocked', 'locked', 'window_restored', 'seconds', 'running', 'success', *more)
    facts = {key: data[key] for key in keys if key in data}
    for key in ('error', 'lock_check_error'):
        if data.get(key):
            facts[key] = rooms.mask(str(data[key]))[:150]
    for key in ('chats', 'messages'):
        if isinstance(data.get(key), list):
            facts[f'{key}_count'] = len(data[key])
    return facts


def uia_watch(where, seconds):
    """UI Automation's list, asked five times a second on that desktop for that long; each change is printed."""
    command = ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(HERE / 'uia_watch.ps1'), str(seconds)]
    if where == 'here':
        started = subprocess.Popen(command, stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, creationflags=0x08000000)
    else:
        desktops.make(workspace.NAME)
        started = desktops.start(command, desktop=workspace.NAME, pipes=True)
        started.stdin.close()

    def read():
        for line in started.stdout:
            text = line.decode('utf-8', 'replace').strip()
            if ' uia ' in text:
                say(f'  uia {where}', at=text.split(' uia ', 1)[0], windows=text.split(' uia ', 1)[1])
    threading.Thread(target=read, daemon=True).start()
    return started


async def tray_trial(call):
    """On the user's screen: the main window is closed as its X closes it (KakaoTalk goes on running next to the
    clock). What do the tools say then, and does starting KakaoTalk's program again bring the window back?"""
    u.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
    u.ShowWindow.argtypes = [W.HWND, C.c_int]
    mains = [(pid, hwnd) for pid, hwnd, title in qt_controller._qt_windows() if title in MAIN]
    if len(mains) != 1:
        say('tray trial not started', main_windows=len(mains))
        return
    pid, hwnd = mains[0]
    exe = desktops.image_path(pid)
    uia_watch('here', 28)
    await asyncio.sleep(2.5)
    say('1 the main window is closed like its X does', posted=bool(u.PostMessageW(hwnd, 0x0010, 0, 0)))
    await asyncio.sleep(1.5)
    say('  windows', users_screen=census()[0])
    say('  FAILED health' if (answer := await call('kakao_health_check')).get('lock_check_error') or answer['_failed'] else '  ok health', **told(answer))
    answer = await call('kakao_list_chats', max_chats=3)
    say(('  FAILED ' if answer['_failed'] else '  ok ') + 'kakao_list_chats', **told(answer))
    say('2 KakaoTalk is started again, as a person does to get the window back', program=Path(exe).name)
    workspace._start_here(exe)
    for _ in range(12):
        await asyncio.sleep(0.5)
        if 'MAIN:shown' in census()[0]:
            break
    text, pids = census()
    say('  windows', users_screen=text, programs=len(pids), the_same_program=pids == [pid])
    if 'MAIN:shown' not in text:
        say('  still closed: shown by its handle', shown=bool(u.ShowWindow(hwnd, 4)))
        await asyncio.sleep(1)
        say('  windows', users_screen=census()[0])
    answer = await call('kakao_health_check')
    say(('  FAILED ' if answer['_failed'] or answer.get('lock_check_error') else '  ok ') + 'health', **told(answer))
    answer = await call('kakao_list_chats', max_chats=3)
    say(('  FAILED ' if answer['_failed'] else '  ok ') + 'kakao_list_chats', **told(answer))
    await asyncio.sleep(3)


async def main():
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    before = b.facts()
    say('before', **{key: before.get(key) for key in ('screen', 'next_call', 'locked', 'button_running', 'window_where_the_user_keeps_it')})
    say('windows now', users_screen=census()[0], workspace=there()[0])
    for line in uia('here'):
        say('  on the users screen', line=line)
    command = installed(APP)
    async with stdio_client(StdioServerParameters(command=command[0], args=command[1:], env=ENV)) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()

            async def call(name, **arguments):
                began = time.perf_counter()
                result = await session.call_tool(name, arguments)
                try:
                    data = result.structuredContent or json.loads(result.content[0].text)
                except (ValueError, IndexError):
                    data = {'error': result.content[0].text if result.content else 'no content'}
                data['_failed'] = bool(result.isError) or 'error' in data or data.get('success') is False
                data['_seconds'] = round(time.perf_counter() - began, 1)
                return data

            say('health', **told(await call('kakao_health_check')))
            if DRY or before.get('screen') != 'normal' or before.get('locked'):
                if desktops.exists(workspace.NAME):         # the same question asked over there (nothing of KakaoTalk is there now)
                    for line in await asyncio.to_thread(uia, 'there', census()[1][0]):
                        say('  asked on the workspace', line=line)
                say('not moved (dry, or KakaoTalk is not on the screen, or is locked)')
                return
            if MODE == 'tray':
                await tray_trial(call)
                return
            threading.Thread(target=watch, daemon=True).start()
            uia_watch('there', 75)
            say('read on the users screen', **told(await call('kakao_read_messages', room_name=SELF, max_messages=3)))
            hidden = await call('kakao_workspace', action='hide')
            say('HIDE', **told(hidden))
            if hidden.get('screen') == 'workspace':
                await asyncio.sleep(3)
                failed = 0
                for name, arguments in (('kakao_health_check', {}), ('kakao_list_chats', {'max_chats': 5}),
                                        ('kakao_read_messages', {'room_name': SELF, 'max_messages': 2}),
                                        *((('kakao_health_check', {}),) * 5)):
                    answer = await call(name, **arguments)
                    bad = answer['_failed'] or bool(answer.get('lock_check_error'))
                    say(('FAILED ' if bad else 'ok ') + name, **told(answer))
                    if bad and not failed:
                        say('  at the first failure', workspace=there()[0])
                        for line in await asyncio.to_thread(uia, 'there'):
                            say('  on the workspace', line=line)
                    failed += bad
                    await asyncio.sleep(2)
                for line in await asyncio.to_thread(uia, 'there'):
                    say('  on the workspace at the end', line=line)
                say('calls that failed after the hide', count=failed)
            say('SHOW', **told(await call('kakao_workspace', action='show')))
    stop.set()
    time.sleep(1)
    after = b.facts()
    say('after', **{key: after.get(key) for key in ('screen', 'next_call', 'locked', 'button_running', 'window_where_the_user_keeps_it')})


asyncio.run(main())
