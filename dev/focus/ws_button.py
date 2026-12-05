"""The button, for real: KakaoTalk goes to the workspace through the button next to the clock, the tools work
there over a real MCP connection, the view is driven, and the button takes KakaoTalk out again.

    python dev/focus/ws_button.py look | in | tools | view | notice | out

One phase per run, so that KakaoTalk can stay on the workspace while something is fixed. Test messages go to
the chat with oneself only ("@SELF" of dev/private). Printed are counts, times and codes; names and texts go
to dev/private/workspace-trial/. The lock code is whatever the user typed into the settings window; this
script never sees it.
"""
import asyncio
import ctypes as C
import json
import os
import struct
import sys
import time
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(1, str(ROOT / 'dev'))
sys.path.insert(2, str(HERE))
import win32con  # noqa: E402
import win32gui  # noqa: E402
import rooms  # noqa: E402
from run import brief, message_stats  # noqa: E402
from ws_real import Front, idle_s  # noqa: E402
from kakao_mcp import desktops, qt_controller, tray, view, workspace  # noqa: E402

PRIVATE = ROOT / 'dev' / 'private' / 'workspace-trial'
NAMES = rooms.aliases()
SELF = (ROOT / 'dev' / 'private' / 'self_room.txt').read_text(encoding='utf-8').strip()


def find(klass, title=None):
    try:
        return win32gui.FindWindow(klass, title)
    except win32gui.error:
        return 0


def wait(look, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = look()
        if found:
            return found
        time.sleep(0.3)
    return look()


def facts():
    spot = workspace.place()
    out = {'screen': spot, 'next_call': workspace.status().get('next_call'), 'held': workspace.held(), 'setting_of_the_window': workspace.wanted({}),
           'lock_code_kept': bool(workspace.lock_code({})), 'button_running': tray.running(),
           'windows_on_users_screen': len(workspace._windows_here()), 'idle_s': idle_s()}
    saved = workspace.state().get('placement')
    if spot == 'workspace':
        health = workspace.backend.call('kakao_health_check', {}, 60)
        out['locked'] = health.get('locked', health.get('code'))
        main = workspace._main(workspace._windows_there())
        out['window_where_the_user_keeps_it'] = bool(main) and desktops.on(workspace.NAME, desktops.placement, main) == saved
        held = workspace.backend.call('__drafts__', {}, 60)
        out['drafts'] = {'open': held.get('open'), 'with_text': len(held.get('rooms') or []), 'unknown': len(held.get('unknown') or [])}
    elif spot == 'normal':
        try:
            out['locked'] = qt_controller.call('health').get('locked')
        except Exception as error:
            out['locked'] = f'error: {type(error).__name__}'
        main = workspace._main(workspace._windows_here())
        out['window_where_the_user_keeps_it'] = bool(main) and desktops.placement(main) == saved
    return out


def press_the_button(want):
    """The menu's first entry, the way the menu sends it. Gives the seconds until KakaoTalk is where it should be."""
    if not tray.running():
        tray.ensure()
    button = wait(lambda: find(tray.WINDOW_CLASS), 15)
    if not button:
        raise SystemExit('the button did not start')
    began = time.monotonic()
    win32gui.PostMessage(button, win32con.WM_COMMAND, tray.HIDE_SHOW, 0)
    time.sleep(2)
    arrived = wait(lambda: workspace.place() == want, 120)
    seconds = round(time.monotonic() - began, 1)
    time.sleep(8 if arrived else 0)        # the lock screen and the window's place come after the windows
    return {'arrived': bool(arrived), 'seconds_until_there': seconds}


def png(path, width, height):
    rows = b''.join(b'\x00' + b''.join(bytes((x * 255 // width, y * 255 // height, 120)) for x in range(width))
                    for y in range(height))

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))

    Path(path).write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
                           + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))


async def tools(front, only_connect=False):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    stamp = time.strftime('%H%M%S')
    out = PRIVATE / f'tools-{stamp}'
    out.mkdir(parents=True, exist_ok=True)
    note_file, picture_file = out / f'시험 {stamp}.txt', out / f'시험 {stamp}.png'
    note_file.write_text(f'작업 공간 단추 시험 {stamp}\n', encoding='utf-8')
    png(picture_file, 96, 64)
    code = 'import sys; sys.path.insert(0, sys.argv.pop(1)); from kakao_mcp.server import main; main()'
    env = {key: value for key, value in os.environ.items() if key not in ('PYTHONPATH', 'KAKAOTALKUI_LOCK_PIN', 'KAKAOTALKUI_SCREEN')}
    rows, failures = [], 0
    server = StdioServerParameters(command=sys.executable, args=['-X', 'utf8', '-B', '-c', code, str(ROOT / 'src')], env=env)
    async with stdio_client(server) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            listed = (await session.list_tools()).tools
            print(f'tools listed: {len(listed)}')

            async def call(name, note='', expect_error=False, **arguments):
                nonlocal failures
                front.phase = name
                begin = time.perf_counter()
                result = await session.call_tool(name, rooms.substitute(arguments, NAMES))
                seconds = time.perf_counter() - begin
                data = result.structuredContent or json.loads(result.content[0].text)
                (out / f'{len(rows) + 1:02d}-{name}.json').write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
                failed = bool(result.isError) or 'error' in data
                ok = failed == expect_error
                failures += not ok
                rows.append((name, round(seconds, 2), ok))
                shown = brief(data)
                if isinstance(data.get('messages'), list):
                    shown['messages'] = message_stats(data['messages'])
                for key in ('posts', 'files', 'images', 'paths', 'participants', 'links', 'results', 'chats', 'friends', 'events', 'rooms', 'checks'):
                    if isinstance(data.get(key), list):
                        shown[key] = len(data[key])
                if name.startswith('kakao_send'):
                    shown['results'] = [[row.get('status'), row.get('confirmation')] for row in data.get('results', []) if isinstance(row, dict)]
                for key in ('output_dir', 'path', 'message'):
                    shown.pop(key, None)
                print(f"{'ok  ' if ok else 'FAIL'} {seconds:6.2f}s {name} {note} -> {json.dumps(shown, ensure_ascii=False, default=str)[:330]}")
                return data

            await call('kakao_health_check')
            await call('kakao_workspace', action='status')
            if only_connect:
                return failures
            await call('kakao_list_chats', max_chats=10)
            await call('kakao_search', query='@SELF')
            await call('kakao_open_room', room_name='@SELF')
            text = f'작업 공간 단추 시험 {stamp} 가나다 abc\n둘째 줄'
            await call('kakao_send_message', room_name='@SELF', message=text)
            await call('kakao_send_file', room_name='@SELF', file_paths=[str(note_file)])
            await call('kakao_send_image', room_name='@SELF', image_paths=[str(picture_file)])
            read = await call('kakao_read_messages', room_name='@SELF', max_messages=8)
            print('   the sent text is among the last read:', text in json.dumps(read.get('messages', [])[-4:], ensure_ascii=False).replace('\\n', '\n'))
            await call('kakao_download_images', room_name='@SELF', max_images=1, output_dir=str(out / 'photos'))
            await call('kakao_download_files', room_name='@SELF', max_files=1, output_dir=str(out / 'files'))
            await call('kakao_save_messages', room_name='@SELF', max_messages=10, output_dir=str(out / 'messages'))
            await call('kakao_extract_links', room_name='@SELF', max_messages=10)
            await call('kakao_list_participants', room_name='@SELF')
            await call('kakao_self_check', room_name='@SELF')
            await call('kakao_start_monitor', room_name='@SELF', keywords=['단추감시'], poll_interval_sec=2)
            await call('kakao_send_message', 'for the monitor', room_name='@SELF', message=f'단추감시 {stamp}')
            events = await call('kakao_get_monitor_events', wait_sec=10, room_name='@SELF')
            print('   the monitor saw it:', bool(events.get('events')))
            await call('kakao_stop_monitor', room_name='@SELF')
            await call('kakao_send_bulk', room_names=['@SELF'], message=f'묶음 시험 {stamp}')
            await call('kakao_read_messages', 'needs real keys: expected to fail there', expect_error=True,
                       room_name='@SELF', read_mode='complete')
            await call('kakao_list_open_rooms')
            await call('kakao_close_room', room_name='@SELF')
            await call('kakao_list_friends', max_friends=5)
            await call('kakao_health_check')
    saved = sorted(path.suffix for path in out.rglob('*') if path.is_file() and path.parent != out)
    print(json.dumps({'calls': len(rows), 'failures': failures, 'slowest': sorted(rows, key=lambda row: -row[1])[:4],
                      'files_saved_by_kakaotalk': saved}, ensure_ascii=False))
    return failures


def frames_there():
    """KakaoTalk's windows on the workspace the way the view lists them (front first): [(hwnd, title, box)]."""
    pids = {pid for pid, _, _ in workspace._windows_there()}

    def census():
        rows = []

        def each(hwnd, _):
            if win32gui.IsWindowVisible(hwnd) and not win32gui.IsIconic(hwnd):
                import win32process
                if win32process.GetWindowThreadProcessId(hwnd)[1] in pids:
                    box, kind = win32gui.GetWindowRect(hwnd), win32gui.GetClassName(hwnd)
                    if box[2] - box[0] >= 160 and box[3] - box[1] >= 100 and not any(part in kind for part in view.SMALL):
                        rows.append((hwnd, win32gui.GetWindowText(hwnd), box))
            return True
        win32gui.EnumWindows(each, 0)
        return rows
    return desktops.on(workspace.NAME, census)


def colours(hwnd):
    box = view.W.RECT()
    view.GetClientRect(hwnd, C.byref(box))
    width, height = box.right, box.bottom
    screen = view.GetDC(None)
    memory = view.CreateCompatibleDC(screen)
    header = view.BITMAPINFOHEADER(C.sizeof(view.BITMAPINFOHEADER), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
    bits = C.c_void_p()
    bitmap = view.CreateDIBSection(memory, C.byref(header), 0, C.byref(bits), None, 0)
    old = view.SelectObject(memory, bitmap)
    ok = bool(view.PrintWindow(hwnd, memory, 3))
    view.GdiFlush()
    data = C.string_at(bits, width * height * 4)
    view.SelectObject(memory, old)
    view.DeleteObject(bitmap)
    view.DeleteDC(memory)
    view.ReleaseDC(None, screen)
    step = max(4, (len(data) // 4 // 5000) * 4)
    return {'printed': ok, 'client': [width, height], 'colours': len({data[at:at + 3] for at in range(0, len(data), step)})}


def drive_the_view():
    """Open the chat with oneself there, look at it through the view, type into its message box and take the
    text out again. Nothing is sent."""
    view.u.SetProcessDpiAwarenessContext(C.c_void_p(-4))
    report = {}
    opened = workspace.forward('kakao_open_room', {'room_name': SELF})
    report['room_opened'] = 'error' not in opened
    button = find(tray.WINDOW_CLASS)
    win32gui.PostMessage(button, win32con.WM_COMMAND, tray.VIEW, 0)        # the menu's "look inside"
    window = wait(lambda: find(view.CLASS), 20)
    report['view_window'] = bool(window)
    if not window:
        return report
    time.sleep(2.5)
    report['first_picture'] = colours(window)
    frames = frames_there()
    index = next((at for at, row in enumerate(frames) if row[1] == SELF), None)
    report['windows_listed'] = len(frames)
    report['room_is_listed'] = index is not None
    if index is None:
        return report
    client = win32gui.GetClientRect(window)[2]
    strip, tabs, _ = view.layout(client, len(frames), view.u.GetDpiForWindow(window) or 96)

    def post(message, wparam, lparam):
        win32gui.PostMessage(window, message, wparam, lparam)

    def click(x, y):
        where = (y << 16) | x
        post(0x0200, 0, where)
        post(0x0201, 1, where)
        post(0x0202, 0, where)
        time.sleep(0.5)

    click((tabs[index][0] + tabs[index][2]) // 2, strip // 2)   # the room's tab in the strip
    time.sleep(1.5)
    room = frames[index][2]
    width, height = room[2] - room[0], room[3] - room[1]
    shown = win32gui.GetClientRect(window)
    report['view_took_the_rooms_size'] = [shown[2], shown[3] - strip] == [width, height]
    report['room_picture'] = colours(window)
    click(width // 2, strip + height - 70)                       # inside the message box
    text = '보기 창 시험 abc'
    data = text.encode('utf-16-le')
    for at in range(0, len(data), 2):
        post(0x0102, data[at] | (data[at + 1] << 8), 1)
    time.sleep(1.2)
    held = workspace.forward('__drafts__', {})
    report['typed_text_is_in_the_rooms_box'] = SELF in (held.get('rooms') or [])
    for _ in range(len(text) + 3):
        post(0x0100, 0x08, 0x000E0001)
        post(0x0101, 0x08, 0xC00E0001)
    time.sleep(1.2)
    held = workspace.forward('__drafts__', {})
    report['backspace_emptied_the_box'] = SELF not in (held.get('rooms') or []) and SELF not in (held.get('unknown') or [])
    read = workspace.forward('kakao_read_messages', {'room_name': SELF, 'max_messages': 3})
    report['nothing_was_sent'] = text not in json.dumps(read, ensure_ascii=False)
    report['view_is_this_tall_px'] = shown[3]
    win32gui.PostMessage(window, win32con.WM_CLOSE, 0, 0)
    time.sleep(1)
    report['view_closed'] = not find(view.CLASS)
    workspace.forward('kakao_close_room', {'room_name': SELF})
    return report


def notice():
    """What the button reads there for its notices, and one notice on the screen (with a made-up room name)."""
    seen = workspace.backend.call('__unread__', {}, 60)
    report = {'chat_list_shown': seen.get('shown'), 'rows_in_view': len(seen.get('rows') or []),
              'rows_with_unread': sum(1 for row in seen.get('rows') or [] if row.get('unread')),
              'unread_in_view': sum(row.get('unread') or 0 for row in seen.get('rows') or []), 'error': seen.get('code')}
    began = time.perf_counter()
    workspace.backend.call('__unread__', {}, 60)
    report['second_look_s'] = round(time.perf_counter() - began, 2)
    tray.WINDOW_CLASS = 'KakaoTalkUiMcpTrayTrial'        # a second icon of this script's own, drawn by the button's code
    tray.Tray.watch = lambda self: None
    sample = tray.Tray()
    sample.pending = tray.notice({'rooms': ['알림 시험'], 'messages': 1}, True)
    sample.on_news(0, 0, 0, 0)
    until = time.monotonic() + 7
    while time.monotonic() < until:
        win32gui.PumpWaitingMessages()
        time.sleep(0.05)
    win32gui.DestroyWindow(sample.hwnd)
    report['notice_asked_of_windows'] = True
    return report


def main():
    verb = sys.argv[1]
    PRIVATE.mkdir(parents=True, exist_ok=True)
    if verb == 'look':
        found = facts()
        if found['screen'] == 'normal':        # read only: what the button would read for its notices
            seen = qt_controller.call('unread', select=False)
            found['unread'] = {'shown': seen.get('shown'), 'rows': len(seen.get('rows') or []),
                               'with_unread': sum(1 for row in seen.get('rows') or [] if row.get('unread')),
                               'titles_are_text': all(isinstance(row.get('title'), str) and row['title'] for row in seen.get('rows') or [])}
        print(json.dumps(found, ensure_ascii=False))
        workspace.backend.close()
        return
    front = Front()
    front.phase = verb
    front.start()
    report = {'verb': verb, 'at': time.strftime('%H:%M:%S'), 'idle_s_at_start': idle_s()}
    try:
        if verb == 'in':
            report['move'] = press_the_button('workspace')
        elif verb == 'out':
            report['move'] = press_the_button('normal')
        elif verb in ('tools', 'connect'):
            report['failures'] = asyncio.run(tools(front, verb == 'connect'))
        elif verb == 'view':
            report['view'] = drive_the_view()
        elif verb == 'notice':
            report['notice'] = notice()
        report['now'] = facts()
    finally:
        front.done = True
        front.join()
        workspace.backend.close()
    report['kakaotalk_in_front_on_users_screen'] = front.summary()
    print(json.dumps(report, ensure_ascii=False))
    with open(PRIVATE / 'button-report.jsonl', 'a', encoding='utf-8') as log:
        log.write(json.dumps(report, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
