"""The installed program, for real: everything the user touches is started from the install folder.

    python dev/focus/ws_final.py --app "<install folder>" --pics <folder> in | tools | view | menu | notice | out

in      the shortcut's command (--workspace hide) with no button running: KakaoTalk goes to the workspace and
        the button appears by itself
tools   the installed server over a real MCP connection, on the workspace
view    opened the way a click on a notice opens it; a room is chosen, text is typed into its message box and
        taken out again (nothing is sent)
menu    the button's menu, opened the way a right click opens it, and closed again
notice  what the button reads for its notices, and one notice on the screen (a made-up room name)
out     while a tool call is at work (the friend list, about half a minute) the view's "take out" is pressed:
        the call finishes first, then KakaoTalk comes back

Test messages go to the chat with oneself only. Printed are counts, times and codes.
"""
import argparse
import asyncio
import ctypes as C
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.argv, ARGUMENTS = sys.argv[:1] + ['look'], sys.argv[1:]
import win32con  # noqa: E402
import win32gui  # noqa: E402
import win32process  # noqa: E402
import ws_button as b  # noqa: E402
from ws_button import ROOT, SELF, NAMES, PRIVATE, find, wait, facts, colours, frames_there  # noqa: E402
from kakao_mcp import desktops, dialogs, tray, view, workspace  # noqa: E402

ENV = {key: value for key, value in os.environ.items()
       if key not in ('PYTHONPATH', 'PYTHONHOME', 'KAKAOTALKUI_LOCK_PIN', 'KAKAOTALKUI_SCREEN', 'KAKAO_TRACE')}


def installed(app, *words):
    return [str(app / 'python' / 'pythonw.exe'), '-m', 'kakao_mcp', *words]


def of_install(app, hwnd):
    """True when that window belongs to a program of the install folder."""
    image = desktops.image_path(win32process.GetWindowThreadProcessId(hwnd)[1]) or ''
    return Path(image).resolve().is_relative_to(app.resolve()) if image else False


def other_python():
    found = shutil.which('python') or ''
    if not found or Path(found).resolve() == Path(sys.executable).resolve():
        found = str(Path(os.environ['LOCALAPPDATA']) / 'Programs/Python/Python312/python.exe')
    return found


def shot(*words):
    done = subprocess.run([other_python(), str(HERE / 'ws_shot.py'), *map(str, words)], capture_output=True, text=True)
    try:
        return json.loads(done.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {'error': (done.stderr or done.stdout)[-300:]}


def move_in(app):
    report = {}
    if find(tray.WINDOW_CLASS):
        report['a_button_was_running_and_was_closed'] = tray.stop()
    began = time.monotonic()
    done = subprocess.run(installed(app, '--workspace', 'hide'), env=ENV, timeout=240)
    report.update(exit=done.returncode, seconds=round(time.monotonic() - began, 1))
    button = wait(lambda: find(tray.WINDOW_CLASS), 10)
    report['button_came_by_itself'] = bool(button)
    report['button_is_the_installed_one'] = bool(button) and of_install(app, button)
    return report


async def tools(app, front):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    stamp = time.strftime('%H%M%S')
    out = PRIVATE / f'final-{stamp}'
    out.mkdir(parents=True, exist_ok=True)
    note_file, picture_file = out / f'시험 {stamp}.txt', out / f'시험 {stamp}.png'
    note_file.write_text(f'설치본 시험 {stamp}\n', encoding='utf-8')
    b.png(picture_file, 96, 64)
    rows, failures = [], 0
    command = installed(app)
    async with stdio_client(StdioServerParameters(command=command[0], args=command[1:], env=ENV)) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            print(f'tools listed: {len((await session.list_tools()).tools)}')

            async def call(name, note='', expect_error=False, **arguments):
                nonlocal failures
                front.phase = name
                begin = time.perf_counter()
                result = await session.call_tool(name, b.rooms.substitute(arguments, NAMES))
                seconds = time.perf_counter() - begin
                data = result.structuredContent or json.loads(result.content[0].text)
                (out / f'{len(rows) + 1:02d}-{name}.json').write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
                failed = bool(result.isError) or 'error' in data or data.get('success') is False
                ok = failed == expect_error
                failures += not ok
                rows.append((name, round(seconds, 2), ok))
                shown = {key: data[key] for key in ('mcp_version', 'screen', 'locked', 'code', 'total', 'count', 'sent_count',
                                                    'read_method', 'event_count', 'taken_out', 'lock_code_set', 'partial') if key in data}
                for key in ('messages', 'posts', 'files', 'images', 'paths', 'participants', 'links', 'results', 'chats', 'events', 'rooms', 'checks'):
                    if isinstance(data.get(key), list):
                        shown[key] = len(data[key])
                if name.startswith('kakao_send'):
                    shown['results'] = [[row.get('status'), row.get('confirmation') or row.get('code')] for row in data.get('results', []) if isinstance(row, dict)]
                if isinstance(data.get('failed'), list):
                    shown['failed'] = len(data['failed'])
                print(f"{'ok  ' if ok else 'FAIL'} {seconds:6.2f}s {name} {note} -> {json.dumps(shown, ensure_ascii=False, default=str)[:300]}")
                return data

            await call('kakao_health_check')
            await call('kakao_workspace', action='status')
            await call('kakao_list_chats', max_chats=10)
            await call('kakao_search', query='@SELF')
            await call('kakao_open_room', room_name='@SELF')
            text = f'설치본 시험 {stamp} 가나다 abc\n둘째 줄'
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
            # A mention in the chat with oneself has no list to pick from: it must fail there too, and leave nothing.
            marker = f'멘션시험 {stamp}'
            await call('kakao_send_mention', 'no list in this room: expected not to send', expect_error=True,
                       room_name='@SELF', mention_name='없는이름', message=marker)
            held = workspace.forward('__drafts__', {})
            after = await call('kakao_read_messages', room_name='@SELF', max_messages=3)
            print('   after the mention that could not be sent: text left in a box', len(held.get('rooms') or []) + len(held.get('unknown') or []),
                  '| it was sent anyway:', marker in json.dumps(after, ensure_ascii=False))
            await call('kakao_start_monitor', room_name='@SELF', keywords=['설치감시'], poll_interval_sec=2)
            await call('kakao_send_message', 'for the monitor', room_name='@SELF', message=f'설치감시 {stamp}')
            events = await call('kakao_get_monitor_events', wait_sec=10, room_name='@SELF')
            print('   the monitor saw it:', bool(events.get('events')))
            await call('kakao_stop_monitor', room_name='@SELF')
            await call('kakao_send_bulk', room_names=['@SELF'], message=f'묶음 시험 {stamp}')
            await call('kakao_read_messages', 'needs real keys: expected to fail there', expect_error=True,
                       room_name='@SELF', read_mode='complete')
            await call('kakao_list_open_rooms')
            await call('kakao_close_room', room_name='@SELF')
            await call('kakao_health_check')
    saved = sorted(path.suffix for path in out.rglob('*') if path.is_file() and path.parent != out)
    print(json.dumps({'calls': len(rows), 'distinct_tools': len({row[0] for row in rows}), 'failures': failures,
                      'slowest': sorted(rows, key=lambda row: -row[1])[:4], 'files_saved_by_kakaotalk': saved}, ensure_ascii=False))
    return failures


def box_spot():
    """Where the open room's message box is, read on the workspace itself: (x, y) of its middle inside the room window."""
    result = ROOT / 'dev' / 'private' / 'ps-s_boxspot.json'
    result.unlink(missing_ok=True)
    reader = desktops.start([sys.executable, '-X', 'utf8', '-B', str(ROOT / 'dev' / 'ps.py'), str(HERE / 's_boxspot.ps1')],
                            desktop=workspace.NAME, folder=str(ROOT), environment=dict(ENV))
    reader.wait(60)
    reader.close()
    try:
        data = json.loads(result.read_text(encoding='utf-8-sig')).get('data') or {}
    except (OSError, ValueError):
        return None
    if not data.get('found'):
        return None
    room, box = data['room'], data['box']
    return box[0] + box[2] // 2 - room[0], box[1] + box[3] // 2 - room[1], room[2], room[3]


def drive_the_view(app):
    view.u.SetProcessDpiAwarenessContext(C.c_void_p(-4))
    report = {}
    opened = workspace.forward('kakao_open_room', {'room_name': SELF})
    report['room_opened'] = 'error' not in opened
    spot = box_spot()
    report['message_box_found_there'] = bool(spot)
    button = find(tray.WINDOW_CLASS)
    win32gui.PostMessage(button, tray.WM_ICON, 0, 0x0405)        # what Windows sends when a notice is pressed
    window = wait(lambda: find(view.CLASS), 20)
    report['view_opened_by_the_press_on_a_notice'] = bool(window)
    if not window or not spot:
        return report
    report['view_is_the_installed_one'] = of_install(app, window)
    time.sleep(2.5)
    report['first_picture'] = colours(window)
    frames = frames_there()
    index = next((at for at, row in enumerate(frames) if row[1] == SELF), None)
    report.update(windows_listed=len(frames), room_is_listed=index is not None)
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
    shown = win32gui.GetClientRect(window)
    report['view_took_the_rooms_size'] = [shown[2], shown[3] - strip] == [room[2] - room[0], room[3] - room[1]]
    report['room_picture'] = colours(window)
    report['box_spot_fits_the_window'] = [spot[2], spot[3]] == [room[2] - room[0], room[3] - room[1]]
    click(spot[0], strip + spot[1])                              # the middle of the message box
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
    win32gui.PostMessage(window, win32con.WM_CLOSE, 0, 0)
    time.sleep(1)
    report['view_closed'] = not find(view.CLASS)
    workspace.forward('kakao_close_room', {'room_name': SELF})
    return report


def notice(pics):
    seen = workspace.backend.call('__unread__', {}, 60)
    report = {'chat_list_shown': seen.get('shown'), 'rows_in_view': len(seen.get('rows') or []),
              'rows_with_unread': sum(1 for row in seen.get('rows') or [] if row.get('unread')), 'error': seen.get('code')}
    tray.WINDOW_CLASS = 'KakaoTalkUiMcpTrayTrial'        # a second icon of this script's own, drawn by the button's code
    tray.Tray.watch = lambda self: None
    sample = tray.Tray()
    sample.pending = tray.notice({'rooms': ['알림 시험'], 'messages': 1}, True)
    sample.on_news(0, 0, 0, 0)

    def pump(seconds):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            win32gui.PumpWaitingMessages()
            time.sleep(0.05)

    pump(2.5)
    report['picture'] = shot('corner', pics / 'notice.png')
    pump(3)
    win32gui.DestroyWindow(sample.hwnd)
    win32gui.PumpWaitingMessages()
    return report


async def out_while_busy(app):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    report = {}
    command = installed(app)
    title = dialogs.name()
    async with stdio_client(StdioServerParameters(command=command[0], args=command[1:], env=ENV)) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            began = time.monotonic()
            friends = asyncio.create_task(session.call_tool('kakao_list_friends', {'refresh': True}))
            await asyncio.sleep(4)
            win32gui.PostMessage(find(tray.WINDOW_CLASS), win32con.WM_COMMAND, tray.VIEW, 0)
            window = 0
            for _ in range(60):
                window = find(view.CLASS)
                if window:
                    break
                await asyncio.sleep(0.3)
            report['view_window'] = bool(window)
            if not window:
                await friends
                return report
            await asyncio.sleep(2)
            width = win32gui.GetClientRect(window)[2]
            _, _, out = view.layout(width, 1, view.u.GetDpiForWindow(window) or 96)
            where = (((out[1] + out[3]) // 2) << 16) | ((out[0] + out[2]) // 2)
            for message, wparam in ((0x0200, 0), (0x0201, 1), (0x0202, 0)):
                win32gui.PostMessage(window, message, wparam, where)
            pressed = time.monotonic()
            report['pressed_after_s'] = round(pressed - began, 1)
            boxes = 0
            while not friends.done():
                boxes += bool(find('#32770', title))
                report['kakaotalk_left_while_the_call_ran'] = report.get('kakaotalk_left_while_the_call_ran', False) or workspace.place() != 'workspace'
                await asyncio.sleep(0.5)
            result = friends.result()
            data = result.structuredContent or json.loads(result.content[0].text)
            done = time.monotonic()
            report.update(friend_list_ok=not result.isError and 'error' not in data, friends=data.get('total'),
                          friend_list_whole=data.get('partial') is False, call_seconds=round(done - began, 1),
                          call_ended_s_after_the_press=round(done - pressed, 1))
            arrived = False
            for _ in range(300):
                boxes += bool(find('#32770', title))
                if workspace.place() == 'normal':
                    arrived = True
                    break
                await asyncio.sleep(0.5)
            report.update(arrived=arrived, arrived_s_after_the_call=round(time.monotonic() - done, 1),
                          a_question_or_complaint_box_was_seen=bool(boxes))
    await asyncio.sleep(12)        # the lock screen and the window's place come after the windows
    report['view_closed_itself'] = not find(view.CLASS)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--app', required=True, type=Path)
    parser.add_argument('--pics', required=True, type=Path)
    parser.add_argument('verb', choices=['in', 'tools', 'view', 'menu', 'notice', 'out'])
    options = parser.parse_args(ARGUMENTS)
    options.pics.mkdir(parents=True, exist_ok=True)
    PRIVATE.mkdir(parents=True, exist_ok=True)
    verb, app = options.verb, options.app
    front = b.Front()
    front.phase = verb
    front.start()
    report = {'verb': verb, 'at': time.strftime('%H:%M:%S'), 'idle_s_at_start': b.idle_s()}
    try:
        if verb == 'in':
            report['move'] = move_in(app)
        elif verb == 'tools':
            report['failures'] = asyncio.run(tools(app, front))
        elif verb == 'view':
            report['view'] = drive_the_view(app)
        elif verb == 'menu':
            report['menu'] = shot('menu', tray.WINDOW_CLASS, options.pics / f'menu-{workspace.place()}.png')
        elif verb == 'notice':
            report['notice'] = notice(options.pics)
        elif verb == 'out':
            report['out'] = asyncio.run(out_while_busy(app))
        report['now'] = facts()
    finally:
        front.done = True
        front.join()
        workspace.backend.close()
    report['kakaotalk_in_front_on_users_screen'] = front.summary()
    print(json.dumps(report, ensure_ascii=False))
    with open(PRIVATE / 'final-report.jsonl', 'a', encoding='utf-8') as log:
        log.write(json.dumps(report, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
