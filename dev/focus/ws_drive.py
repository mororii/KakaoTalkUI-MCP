"""Trial of ws_view.py with nobody's screen involved: run this on the desktop the viewer window is on.

    python dev/focus/ws_drive.py <stand-in state file> <viewer state file> [<picture of the viewer.png>]

It posts clicks, typing, a key and a wheel turn to the viewer window and prints what the stand-in program on the
workspace desktop received, and whether the viewer window shows a picture.
"""
import ctypes as C
import json
import sys
import time
from ctypes import wintypes as W
from pathlib import Path

import win32gui

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
import ws_view   # noqa: E402  (its declared Windows functions)
from kakao_mcp import looks, view as product   # noqa: E402  (the viewer that is driven: where its strip ends)

TEXT = 'abc 한글 123'


def read(path):
    for _ in range(100):
        try:
            return json.loads(Path(path).read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            time.sleep(0.1)
    raise SystemExit(f'no state in {Path(path).name}')


def colours(hwnd, flag, save=None):
    box = W.RECT()
    ws_view.GetClientRect(hwnd, C.byref(box))
    width, height = box.right, box.bottom
    screen = ws_view.GetDC(None)
    memory = ws_view.CreateCompatibleDC(screen)
    header = ws_view.BITMAPINFOHEADER(C.sizeof(ws_view.BITMAPINFOHEADER), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
    bits = C.c_void_p()
    picture = ws_view.CreateDIBSection(memory, C.byref(header), 0, C.byref(bits), None, 0)
    old = ws_view.SelectObject(memory, picture)
    ok = bool(ws_view.PrintWindow(hwnd, memory, flag | 1))      # 1: the inside of the window only
    ws_view.GdiFlush()
    data = C.string_at(bits, width * height * 4)
    if save:
        opaque = bytearray(data)
        opaque[3::4] = bytes([255]) * (width * height)
        Path(save).write_bytes(looks.png(bytes(opaque), width, height))
    ws_view.SelectObject(memory, old)
    ws_view.DeleteObject(picture)
    ws_view.DeleteDC(memory)
    ws_view.ReleaseDC(None, screen)
    step = max(4, (len(data) // 4 // 5000) * 4)
    return ok, len({data[at:at + 3] for at in range(0, len(data), step)})


def main():
    try:
        ws_view.u.SetProcessDpiAwarenessContext(C.c_void_p(-4))     # the same pixels as the viewer and the stand-in
    except Exception:
        pass
    stand_in_file, view_file = sys.argv[1], sys.argv[2]
    viewer, deadline = 0, time.monotonic() + 20
    while not viewer and time.monotonic() < deadline:
        viewer = win32gui.FindWindow(ws_view.CLASS, None)
        time.sleep(0.2)
    if not viewer:
        raise SystemExit('no viewer window on this desktop')
    view = read(view_file)
    deadline = time.monotonic() + 20
    while (not view.get('size') or view.get('colours', 0) < 4) and time.monotonic() < deadline:
        time.sleep(0.5)
        view = read(view_file)
    stand_in = read(stand_in_file)
    result = {'viewer_shows_size': view.get('size'), 'stand_in_window': stand_in['window'][2:],
              'colours_taken_there': view.get('colours'), 'capture_ms': view.get('capture_ms'), 'error': view.get('error')}
    if not view.get('size'):
        print(json.dumps(result, ensure_ascii=False))
        raise SystemExit(1)
    origin = view['origin']
    strip = product.layout(0, 0, ws_view.u.GetDpiForWindow(viewer) or 96)[0]

    def spot(part):
        x, y, width, height = stand_in[part]
        return x + width // 2 - origin[0], y + height // 2 - origin[1] + strip

    def post(message, wparam, lparam):
        win32gui.PostMessage(viewer, message, wparam, lparam)

    def click(part):
        x, y = spot(part)
        where = (y << 16) | x
        post(0x0200, 0, where)
        post(0x0201, 1, where)
        post(0x0202, 0, where)
        time.sleep(0.4)

    click('box')
    data = TEXT.encode('utf-16-le')
    for at in range(0, len(data), 2):
        post(0x0102, data[at] | (data[at + 1] << 8), 1)
    time.sleep(0.3)
    post(0x0100, 0x0D, 1)
    post(0x0101, 0x0D, 0xC0000001)
    time.sleep(0.3)
    x, y = spot('box')
    on_screen = win32gui.ClientToScreen(viewer, (x, y))
    post(0x020A, (120 & 0xFFFF) << 16, ((on_screen[1] & 0xFFFF) << 16) | (on_screen[0] & 0xFFFF))
    click('button')
    click('button')
    time.sleep(1.2)
    after, view = read(stand_in_file), read(view_file)
    typed = after['text'].replace('\r\n', '\n')
    result.update(text_arrived=typed.rstrip('\n') == TEXT, enter_made_a_line=typed.endswith('\n'),
                  button_downs=after.get('button_downs'), button_ups=after.get('button_ups'),
                  button_last_at=after.get('button_last'), button_middle=[stand_in['button'][2] // 2, stand_in['button'][3] // 2],
                  enter_key_arrived=13 in (after['keys'] or []), wheel=after['wheel'],
                  messages_posted_there=view.get('posted'), pictures_taken=view.get('captures'),
                  pictures_that_differed=view.get('changed'))
    for flag in (0, 2):
        ok, count = colours(viewer, flag, sys.argv[3] if flag == 2 and len(sys.argv) > 3 else None)
        result[f'viewer_window_colours_flag{flag}'] = count if ok else 'refused'
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
