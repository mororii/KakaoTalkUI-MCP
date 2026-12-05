"""Look inside: KakaoTalk on the workspace desktop, shown on this screen as a live picture; clicks and typing
go back to it.

    pythonw -m kakao_mcp --view         (the button's "Look inside" starts it)

One program, two threads. The window thread stays on the desktop this was started on. The workspace thread joins
the workspace desktop (a thread without windows may: SetThreadDesktop). Windows lets window messages and PrintWindow
work only inside one desktop, so that thread takes the pictures and posts the input there. Nothing is put into the
other program and no real key or mouse input is made.

Keys: text is typed as characters (as the tools do). Enter, Backspace, Tab, Esc, Delete and the arrow keys go as
keys. The other program cannot see a held Shift or Ctrl on a desktop that gets no real input, so Shift+Enter is
typed as a line break and Ctrl+V types the clipboard's text; other Ctrl combinations are dropped (no Ctrl+C: to
copy something, take KakaoTalk out).

Size and place. The window is as big as the KakaoTalk window it shows. Pulling at its edge asks that window to
take the size (it is only asked: a window of one size stays as it is, and so does this one). The place of the
window and the size of KakaoTalk's main window in it are written down as they change, so they are also there
after the program was ended without being asked; the next time the window opens there, and the main window is
asked to take that size again.

Watching. While an AI tool works on hidden KakaoTalk the server opens this window by itself (--watch; the
settings can turn that off): shown without becoming the front window, so the user's program keeps the keyboard.
The view goes to a window that appears there (a room the AI tool opens) and back when it closes, unless the user
has been at the view in the last few seconds.

--watch    opened by the program: shown without taking the keyboard; a view that is open already is left alone

For trials:
--desktop, --image  another desktop and program than KakaoTalk's
--quiet    the window never becomes the front window and never takes the keyboard
--seconds  close by itself after that long
--state    every second: counts and sizes as JSON (never a title or a picture)
--log      a line for every window of the program that appears or goes away there: class, size, seconds shown
"""
import argparse
import ctypes as C
import json
import os
import queue
import threading
import time
from ctypes import wintypes as W
from pathlib import Path

import win32api
import win32clipboard
import win32con
import win32gui

from . import desktops, dialogs, workspace

u = C.WinDLL('user32', use_last_error=True)
g = C.WinDLL('gdi32', use_last_error=True)
k = C.WinDLL('kernel32', use_last_error=True)
smooth = C.WinDLL('gdiplus')
P = C.c_void_p


def fn(lib, name, result, *arguments):
    function = getattr(lib, name)
    function.restype, function.argtypes = result, list(arguments)
    return function


class BITMAPINFOHEADER(C.Structure):
    _fields_ = [('size', W.DWORD), ('width', C.c_long), ('height', C.c_long), ('planes', W.WORD), ('bits', W.WORD),
                ('compression', W.DWORD), ('image', W.DWORD), ('x', C.c_long), ('y', C.c_long), ('used', W.DWORD),
                ('important', W.DWORD)]


ENUM = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
OpenDesktopW = fn(u, 'OpenDesktopW', P, W.LPCWSTR, W.DWORD, W.BOOL, W.DWORD)
SetThreadDesktop = fn(u, 'SetThreadDesktop', W.BOOL, P)
EnumWindows = fn(u, 'EnumWindows', W.BOOL, ENUM, W.LPARAM)
IsWindow = fn(u, 'IsWindow', W.BOOL, W.HWND)
IsWindowVisible = fn(u, 'IsWindowVisible', W.BOOL, W.HWND)
IsIconic = fn(u, 'IsIconic', W.BOOL, W.HWND)
GetWindowThreadProcessId = fn(u, 'GetWindowThreadProcessId', W.DWORD, W.HWND, C.POINTER(W.DWORD))
GetClassNameW = fn(u, 'GetClassNameW', C.c_int, W.HWND, W.LPWSTR, C.c_int)
GetWindowTextW = fn(u, 'GetWindowTextW', C.c_int, W.HWND, W.LPWSTR, C.c_int)
GetWindowRect = fn(u, 'GetWindowRect', W.BOOL, W.HWND, C.POINTER(W.RECT))
GetClientRect = fn(u, 'GetClientRect', W.BOOL, W.HWND, C.POINTER(W.RECT))
PrintWindow = fn(u, 'PrintWindow', W.BOOL, W.HWND, W.HDC, W.UINT)
GetDC = fn(u, 'GetDC', W.HDC, W.HWND)
ReleaseDC = fn(u, 'ReleaseDC', C.c_int, W.HWND, W.HDC)
PostMessageW = fn(u, 'PostMessageW', W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
ScreenToClient = fn(u, 'ScreenToClient', W.BOOL, W.HWND, C.POINTER(W.POINT))
ChildWindowFromPointEx = fn(u, 'ChildWindowFromPointEx', W.HWND, W.HWND, W.POINT, W.UINT)
MapVirtualKeyW = fn(u, 'MapVirtualKeyW', W.UINT, W.UINT, W.UINT)
SetWindowPos = fn(u, 'SetWindowPos', W.BOOL, W.HWND, W.HWND, C.c_int, C.c_int, C.c_int, C.c_int, W.UINT)
SetTimer = fn(u, 'SetTimer', C.c_size_t, W.HWND, C.c_size_t, W.UINT, P)
GetKeyState = fn(u, 'GetKeyState', C.c_short, C.c_int)
CreateCompatibleDC = fn(g, 'CreateCompatibleDC', W.HDC, W.HDC)
CreateCompatibleBitmap = fn(g, 'CreateCompatibleBitmap', W.HBITMAP, W.HDC, C.c_int, C.c_int)
CreateDIBSection = fn(g, 'CreateDIBSection', W.HBITMAP, W.HDC, P, W.UINT, C.POINTER(P), W.HANDLE, W.DWORD)
SelectObject = fn(g, 'SelectObject', W.HGDIOBJ, W.HDC, W.HGDIOBJ)
DeleteObject = fn(g, 'DeleteObject', W.BOOL, W.HGDIOBJ)
DeleteDC = fn(g, 'DeleteDC', W.BOOL, W.HDC)
BitBlt = fn(g, 'BitBlt', W.BOOL, W.HDC, C.c_int, C.c_int, C.c_int, C.c_int, W.HDC, C.c_int, C.c_int, W.DWORD)
PatBlt = fn(g, 'PatBlt', W.BOOL, W.HDC, C.c_int, C.c_int, C.c_int, C.c_int, W.DWORD)
GdiFlush = fn(g, 'GdiFlush', W.BOOL)
SetDIBitsToDevice = fn(g, 'SetDIBitsToDevice', C.c_int, W.HDC, C.c_int, C.c_int, W.DWORD, W.DWORD, C.c_int, C.c_int,
                       W.UINT, W.UINT, P, P, W.UINT)
OpenProcess = fn(k, 'OpenProcess', W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
QueryFullProcessImageNameW = fn(k, 'QueryFullProcessImageNameW', W.BOOL, W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD))
CloseHandle = fn(k, 'CloseHandle', W.BOOL, W.HANDLE)
GetCurrentThreadId = fn(k, 'GetCurrentThreadId', W.DWORD)
AttachThreadInput = fn(u, 'AttachThreadInput', W.BOOL, W.DWORD, W.DWORD, W.BOOL)
SetActiveWindow = fn(u, 'SetActiveWindow', W.HWND, W.HWND)
SetFocus = fn(u, 'SetFocus', W.HWND, W.HWND)
GetAncestor = fn(u, 'GetAncestor', W.HWND, W.HWND, W.UINT)
GetWindowLongW = fn(u, 'GetWindowLongW', C.c_long, W.HWND, C.c_int)
MonitorFromPoint = fn(u, 'MonitorFromPoint', P, W.POINT, W.DWORD)


class TRACKMOUSEEVENT(C.Structure):
    _fields_ = [('size', W.DWORD), ('flags', W.DWORD), ('hwnd', W.HWND), ('hover', W.DWORD)]


class MINMAXINFO(C.Structure):
    _fields_ = [('reserved', W.POINT), ('max_size', W.POINT), ('max_position', W.POINT), ('least', W.POINT), ('most', W.POINT)]


class SmoothStart(C.Structure):
    _fields_ = [('version', C.c_uint32), ('debug', P), ('no_thread', W.BOOL), ('no_codecs', W.BOOL)]


TrackMouseEvent = fn(u, 'TrackMouseEvent', W.BOOL, C.POINTER(TRACKMOUSEEVENT))
GdipCreateFromHDC = fn(smooth, 'GdipCreateFromHDC', C.c_int, W.HDC, C.POINTER(P))
GdipDeleteGraphics = fn(smooth, 'GdipDeleteGraphics', C.c_int, P)
GdipSetSmoothingMode = fn(smooth, 'GdipSetSmoothingMode', C.c_int, P, C.c_int)
GdipSetPixelOffsetMode = fn(smooth, 'GdipSetPixelOffsetMode', C.c_int, P, C.c_int)
GdipCreatePath = fn(smooth, 'GdipCreatePath', C.c_int, C.c_int, C.POINTER(P))
GdipAddPathArc = fn(smooth, 'GdipAddPathArc', C.c_int, P, *[C.c_float] * 6)
GdipClosePathFigure = fn(smooth, 'GdipClosePathFigure', C.c_int, P)
GdipDeletePath = fn(smooth, 'GdipDeletePath', C.c_int, P)
GdipCreateSolidFill = fn(smooth, 'GdipCreateSolidFill', C.c_int, C.c_uint32, C.POINTER(P))
GdipDeleteBrush = fn(smooth, 'GdipDeleteBrush', C.c_int, P)
GdipFillPath = fn(smooth, 'GdipFillPath', C.c_int, P, P, P)
GdipCreatePen1 = fn(smooth, 'GdipCreatePen1', C.c_int, C.c_uint32, C.c_float, C.c_int, C.POINTER(P))
GdipDeletePen = fn(smooth, 'GdipDeletePen', C.c_int, P)
GdipDrawPath = fn(smooth, 'GdipDrawPath', C.c_int, P, P, P)

CLASS = 'KakaoTalkUiMcpView'
STYLE = (win32con.WS_OVERLAPPED | win32con.WS_CAPTION | win32con.WS_SYSMENU | win32con.WS_MINIMIZEBOX
         | win32con.WS_THICKFRAME)                      # with an edge to pull at
FRAME = (160, 100)          # a window of the program gets a tab from this size on
LEAST = (200, 120)          # the room for the picture is never made smaller than this (pixels at 100 %)
HOLD = 5.0                  # seconds after the user's last input in which the view stays on the window they chose
# The strip above the picture, in pixels at 100 % (layout() scales them): its height, the space at its ends and
# above and below its parts, how wide a tab is at most and at least, and how wide the "take out" button is.
STRIP, EDGE, INSET, TAB_MOST, TAB_LEAST, OUT_WIDTH = 40, 6, 6, 190, 72, 84
DARK, BEHIND, UNDER = (32, 32, 35), (24, 24, 26), (18, 18, 20)       # the strip, behind the picture, the line between
PLAIN, BRIGHT, QUIET = (188, 188, 194), (255, 255, 255), (150, 150, 156)
YELLOW = (254, 229, 0)
MAIN_TITLES = {'카카오톡', 'KakaoTalk'}
SMALL = ('Popup', 'ToolTip', 'tooltips_class32', '#32768')        # menus, tips: drawn over a window, never a tab
SKIPPED = {'ConsoleWindowClass', 'PseudoConsoleWindow'}
KEYS = {0x0D, 0x08, 0x09, 0x1B, 0x2E, 0x25, 0x26, 0x27, 0x28, 0x24, 0x23, 0x21, 0x22}
EXTENDED = {0x2E, 0x25, 0x26, 0x27, 0x28, 0x24, 0x23, 0x21, 0x22}


def title(korean):
    return dialogs.name(korean)


# ---------------------------------------------------------------- one view, opened by the user or by the program

def find():
    """The window of the view that is open on this desktop, 0 when there is none."""
    try:
        return win32gui.FindWindow(CLASS, None)
    except win32gui.error:
        return 0


def ensure():
    """Open the view for watching unless one is open. The server does this when a tool call goes to hidden
    KakaoTalk. True when it was started."""
    if find():
        return False
    from . import tray
    desktops.start(tray._part('view', 'watch'), leave_job=True).close()
    return True


def bring():
    """Open the view because the user asked to see hidden KakaoTalk, or bring the open one up in front (also
    one that was put away). As the menu next to the clock does."""
    from . import tray
    desktops.start(tray._part('view'), leave_job=True).close()
    return True


def close():
    """Ask the open view to close (KakaoTalk was taken out; the program is being removed). True when there was one."""
    hwnd = find()
    if hwnd:
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
    return bool(hwnd)


def comes_up(options):
    """(extended window style, how the window is first shown). For watching it is shown and the user's program
    stays the active one; a press on it gives it the keyboard as with any window. --quiet (trials): never."""
    if options.quiet:
        return win32con.WS_EX_NOACTIVATE, win32con.SW_SHOWNOACTIVATE
    return 0, (win32con.SW_SHOWNOACTIVATE if options.watch else win32con.SW_SHOW)


def layout(width, count, dpi=96, out=True):
    """Where the strip's parts are in a window that wide, in pixels: (the strip's height, a box for each tab
    that fits, the "take out" button's box or None). A box is (left, top, right, bottom)."""
    px = lambda value: round(value * dpi / 96)
    strip = px(STRIP)
    top, bottom = px(INSET), strip - px(INSET)
    button = (width - px(EDGE) - px(OUT_WIDTH), top, width - px(EDGE), bottom) if out else None
    room = (button[0] - px(8) if button else width - px(EDGE)) - px(EDGE)
    shown = min(count, max(1, room // px(TAB_LEAST))) if count else 0
    each = min(px(TAB_MOST), room // shown) if shown else 0
    tabs = [(px(EDGE) + index * each, top, px(EDGE) + (index + 1) * each - px(2), bottom) for index in range(shown)]
    return strip, tabs, button


def hit(width, count, x, y, dpi=96, out=True):
    """What of the strip is at a point: the index of a tab, 'out' for the button, None for nothing."""
    _, tabs, button = layout(width, count, dpi, out)
    inside = lambda box: box[0] <= x < box[2] and box[1] <= y < box[3]
    if button and inside(button):
        return 'out'
    return next((index for index, box in enumerate(tabs) if inside(box)), None)


# ---------------------------------------------------------------- its size and its place

def memory_file():
    return workspace.state_file().with_name('view.json')


def _whole(value, least, most):
    return type(value) is int and least <= value <= most


def remembered():
    """What was kept of the window: {'x', 'y'} its place and, once it has shown KakaoTalk's main window,
    {'w', 'h'} that window's size. {} when nothing was kept or the file makes no sense."""
    try:
        data = json.loads(memory_file().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or not all(_whole(data.get(key), -100000, 100000) for key in 'xy'):
        return {}
    kept = {'x': data['x'], 'y': data['y']}
    if all(_whole(data.get(key), FRAME[1], 20000) for key in 'wh'):
        kept.update(w=data['w'], h=data['h'])
    return kept


def keep(x, y, size=None):
    data = {'x': int(x), 'y': int(y)}
    if size:
        data.update(w=int(size[0]), h=int(size[1]))
    path = memory_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        spare = path.with_name(path.name + '.new')
        spare.write_text(json.dumps(data), encoding='utf-8')
        os.replace(spare, path)         # whole or not at all: the program may be ended at any moment
    except OSError:
        pass                            # the window opens at its usual place the next time


def on_a_screen(x, y):
    return bool(MonitorFromPoint(W.POINT(x, y), 0))


def start_at(kept, on_screen=on_a_screen):
    """Where the window opens: where it was, if its title bar would be on a screen there (a screen can have
    been taken away since). None: the usual place."""
    if 'x' not in kept:
        return None
    return (kept['x'], kept['y']) if on_screen(kept['x'] + 48, kept['y'] + 16) else None


def wanted(room, picture, window):
    """The size to ask of the window that is shown when the user gave the picture that much room. A menu that
    hangs over the window's edge makes the picture bigger than the window: that part is not the window's."""
    return (max(FRAME[0], room[0] - (picture[0] - window[0])), max(FRAME[1], room[1] - (picture[1] - window[1])))


class Wish:
    """A size that was asked of the window that is shown, and the wait for its answer. Until then this window
    keeps the size the user gave it; it would otherwise jump back to the old picture and forward again."""
    PATIENCE, QUIET = 1.0, 0.4      # seconds: for a window that does not answer; for one that took another size

    def __init__(self):
        self.want = None

    def ask(self, want, shown, now):
        self.want, self.seen, self.until = tuple(want), shown, now + self.PATIENCE

    def waiting(self, shown, now):
        """shown: the size of the window now, None when there is none."""
        if self.want is None:
            return False
        if shown is None or shown == self.want or now >= self.until:
            self.want = None
            return False
        if shown != self.seen:      # another size than asked: it is on its way, or that is all it gives
            self.seen, self.until = shown, min(self.until, now + self.QUIET)
        return True


def rounded(dc, box, radius, fill=None, line=None, width=1.0):
    """A box with round corners and smooth edges. fill and line: (red, green, blue, alpha 0..255)."""
    argb = lambda colour: (colour[3] << 24) | (colour[0] << 16) | (colour[1] << 8) | colour[2]
    graphics, path = P(), P()
    if GdipCreateFromHDC(dc, C.byref(graphics)):
        return
    GdipSetSmoothingMode(graphics, 4)
    GdipSetPixelOffsetMode(graphics, 4)
    inset = width / 2 if line else 0.0
    left, top = box[0] + inset, box[1] + inset
    wide, tall = box[2] - box[0] - 2 * inset, box[3] - box[1] - 2 * inset
    across = min(2.0 * radius, wide, tall)
    GdipCreatePath(0, C.byref(path))
    for x, y, start in ((left, top, 180.0), (left + wide - across, top, 270.0),
                        (left + wide - across, top + tall - across, 0.0), (left, top + tall - across, 90.0)):
        GdipAddPathArc(path, x, y, across, across, start, 90.0)
    GdipClosePathFigure(path)
    if fill:
        brush = P()
        GdipCreateSolidFill(argb(fill), C.byref(brush))
        GdipFillPath(graphics, brush, path)
        GdipDeleteBrush(brush)
    if line:
        pen = P()
        GdipCreatePen1(argb(line), width, 2, C.byref(pen))
        GdipDrawPath(graphics, pen, path)
        GdipDeletePen(pen)
    GdipDeletePath(path)
    GdipDeleteGraphics(graphics)


def dress(hwnd):
    """The window's own bar in the strip's colour, so that the two are one dark top (Windows 11; older
    versions keep their bar)."""
    colour = lambda red, green, blue: red | (green << 8) | (blue << 16)
    try:
        set_attribute = C.WinDLL('dwmapi').DwmSetWindowAttribute
        for attribute, value in ((20, 1), (35, colour(*DARK)), (36, colour(235, 235, 238)), (34, colour(58, 58, 62))):
            set_attribute(W.HWND(hwnd), attribute, C.byref(C.c_int(value)), 4)
    except (OSError, AttributeError):
        pass


class Win:
    def __init__(self, hwnd, kind, x, y, w, h, title='', extended=0):
        self.hwnd, self.kind, self.x, self.y, self.w, self.h, self.title = hwnd, kind, x, y, w, h, title
        self.extended = extended        # its extended window style

    @property
    def small(self):
        return any(part in self.kind for part in SMALL)

    @property
    def aside(self):
        """A window that never becomes the active one (WS_EX_NOACTIVATE): KakaoTalk's banner at the foot of its
        main window, its notices. Not a window to look into."""
        return bool(self.extended & 0x08000000)

    def holds(self, x, y):
        return self.x <= x < self.x + self.w and self.y <= y < self.y + self.h

    def meets(self, other):
        return (self.x < other.x + other.w and other.x < self.x + self.w
                and self.y < other.y + other.h and other.y < self.y + self.h)


class Shared:
    def __init__(self):
        self.lock = threading.Lock()
        self.seq = 0
        self.frame = None          # (width, height, bytes: 32-bit rows, top first)
        self.inner = None          # (width, height) of the window that is shown; the picture also holds its menus
        self.tabs = []             # [(hwnd, title)]
        self.selected = 0
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.viewer = 0
        self.error = None


class Workspace(threading.Thread):
    """Joins the workspace desktop; pictures out, input in."""

    def __init__(self, options, shared):
        super().__init__(daemon=True)
        self.options, self.shared = options, shared
        self.want = options.image.lower()
        self.images, self.seen = {}, {}
        self.layers, self.origin = [], (0, 0)
        self.selected, self.held, self.keys_to, self.follow_until = 0, 0, 0, 0.0
        self.frames_before, self.before, self.hands_until = None, 0, 0.0
        self.counts = {'captures': 0, 'changed': 0, 'posted': 0, 'capture_ms': 0, 'colours': 0, 'frames': 0, 'layers': 0}
        self.last_bytes, self.busy_until = None, 0.0

    def run(self):
        try:
            self.work()
        except Exception as error:      # shown in the state file and by the window thread
            self.shared.error = repr(error)
        self.shared.stop.set()

    def image(self, pid):
        if pid not in self.images:
            name, handle = '', OpenProcess(0x1000, False, pid)
            if handle:
                text, size = C.create_unicode_buffer(1024), W.DWORD(1024)
                if QueryFullProcessImageNameW(handle, 0, text, C.byref(size)):
                    name = text.value.rsplit('\\', 1)[-1].lower()
                CloseHandle(handle)
            self.images[pid] = name
        return self.images[pid]

    def census(self):
        """The program's shown windows on this desktop, front first."""
        rows = []

        def each(hwnd, _):
            if not IsWindowVisible(hwnd) or IsIconic(hwnd):
                return True
            pid = W.DWORD()
            GetWindowThreadProcessId(hwnd, C.byref(pid))
            if self.image(pid.value) != self.want:
                return True
            kind, box = C.create_unicode_buffer(128), W.RECT()
            GetClassNameW(hwnd, kind, 128)
            GetWindowRect(hwnd, C.byref(box))
            if kind.value not in SKIPPED and box.right - box.left > 1 and box.bottom - box.top > 1:
                rows.append(Win(hwnd, kind.value, box.left, box.top, box.right - box.left, box.bottom - box.top,
                                extended=GetWindowLongW(hwnd, -20)))
            return True
        EnumWindows(ENUM(each), 0)
        return rows

    def note(self, rows):
        """--log: when each window of the program appeared and went away (class and size only)."""
        now, current = time.time(), {row.hwnd: row for row in rows}
        lines = []
        for hwnd, row in current.items():
            if hwnd not in self.seen:
                self.seen[hwnd] = (now, row.kind, f'{row.w}x{row.h}')
                lines.append({'at': round(now, 2), 'event': 'shown', 'class': row.kind, 'size': f'{row.w}x{row.h}'})
        for hwnd in [hwnd for hwnd in self.seen if hwnd not in current]:
            since, kind, size = self.seen.pop(hwnd)
            lines.append({'at': round(now, 2), 'event': 'gone', 'class': kind, 'size': size, 'shown_s': round(now - since, 2)})
        if lines and self.options.log:
            with open(self.options.log, 'a', encoding='utf-8') as log:
                for line in lines:
                    log.write(json.dumps(line, ensure_ascii=False) + '\n')

    def at_hand(self):
        """The user did something in the view: for a while it stays on the window they are at."""
        self.hands_until = time.monotonic() + HOLD

    def choose(self, rows):
        frames = [row for row in rows if not (row.small or row.aside) and row.w >= FRAME[0] and row.h >= FRAME[1]]
        known = {row.hwnd for row in frames}
        for row in frames:
            title = C.create_unicode_buffer(200)
            GetWindowTextW(row.hwnd, title, 200)
            row.title = title.value
        # A window that was not there at the last look: the user's own click just opened it, or an AI tool did
        # (a room it works in). The view goes there, unless the user is at another window of the view right now.
        # At the first look nothing is new: the main window comes first.
        fresh = [] if self.frames_before is None else [row for row in frames if row.hwnd not in self.frames_before]
        now = time.monotonic()
        if fresh and (now < self.follow_until or now >= self.hands_until):
            self.before, self.selected = self.selected, fresh[0].hwnd
        if self.selected not in known:          # it closed: back to what was shown before, or the main window
            main = [row for row in frames if row.title in MAIN_TITLES]
            self.selected = self.before if self.before in known else (main or frames or [Win(0, '', 0, 0, 0, 0)])[0].hwnd
        self.frames_before = known
        chosen = next((row for row in frames if row.hwnd == self.selected), None)
        layers = [chosen] if chosen else []
        if chosen:      # menus and tips over it, back first
            layers += [row for row in reversed(rows) if row.small and row.meets(chosen)]
        return frames, layers

    def capture(self, layers):
        left, top = min(layer.x for layer in layers), min(layer.y for layer in layers)
        width = max(layer.x + layer.w for layer in layers) - left
        height = max(layer.y + layer.h for layer in layers) - top
        header = BITMAPINFOHEADER(C.sizeof(BITMAPINFOHEADER), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = P()
        canvas_dc = CreateCompatibleDC(self.screen)
        canvas = CreateDIBSection(canvas_dc, C.byref(header), 0, C.byref(bits), None, 0)
        if not canvas:
            DeleteDC(canvas_dc)
            return None
        old = SelectObject(canvas_dc, canvas)
        PatBlt(canvas_dc, 0, 0, width, height, 0x00000042)
        for layer in layers:
            layer_dc = CreateCompatibleDC(self.screen)
            picture = CreateCompatibleBitmap(self.screen, layer.w, layer.h)
            before = SelectObject(layer_dc, picture)
            if PrintWindow(layer.hwnd, layer_dc, 2):      # 2: the whole window as it is drawn, also when covered
                BitBlt(canvas_dc, layer.x - left, layer.y - top, layer.w, layer.h, layer_dc, 0, 0, 0x00CC0020)
            SelectObject(layer_dc, before)
            DeleteObject(picture)
            DeleteDC(layer_dc)
        GdiFlush()
        data = C.string_at(bits, width * height * 4)
        SelectObject(canvas_dc, old)
        DeleteObject(canvas)
        DeleteDC(canvas_dc)
        return left, top, width, height, data

    def target_at(self, top, x, y):
        hwnd = top
        for _ in range(8):
            point = W.POINT(x, y)
            ScreenToClient(hwnd, C.byref(point))
            child = ChildWindowFromPointEx(hwnd, point, 0x0007)     # not hidden, disabled or see-through ones
            if not child or child == hwnd:
                break
            hwnd = child
        return hwnd

    def post(self, hwnd, message, wparam, lparam):
        self.counts['posted'] += bool(PostMessageW(hwnd, message, wparam, lparam))

    def mouse(self, event):
        x, y, kind = self.origin[0] + event['x'], self.origin[1] + event['y'], event['t']
        target = self.held if self.held and IsWindow(self.held) else 0
        if not target:
            layer = next((layer for layer in reversed(self.layers) if layer.holds(x, y)), None)
            if layer is None:
                return
            target = self.target_at(layer.hwnd, x, y)
        point = W.POINT(x, y)
        ScreenToClient(target, C.byref(point))
        where = ((point.y & 0xFFFF) << 16) | (point.x & 0xFFFF)
        if kind == 'move':
            self.post(target, 0x0200, self.held_button if self.held else 0, where)
        elif kind in ('down', 'rdown'):
            self.held, self.keys_to, self.held_button = target, target, 1 if kind == 'down' else 2
            self.awake = 0      # another window may have become the active one: wake before the next key
            self.post(target, 0x0200, 0, where)
            self.post(target, 0x0201 if kind == 'down' else 0x0204, self.held_button, where)
            if self.options.log:      # which kind of window took the press, and where inside it
                name = C.create_unicode_buffer(128)
                GetClassNameW(target, name, 128)
                with open(self.options.log, 'a', encoding='utf-8') as log:
                    log.write(json.dumps({'at': round(time.time(), 2), 'event': 'press', 'class': name.value,
                                          'inside': [point.x, point.y], 'on_desktop': [x, y]}) + '\n')
        elif kind in ('up', 'rup'):
            self.post(target, 0x0202 if kind == 'up' else 0x0205, 0, where)
            self.held = 0
            self.follow_until = time.monotonic() + 1.5
        elif kind == 'wheel':
            self.post(target, 0x020A, (event['delta'] & 0xFFFF) << 16, ((y & 0xFFFF) << 16) | (x & 0xFFFF))

    def resize(self, event):
        """The user sized the view: the window it shows is asked to take that size, where it is. Asked and not
        waited for: a program that is busy answers when it can, and the view goes on showing what there is."""
        if event['hwnd'] == self.selected and IsWindow(event['hwnd']):
            SetWindowPos(event['hwnd'], None, 0, 0, event['w'], event['h'], 0x0002 | 0x0004 | 0x0010 | 0x4000)

    def keys_target(self):
        return self.keys_to if self.keys_to and IsWindow(self.keys_to) else self.selected

    def wake(self, target):
        """On a desktop that gets no real input no window is the active one, and KakaoTalk takes typed keys
        only in its active window. Make the window that was pressed the active one there."""
        if target == self.awake:
            return
        thread, me = GetWindowThreadProcessId(target, None), GetCurrentThreadId()
        if thread and thread != me and AttachThreadInput(me, thread, True):
            try:
                SetActiveWindow(GetAncestor(target, 2) or target)       # 2: the top-level window it belongs to
                SetFocus(target)
            finally:
                AttachThreadInput(me, thread, False)
            self.awake = target

    def key(self, event):
        target, key = self.keys_target(), event['vk']
        if not target:
            return
        self.wake(target)
        low = 1 | ((MapVirtualKeyW(key, 0) & 0xFF) << 16) | ((1 << 24) if key in EXTENDED else 0)
        if event['down']:
            self.post(target, 0x0100, key, low)
            if key == 0x0D:
                self.follow_until = time.monotonic() + 1.5
        else:
            self.post(target, 0x0101, key, low | 0xC0000000)

    def text(self, event):
        target = self.keys_target()
        if target:
            self.wake(target)
            data = event['s'].encode('utf-16-le')
            for at in range(0, len(data), 2):
                self.post(target, 0x0102, data[at] | (data[at + 1] << 8), 1)

    def work(self):
        desktop = None
        while not desktop:      # no such desktop yet: KakaoTalk has not been hidden. The window says so; look again.
            desktop = OpenDesktopW(self.options.desktop, 0, False, 0x10000000)
            if not desktop and self.shared.stop.wait(1.0):
                return
        if not SetThreadDesktop(desktop):
            raise OSError(f'could not join the workspace desktop (error {C.get_last_error()})')
        self.screen = GetDC(None)
        self.frames_before, self.held_button, self.awake = None, 0, 0
        next_capture = next_state = 0.0
        while not self.shared.stop.is_set():
            now = time.monotonic()
            took_input = False
            while True:
                try:
                    event = self.shared.events.get_nowait()
                except queue.Empty:
                    break
                took_input = True
                kind = event['t']
                if kind == 'select':
                    self.selected, self.keys_to = event['hwnd'], 0
                elif kind == 'size':
                    self.resize(event)
                elif kind in ('key',):
                    self.key(event)
                elif kind == 'text':
                    self.text(event)
                else:
                    self.mouse(event)
            if took_input:
                self.at_hand()
                self.busy_until, next_capture = now + 3, min(next_capture, now + 0.03)
            if now >= next_capture:
                rows = self.census()
                self.note(rows)
                frames, layers = self.choose(rows)
                self.counts['frames'], self.counts['layers'] = len(frames), len(layers)
                if layers:
                    began = time.perf_counter()
                    got = self.capture(layers)
                    self.counts['capture_ms'] = round((time.perf_counter() - began) * 1000)
                    self.counts['captures'] += 1
                    if got:
                        left, top, width, height, data = got
                        self.layers, self.origin = layers, (left, top)
                        tabs = [(row.hwnd, row.title) for row in frames]
                        if data != self.last_bytes or tabs != self.shared.tabs or self.selected != self.shared.selected:
                            self.last_bytes = data
                            self.counts['changed'] += 1
                            step = max(4, (len(data) // 4 // 5000) * 4)
                            self.counts['colours'] = len({data[at:at + 3] for at in range(0, len(data), step)})
                            with self.shared.lock:
                                self.shared.frame, self.shared.tabs = (width, height, data), tabs
                                self.shared.selected, self.shared.inner = self.selected, (layers[0].w, layers[0].h)
                                self.shared.seq += 1
                else:
                    self.layers = []
                    if self.shared.frame is not None:
                        with self.shared.lock:
                            self.shared.frame, self.shared.tabs, self.shared.selected, self.shared.inner = None, [], 0, None
                            self.shared.seq += 1
                next_capture = now + (0.1 if now < self.busy_until else 0.4)
            if self.options.state and now >= next_state:
                next_state = now + 1
                facts = dict(self.counts, viewer=self.shared.viewer, seq=self.shared.seq, origin=list(self.origin),
                             size=list(self.shared.frame[:2]) if self.shared.frame else None, error=self.shared.error)
                Path(self.options.state).write_text(json.dumps(facts), encoding='utf-8')
            time.sleep(0.01)
        ReleaseDC(None, self.screen)


class View:
    """The window on the user's screen."""

    def __init__(self, options, shared):
        self.options, self.shared = options, shared
        self.shown_seq, self.frame, self.tabs, self.selected = -1, None, [], 0
        self.last_move, self.downs, self.started = 0.0, set(), time.monotonic()
        self.korean, self.moving = workspace._korean(), False
        # The "take out" button is for KakaoTalk's own workspace only, never for a trial on another desktop.
        self.out = options.desktop == workspace.NAME
        self.dpi, self.strip, self.hover, self.pressed, self.fonts = 96, STRIP, None, None, {}
        # Its size and place. window: the size of the KakaoTalk window that is shown. dragging: the user has the
        # window by its bar or its edge; sizing: by its edge. resized: the user gave it another size and the
        # window that is shown has not been asked yet. adopt: what comes of it is the size to keep.
        kept = remembered()
        self.hwnd, self.ready, self.window, self.wish = 0, False, None, Wish()
        self.dragging = self.sizing = self.fitting = self.resized = self.adopt = self.restored = False
        self.asked_at = self.calm = self.looked = 0.0
        self.kept_place, self.kept_size = start_at(kept), ((kept['w'], kept['h']) if 'w' in kept else None)
        self.noted = (kept.get('x'), kept.get('y'), self.kept_size)

    def px(self, value):
        return round(value * self.dpi / 96)

    def scale_to(self, dpi):
        """The sizes for the screen the window is on."""
        self.dpi, self.strip = dpi, layout(0, 0, dpi)[0]
        try:
            face = win32gui.SystemParametersInfo(win32con.SPI_GETNONCLIENTMETRICS)['lfMessageFont'].lfFaceName
        except Exception:
            face = 'Segoe UI'
        for name, points, weight in (('text', 9, 400), ('heading', 11, 700)):
            described = win32gui.LOGFONT()
            described.lfFaceName, described.lfWeight, described.lfQuality = face, weight, 5
            described.lfHeight = -round(points * dpi / 72)
            self.fonts[name] = win32gui.CreateFontIndirect(described)

    def run(self):
        klass = win32gui.WNDCLASS()
        klass.lpszClassName, klass.lpfnWndProc = CLASS, self.handle
        klass.hCursor = win32gui.LoadCursor(0, win32con.IDC_ARROW)
        klass.hInstance = win32api.GetModuleHandle(None)
        atom = win32gui.RegisterClass(klass)
        self.style = STYLE
        self.extended, first_shown = comes_up(self.options)
        left, top = self.kept_place or (80, 60)
        self.hwnd = win32gui.CreateWindowEx(self.extended, atom, title(self.korean), self.style, left, top, 420, 300,
                                            0, 0, klass.hInstance, None)
        self.shared.viewer = self.hwnd
        smooth.GdiplusStartup(C.byref(C.c_size_t()), C.byref(SmoothStart(1, None, False, False)), None)
        self.scale_to(dialogs.dpi(self.hwnd))
        dress(self.hwnd)
        dialogs.brand(self.hwnd)
        from . import tray
        dialogs.taskbar(self.hwnd, tray._part('view'))
        self.fit(*(self.kept_size or (self.px(440), self.px(280))))
        win32gui.ShowWindow(self.hwnd, first_shown)
        self.ready = True       # from here on another size is the user's doing
        SetTimer(self.hwnd, 1, 40, None)
        win32gui.PumpMessages()

    def put(self, **event):
        self.shared.events.put(event)

    def take_out(self):
        """The button at the end of the strip: KakaoTalk goes back to this screen and this window closes."""
        if self.moving:
            return
        self.moving = True
        win32gui.InvalidateRect(self.hwnd, None, False)

        def work():
            answer = workspace.button('show')
            self.moving = False
            if 'error' in answer:
                win32gui.InvalidateRect(self.hwnd, None, False)
            else:
                win32gui.PostMessage(self.hwnd, win32con.WM_CLOSE, 0, 0)

        threading.Thread(target=work, daemon=True).start()

    def width(self):
        box = W.RECT()
        GetClientRect(self.hwnd, C.byref(box))
        return box.right

    def listed(self, room):
        """The windows that get a tab when there is room for that many: the first ones, and always the chosen one."""
        tabs = self.tabs[:room]
        chosen = next((tab for tab in self.tabs[room:] if tab[0] == self.selected), None)
        if chosen and tabs:
            tabs[-1] = chosen
        return tabs

    def can_take_out(self):
        return self.out and self.frame is not None      # nothing there: nothing to take out

    def shown(self):
        return self.listed(len(layout(self.width(), len(self.tabs), self.dpi, self.can_take_out())[1]))

    def over(self, x, y):
        return hit(self.width(), len(self.tabs), x, y, self.dpi, self.can_take_out())

    def strip_changed(self):
        win32gui.InvalidateRect(self.hwnd, (0, 0, self.width(), self.strip), False)

    def fit(self, width, height):
        """The window as big as the picture (and its strip), where it is."""
        width, height = max(width, self.px(LEAST[0])), max(height, self.px(LEAST[1]))
        outer, inner = W.RECT(), W.RECT()
        GetWindowRect(self.hwnd, C.byref(outer))
        GetClientRect(self.hwnd, C.byref(inner))
        extra_w = (outer.right - outer.left) - inner.right
        extra_h = (outer.bottom - outer.top) - inner.bottom
        if (inner.right, inner.bottom) != (width, height + self.strip):
            self.fitting = True         # this size is not the user's doing
            try:
                SetWindowPos(self.hwnd, None, 0, 0, width + extra_w, height + self.strip + extra_h, 0x0002 | 0x0004 | 0x0010)
            finally:
                self.fitting = False

    def room(self):
        """How much room the picture has: the inside of the window without the strip."""
        box = W.RECT()
        GetClientRect(self.hwnd, C.byref(box))
        return box.right, box.bottom - self.strip

    def home(self):
        """KakaoTalk's main window among the ones that are shown (the first one where none has that name)."""
        main = [hwnd for hwnd, name in self.tabs if name in MAIN_TITLES]
        return (main or [hwnd for hwnd, _ in self.tabs] or [0])[0]

    def ask(self, want, now):
        self.put(t='size', hwnd=self.selected, w=want[0], h=want[1])
        self.wish.ask(want, self.window, now)
        self.asked_at = now

    def follow_user(self, now):
        """The user gave the window another size: the KakaoTalk window that is shown is asked to take it (while
        the edge is being pulled: a few times a second, so that the picture follows the hand)."""
        if not self.resized or now - self.asked_at < 0.08:
            return
        if self.frame is None:
            self.kept_size = self.room()        # nothing is shown: the main window is given this size when it comes
        else:
            want = wanted(self.room(), self.frame[:2], self.window)
            if want != self.window and want != self.wish.want:
                self.ask(want, now)
                self.adopt = self.adopt or self.selected == self.home()
        if not self.sizing:
            self.resized = False

    def tick(self, now):
        """Every 40 ms: the newest picture, and who decides how big the window is."""
        if self.shared.seq != self.shown_seq:
            with self.shared.lock:
                self.shown_seq, self.frame, self.window = self.shared.seq, self.shared.frame, self.shared.inner
                self.tabs, self.selected = list(self.shared.tabs), self.shared.selected
            win32gui.InvalidateRect(self.hwnd, None, False)
        self.follow_user(now)
        if self.frame is None:
            self.restored = False
        elif not self.restored and self.selected == self.home():
            self.restored = True                # the main window has come: the size it had here the last time
            if self.kept_size and self.kept_size != self.window:
                self.ask(self.kept_size, now)
        waiting = self.wish.waiting(self.window, now)
        if self.frame and not (waiting or self.resized or self.sizing):
            if self.selected == self.home() and (self.adopt or self.kept_size is None):
                self.kept_size, self.adopt = self.window, False
            self.fit(self.frame[0], self.frame[1])
        self.note(now)

    def note(self, now, last=False):
        """Where the window is and how big the main window is in it, written down when it has changed."""
        if win32gui.IsIconic(self.hwnd) or (not last and (now - self.looked < 1.0 or self.dragging or self.resized
                                                            or self.wish.want)):
            return
        self.looked = now
        box = W.RECT()
        GetWindowRect(self.hwnd, C.byref(box))
        facts = (box.left, box.top, self.kept_size)
        if facts != self.noted:
            self.noted = facts
            keep(*facts)

    def paint(self, dc, box, colour):
        brush = win32gui.CreateSolidBrush(win32api.RGB(*colour))
        win32gui.FillRect(dc, box, brush)
        win32gui.DeleteObject(brush)

    def words(self, dc, text, box, colour, how):
        win32gui.SetTextColor(dc, win32api.RGB(*colour))
        win32gui.DrawText(dc, text, -1, box, how | win32con.DT_NOPREFIX)

    def draw_strip(self, target, width):
        """Drawn aside and put on the window in one go: a strip that is drawn part by part flickers."""
        _, cells, button = layout(width, len(self.tabs), self.dpi, self.can_take_out())
        dc = CreateCompatibleDC(target)
        picture = CreateCompatibleBitmap(target, width, self.strip)
        before = SelectObject(dc, picture)
        self.paint(dc, (0, 0, width, self.strip), DARK)
        self.paint(dc, (0, self.strip - 1, width, self.strip), UNDER)
        old_font = win32gui.SelectObject(dc, self.fonts['text'])
        win32gui.SetBkMode(dc, win32con.TRANSPARENT)
        one_line = win32con.DT_SINGLELINE | win32con.DT_VCENTER | win32con.DT_CENTER | win32con.DT_END_ELLIPSIS
        corner = self.px(6)
        for index, (cell, (hwnd, title)) in enumerate(zip(cells, self.shown())):
            chosen = hwnd == self.selected
            if chosen or self.hover == index:
                rounded(dc, cell, corner, fill=BRIGHT + (30 if chosen else 16,))
            self.words(dc, title or ('(창)' if self.korean else '(window)'),
                       (cell[0] + self.px(10), cell[1], cell[2] - self.px(10), cell[3] - self.px(2)),
                       BRIGHT if chosen else PLAIN, one_line)
            if chosen:      # the mark of the chosen one: a short yellow bar under its name
                middle = (cell[0] + cell[2]) // 2
                rounded(dc, (middle - self.px(9), cell[3] - self.px(3), middle + self.px(9), cell[3]), self.px(2), fill=YELLOW + (255,))
        if button:
            if self.moving:
                rounded(dc, button, corner, line=QUIET + (160,), width=self.px(1))
                label, colour = ('옮기는 중…' if self.korean else 'Moving…'), QUIET
            else:
                held = self.pressed == 'out' and self.hover == 'out'
                rounded(dc, button, corner, fill=YELLOW + (70 if held else 40 if self.hover == 'out' else 0,),
                        line=YELLOW + (230,), width=self.px(1))
                label, colour = ('꺼내기' if self.korean else 'Take out'), YELLOW
            self.words(dc, label, button, colour, one_line)
        win32gui.SelectObject(dc, old_font)
        BitBlt(target, 0, 0, width, self.strip, dc, 0, 0, 0x00CC0020)
        SelectObject(dc, before)
        DeleteObject(picture)
        DeleteDC(dc)

    def draw_empty(self, dc, width, height):
        """No picture: say why, in the middle, under the ghost of the mark."""
        self.paint(dc, (0, self.strip, width, height), BEHIND)
        size = self.px(48)
        top = self.strip + max(self.px(16), (height - self.strip - self.px(150)) // 2)
        win32gui.DrawIconEx(dc, (width - size) // 2, top, dialogs.icon('workspace', size, 'dark'), size, size, 0, 0, 3)
        win32gui.SetBkMode(dc, win32con.TRANSPARENT)
        heading = 'Workspace에 카카오톡 창이 없습니다' if self.korean else 'No KakaoTalk window in the Workspace'
        hint = '카카오톡이 내 화면에 있거나 꺼져 있습니다.' if self.korean else 'KakaoTalk is on your screen, or it is not running.'
        centred = win32con.DT_CENTER | win32con.DT_WORDBREAK
        side, line = self.px(24), top + size + self.px(16)
        old_font = win32gui.SelectObject(dc, self.fonts['heading'])
        self.words(dc, heading, (side, line, width - side, line + self.px(26)), (236, 236, 240), centred)
        win32gui.SelectObject(dc, self.fonts['text'])
        self.words(dc, hint, (side, line + self.px(28), width - side, line + self.px(48)), PLAIN, centred)
        if self.shared.error:
            self.words(dc, self.shared.error, (side, line + self.px(56), width - side, height - self.px(8)), QUIET, centred)
        win32gui.SelectObject(dc, old_font)

    def draw(self, dc):
        box = W.RECT()
        GetClientRect(self.hwnd, C.byref(box))
        self.draw_strip(dc, box.right)
        if self.frame:
            width, height, data = self.frame
            header = BITMAPINFOHEADER(C.sizeof(BITMAPINFOHEADER), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
            SetDIBitsToDevice(dc, 0, self.strip, width, height, 0, 0, 0, height, data, C.byref(header), 0)
            if box.right > width:               # more room than picture: while the edge is pulled, or a window of one size
                self.paint(dc, (width, self.strip, box.right, box.bottom), BEHIND)
            if box.bottom > self.strip + height:
                self.paint(dc, (0, self.strip + height, min(width, box.right), box.bottom), BEHIND)
        else:
            self.draw_empty(dc, box.right, box.bottom)

    def point(self, lparam):
        return C.c_short(lparam & 0xFFFF).value, C.c_short((lparam >> 16) & 0xFFFF).value - self.strip

    def clipboard_text(self):
        try:
            win32clipboard.OpenClipboard(self.hwnd)
            try:
                if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                    return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
            finally:
                win32clipboard.CloseClipboard()
        except Exception:
            pass
        return ''

    def handle(self, hwnd, message, wparam, lparam):
        if message == win32con.WM_TIMER:
            if self.options.seconds and time.monotonic() - self.started > self.options.seconds:
                win32gui.DestroyWindow(hwnd)
                return 0
            if self.shared.stop.is_set() and self.shared.error and not self.frame:
                self.shown_seq = -2
            self.tick(time.monotonic())
            return 0
        if message == win32con.WM_SIZE:
            # Another size that is not this program's doing (fit), not the window being put away, and not what a
            # screen with another scaling does to the bar while the window is carried there: the user's.
            if (self.ready and wparam != 1 and not self.fitting and time.monotonic() >= self.calm
                    and (self.sizing or not self.dragging)):
                self.resized = True
            win32gui.InvalidateRect(hwnd, None, False)
            return 0
        if message == 0x0231:   # WM_ENTERSIZEMOVE: the user took the window by its bar or its edge
            self.dragging = True
            return 0
        if message == 0x0214:   # WM_SIZING: by its edge
            self.sizing = True
            return win32gui.DefWindowProc(hwnd, message, wparam, lparam)
        if message == 0x0232:   # WM_EXITSIZEMOVE: let go. Carried to the screen's edge it may have been given a size there.
            if self.dragging and time.monotonic() >= self.calm:
                self.resized = True
            self.dragging = self.sizing = False
            return 0
        if message == 0x0024:   # WM_GETMINMAXINFO: how small the window may be pulled
            outer, inner = W.RECT(), W.RECT()
            GetWindowRect(hwnd, C.byref(outer))
            GetClientRect(hwnd, C.byref(inner))
            if inner.right:     # (also asked before the window has a size)
                least = C.cast(lparam, C.POINTER(MINMAXINFO)).contents.least
                least.x = (outer.right - outer.left) - inner.right + self.px(LEAST[0])
                least.y = (outer.bottom - outer.top) - inner.bottom + self.strip + self.px(LEAST[1])
            return 0
        if message == win32con.WM_PAINT:
            dc, paint = win32gui.BeginPaint(hwnd)
            self.draw(dc)
            win32gui.EndPaint(hwnd, paint)
            return 0
        if message == win32con.WM_PRINTCLIENT:
            self.draw(wparam)
            return 0
        if message == win32con.WM_ERASEBKGND:
            return 1
        if message in (win32con.WM_LBUTTONDOWN, win32con.WM_RBUTTONDOWN, win32con.WM_LBUTTONDBLCLK):
            x, y = self.point(lparam)
            if y < 0:           # the strip: a tab is chosen when it is pressed, the button does its work when let go
                found = self.over(x, y + self.strip) if message != win32con.WM_RBUTTONDOWN else None
                if found == 'out':
                    self.pressed = self.hover = 'out'
                    win32gui.SetCapture(hwnd)
                    self.strip_changed()
                elif found is not None:
                    self.put(t='select', hwnd=self.shown()[found][0])
                return 0
            win32gui.SetCapture(hwnd)
            self.put(t='rdown' if message == win32con.WM_RBUTTONDOWN else 'down', x=x, y=y)
            return 0
        if message in (win32con.WM_LBUTTONUP, win32con.WM_RBUTTONUP):
            x, y = self.point(lparam)
            win32gui.ReleaseCapture()
            if self.pressed:
                self.pressed = None
                self.strip_changed()
                if message == win32con.WM_LBUTTONUP and self.over(x, y + self.strip) == 'out':
                    self.take_out()
                return 0
            self.put(t='rup' if message == win32con.WM_RBUTTONUP else 'up', x=x, y=y)
            return 0
        if message == win32con.WM_MOUSEMOVE:
            x, y = self.point(lparam)
            over = self.over(x, y + self.strip) if y < 0 else None
            if over != self.hover:
                self.hover = over
                self.strip_changed()
                if over is not None:        # 2: tell when the mouse has left the window
                    TrackMouseEvent(C.byref(TRACKMOUSEEVENT(C.sizeof(TRACKMOUSEEVENT), 2, hwnd, 0)))
            now = time.monotonic()
            if y >= 0 and now - self.last_move >= 0.025:
                self.last_move = now
                self.put(t='move', x=x, y=y)
            return 0
        if message == 0x02A3:   # WM_MOUSELEAVE
            if self.hover is not None:
                self.hover = None
                self.strip_changed()
            return 0
        if message == 0x02E0:   # WM_DPICHANGED: moved to a screen with another scaling
            self.scale_to(wparam & 0xFFFF)
            self.calm = time.monotonic() + 0.5      # the bar changes its height with the scaling: not a size the user gave
            if self.frame:
                self.fit(self.frame[0], self.frame[1])
            win32gui.InvalidateRect(hwnd, None, False)
            return 0
        if message == win32con.WM_MOUSEWHEEL:
            x, y = win32gui.ScreenToClient(hwnd, (C.c_short(lparam & 0xFFFF).value, C.c_short((lparam >> 16) & 0xFFFF).value))
            self.put(t='wheel', x=x, y=y - self.strip, delta=C.c_short((wparam >> 16) & 0xFFFF).value)
            return 0
        if message == win32con.WM_KEYDOWN:
            control, shift = GetKeyState(0x11) < 0, GetKeyState(0x10) < 0
            if control and wparam == 0x56:
                text = self.clipboard_text().replace('\r\n', '\n').replace('\r', '\n').replace('\n', '\u2029')
                if text:
                    self.put(t='text', s=text[:5000])
            elif wparam == 0x0D and (shift or control):
                self.put(t='text', s='\u2029')
            elif wparam in KEYS and not control:
                self.downs.add(wparam)
                self.put(t='key', vk=wparam, down=True)
            return 0
        if message == win32con.WM_KEYUP:
            if wparam in self.downs:
                self.downs.discard(wparam)
                self.put(t='key', vk=wparam, down=False)
            return 0
        if message == win32con.WM_CHAR:
            if wparam >= 32 and wparam != 127 and GetKeyState(0x11) >= 0:
                self.put(t='text', s=chr(wparam) if wparam < 0xD800 or wparam > 0xDFFF else
                         bytes((wparam & 0xFF, wparam >> 8)).decode('utf-16-le', 'surrogatepass'))
            return 0
        if message == win32con.WM_DESTROY:
            self.note(time.monotonic(), last=True)
            self.shared.stop.set()
            win32gui.PostQuitMessage(0)
            return 0
        return win32gui.DefWindowProc(hwnd, message, wparam, lparam)


def main(arguments=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--desktop', default=workspace.NAME)
    parser.add_argument('--image', default=Path(workspace.state().get('exe') or 'KakaoTalkUI.exe').name)
    parser.add_argument('--quiet', action='store_true')
    parser.add_argument('--watch', action='store_true')
    parser.add_argument('--seconds', type=float, default=0)
    parser.add_argument('--state')
    parser.add_argument('--log')
    options = parser.parse_args(arguments)
    already = find() if options.desktop == workspace.NAME else 0
    if already:         # one view is enough
        if options.watch:       # opened by the program: the user's view is left as it is, also when put away
            return
        win32gui.ShowWindow(already, win32con.SW_RESTORE)       # the user asked to look inside: it comes up
        try:
            win32gui.SetForegroundWindow(already)
        except win32gui.error:
            pass
        return
    try:
        u.SetProcessDpiAwarenessContext(P(-4))      # sizes in real pixels, like the pictures
    except Exception:
        pass
    dialogs.identify()
    shared = Shared()
    Workspace(options, shared).start()
    View(options, shared).run()
    shared.stop.set()


def watch():
    """The view as the server opens it while an AI tool works."""
    main(['--watch'])


if __name__ == '__main__':
    main()
