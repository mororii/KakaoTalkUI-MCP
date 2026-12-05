"""Qt KakaoTalk backend using Windows UI Automation and scoped keyboard input."""
import ctypes
import os
from pathlib import Path
import subprocess
import time

import win32api
import win32gui
import win32process

from . import controller as legacy, desktops
from .ui_lock import operation
from .qt_bridge import bridge

MAIN_TITLES = {'카카오톡', 'KakaoTalk'}


def _qt_windows():
    """Identify this desktop's KakaoTalk by executable, including a hidden main window."""
    windows = []
    executables = {}

    def visit(hwnd, _):
        try:
            if not win32gui.GetClassName(hwnd).startswith('Qt'):
                return
            pid = win32process.GetWindowThreadProcessId(hwnd)[1]
            if pid not in executables:
                handle = win32api.OpenProcess(0x1000, False, pid)
                try:
                    executables[pid] = Path(win32process.GetModuleFileNameEx(handle, 0)).name.lower()
                finally:
                    handle.Close()
            if executables[pid] in {'kakaotalkui.exe', 'kakaotalk.exe'}:
                windows.append((pid, hwnd, win32gui.GetWindowText(hwnd)))
        except win32gui.error:
            # Unrelated protected processes and disappearing windows are normal.
            return

    ctypes.windll.kernel32.SetLastError(0)
    win32gui.EnumWindows(visit, None)
    return windows


def _age(pid):
    """Seconds since that program was started (None where Windows does not say)."""
    try:
        handle = win32api.OpenProcess(0x1000, False, pid)
        try:
            started = win32process.GetProcessTimes(handle)['CreationTime']
        finally:
            handle.Close()
        return time.time() - started.timestamp()
    except Exception:
        return None


def reopen_main(windows, wait=10.0):
    """KakaoTalk whose main window was closed goes on running next to the clock, with nothing a tool can work
    on. Starting KakaoTalk's program once more makes the running one show its window, as a double click on its
    icon does; that is done here, on the desktop this KakaoTalk is on. True when the program was started.

    A window that is not shown for a moment is KakaoTalk starting: it gets that moment first, and longer when
    KakaoTalk was started less than half a minute ago (a second start in the middle of the first helps nothing).
    What does not come back is left to the worker, which says what KakaoTalk shows instead."""
    mains = [(pid, hwnd) for pid, hwnd, title in windows if title in MAIN_TITLES]

    def shown():
        return any(win32gui.IsWindowVisible(hwnd) for _, hwnd in mains)

    def comes(seconds, step):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            time.sleep(step)
            if shown():
                return True
        return False

    if not mains or shown():
        return False
    age = _age(mains[0][0])
    if comes(12.0 if age is not None and age < 30 else 2.0, 0.1):
        return False
    exe = desktops.image_path(mains[0][0])
    if not exe:
        return False
    desktops.start([exe], desktop=desktops.here(), environment='user', folder=str(Path(exe).parent), leave_job=True).close()
    comes(wait, 0.2)
    return True


def call(action, **arguments):
    with operation():
        windows = _qt_windows()
        pids = {pid for pid, _, _ in windows}
        if len(pids) != 1:
            raise RuntimeError(f'Expected one accessible Qt KakaoTalk process on this desktop, found {len(pids)}')
        reopen_main(windows)
        if action == 'download':
            # The worker stops starting new rows after its budget; one large photo bundle or file
            # already being saved may still take a few minutes.
            timeout = arguments.get('budget_ms', 90000) / 1000 + 240
        elif action == 'read' and (arguments.get('scroll_pages') or arguments.get('min_messages')
                                   or arguments.get('until_date')):
            timeout = 75  # the worker stops paging after 45 s
        elif action in {'friends', 'chats'}:
            # A walk of the virtualized list: about 0.4 s per page of ten rows.
            limit = arguments.get('limit')
            timeout = min(180, 20 + limit // 4) if limit else 180
        elif action in {'health', 'rooms', 'read', 'chats', 'close', 'inspect', 'search', 'room_check'}:
            timeout = 10
        else:
            timeout = 20
        pid = pids.pop()
        if arguments.get('process_id', pid) != pid:
            raise RuntimeError('Target room process changed')
        return bridge.request({'action': action, 'process_id': pid, **arguments}, timeout)


def available():
    return bool(_qt_windows())


def is_kakaotalk_running():
    windows = _qt_windows()
    main = [(pid, hwnd) for pid, hwnd, title in windows if title in MAIN_TITLES]
    if len(main) == 1 and len({pid for pid, _, _ in windows}) == 1:
        pid, hwnd = main[0]
        return {'running': True, 'pid': pid, 'hwnd': hwnd}
    return call('health')


def list_chat_windows():
    return call('rooms')['rooms']


def find_chat_window(room_name):
    rooms = [r for r in list_chat_windows() if r['title'] == room_name]
    if len(rooms) > 1:
        raise ValueError('Multiple open rooms have this name')
    return rooms[0]['hwnd'] if rooms else None


def close_chat_window(room_name):
    return call('close', room=room_name)


def list_chats(all_chats=False, limit=None):
    """Row texts from the Chats tab, top first. Without all_chats the walk stops after limit rows."""
    return call('chats', **({} if all_chats or not limit else {'limit': limit}))


def list_friends(limit=None):
    return call('friends', **({'limit': limit} if limit else {}))


def search(query):
    return call('search', query=query)


def list_participants(room_name):
    hwnd = find_chat_window(room_name)
    if not hwnd:
        raise RuntimeError(f"Expected one open chat named '{room_name}'; found 0")
    return call('participants', room=room_name, qt=True, hwnd=hwnd)


bring_window_to_front = legacy.bring_window_to_front


def search_and_open_room(room_name):
    try:
        data = call('open', room=room_name)
        return {'success': True, 'message': f"Opened '{room_name}'", **data}
    except Exception as error:
        failure = {'success': False, 'code': getattr(error, 'code', 'room_not_verified'), 'error': str(error)}
        if getattr(error, 'candidates', None):
            failure['candidates'] = error.candidates
        return failure


def send_message_to_room(room_name, text):
    from .delivery import deliver
    return deliver('text', [(room_name, text)])


def read_chat_messages(room_name, read_mode=None, max_messages=None, *, monitoring=False,
                       all_history=False, scroll_pages: int = 0, since=None):
    """background (default): messages the room exposes, paging up until max_messages are loaded
    and, with since (YYYY-MM-DD), until that day's first message is in.
    complete: copy the whole loaded conversation through the clipboard (the room comes to the front)."""
    mode = read_mode or os.environ.get('KAKAO_QT_READ_MODE', 'background')
    if mode in {'uia', 'auto'}:  # names used by earlier versions
        mode = 'background'
    try:
        if scroll_pages < 0:
            raise ValueError('scroll_pages must be non-negative')
        if mode not in {'complete', 'background'}:
            raise ValueError(f'Unknown read mode: {mode}')
        with operation():
            if mode == 'background':
                arguments = {'room': room_name}
                if scroll_pages > 0:
                    arguments['scroll_pages'] = scroll_pages
                if max_messages and not monitoring:
                    arguments['min_messages'] = max_messages
                if since and not monitoring:
                    arguments['until_date'] = since
                return {'success': True, 'parsed': call('read', **arguments)}
            from .parser import parse_chat_text
            snapshot = legacy._plain_clipboard_snapshot()
            copied = call('copy', room=room_name)
            legacy._restore_plain_clipboard(snapshot, copied.get('before_copy'), copied.get('after_copy'))
            raw = copied['raw_text']
            parsed = parse_chat_text(raw)
            if raw and not parsed['messages']:
                raise RuntimeError('Message copy returned no parseable messages')
            parsed['room_name'] = room_name
            parsed['read_method'] = 'uia_clipboard'
            return {'success': True, 'parsed': parsed}
    except Exception as error:
        return {'success': False, 'code': getattr(error, 'code', 'read_failed'), 'error': str(error), 'raw_text': ''}


send_bulk_messages = legacy.send_bulk_messages
send_images_to_room = legacy.send_images_to_room


def send_image_to_room(room_name, image_path):
    return send_images_to_room(room_name, [image_path])


def send_mention_message(room_name, mention_name, message):
    from .delivery import deliver
    return deliver('mention', [(room_name, message)], mention=mention_name)


def save_media(room_name, output_dir, kinds, *, limit=0, row_limit=0, date=None, skip=0, budget_sec=90):
    """Have KakaoTalk save the room's photos ('photo', 'bundle') or files ('file') into fresh
    folders under output_dir. With a date (YYYY-MM-DD) every one sent that day, otherwise the newest.
    limit stops after that many saved files, row_limit after that many messages."""
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    arguments = dict(room=room_name, output=str(Path(output_dir).resolve()), kinds=list(kinds),
                     limit=limit, row_limit=row_limit, skip=skip, budget_ms=int(budget_sec * 1000))
    if date:
        arguments['date'] = date
    return call('download', **arguments)


def download_recent_images(room_name, output_dir, max_images=10):
    if max_images < 1:
        return {'success': False, 'error': 'max_images must be positive', 'images': []}
    try:
        data = save_media(room_name, output_dir, ('photo', 'bundle'), limit=max_images)
        images = [{'destination': path} for post in data.get('posts', []) for path in post.get('files', [])]
        return {'success': True, 'images': images, 'posts': data.get('posts', [])}
    except Exception as error:
        return {'success': False, 'error': str(error), 'images': []}
