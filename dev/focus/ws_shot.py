"""Pictures for ws_final.py, taken with the PC's own Python (it has Pillow; the product's Python does not).

    python ws_shot.py menu <tray window class> <out.png>     open the button's menu the way a right click does,
                                                             take its picture, close it again (about a second)
    python ws_shot.py corner <out.png>                       the lower right corner of the main screen, where
                                                             Windows shows notices

Printed: sizes and counts only.
"""
import ctypes
import json
import sys
import time
from ctypes import wintypes

from PIL import ImageGrab

ctypes.windll.shcore.SetProcessDpiAwareness(2)
user = ctypes.windll.user32
user.FindWindowW.restype = wintypes.HWND
user.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user.GetMenuItemCount.argtypes = [wintypes.HANDLE]
user.SendMessageW.restype = wintypes.HANDLE
user.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


def menu(klass, out):
    tray = user.FindWindowW(klass, None)
    if not tray:
        return {'button_window': False}
    user.PostMessageW(tray, 0x0400 + 20, 0, 0x0205)         # the icon's message, with "right button up"
    shown, deadline = None, time.monotonic() + 3
    while not shown and time.monotonic() < deadline:
        time.sleep(0.1)
        shown = user.FindWindowW('#32768', None)
    facts = {'button_window': True, 'menu_shown': bool(shown)}
    if shown:
        time.sleep(0.3)
        box = wintypes.RECT()
        user.GetWindowRect(shown, ctypes.byref(box))
        facts['entries'] = user.GetMenuItemCount(user.SendMessageW(shown, 0x01E1, 0, 0))      # MN_GETHMENU
        ImageGrab.grab(bbox=(box.left - 8, box.top - 8, box.right + 8, box.bottom + 8), all_screens=True).save(out)
        facts['size'] = [box.right - box.left, box.bottom - box.top]
    user.PostMessageW(tray, 0x001F, 0, 0)                   # WM_CANCELMODE: the menu closes, nothing is chosen
    time.sleep(0.4)
    facts['menu_closed'] = not user.FindWindowW('#32768', None)
    return facts


def corner(out):
    width, height = user.GetSystemMetrics(0), user.GetSystemMetrics(1)
    ImageGrab.grab(bbox=(width - 900, height - 520, width, height), all_screens=True).save(out)
    return {'size': [900, 520]}


if sys.argv[1] == 'menu':
    print(json.dumps(menu(sys.argv[2], sys.argv[3])))
else:
    print(json.dumps(corner(sys.argv[2])))
