"""KakaoTalk on the workspace desktop, shown on this screen as a live picture; clicks and typing go back to it.

    python dev/focus/ws_view.py [--desktop NAME] [--image KakaoTalkUI.exe] [--quiet] [--seconds N]
                                [--state file] [--log file]

One program, two threads. The window thread stays on the desktop this was started on. The workspace thread joins
the workspace desktop (a thread without windows may: SetThreadDesktop). Windows lets window messages and PrintWindow
work only inside one desktop, so that thread takes the pictures and posts the input there. Nothing is put into the
other program and no real key or mouse input is made.

--quiet    the window never becomes the front window and never takes the keyboard (for trials)
--seconds  close by itself after that long
--state    every second: counts and sizes as JSON (never a title or a picture)
--log      a line for every window of the program that appears or goes away there: class, size, seconds shown

Keys: text is typed as characters (as the tools do). Enter, Backspace, Tab, Esc, Delete and the arrow keys go as
keys. The other program cannot see a held Shift or Ctrl on a desktop that gets no real input, so Shift+Enter is
typed as a line break and Ctrl+V types the clipboard's text; other Ctrl combinations are dropped.
"""
import argparse
import ctypes as C
import json
import queue
import threading
import time
from ctypes import wintypes as W
from pathlib import Path

import win32api
import win32clipboard
import win32con
import win32gui

u = C.WinDLL('user32', use_last_error=True)
g = C.WinDLL('gdi32', use_last_error=True)
k = C.WinDLL('kernel32', use_last_error=True)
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

TAB = 30                       # height of the strip that lists the program's windows
CLASS = 'KakaoTalkUiMcpView'
MAIN_TITLES = {'카카오톡', 'KakaoTalk'}
SMALL = ('Popup', 'ToolTip', 'tooltips_class32', '#32768')        # menus, tips: drawn over a window, never a tab
SKIPPED = {'ConsoleWindowClass', 'PseudoConsoleWindow'}
KEYS = {0x0D, 0x08, 0x09, 0x1B, 0x2E, 0x25, 0x26, 0x27, 0x28, 0x24, 0x23, 0x21, 0x22}
EXTENDED = {0x2E, 0x25, 0x26, 0x27, 0x28, 0x24, 0x23, 0x21, 0x22}


class Win:
    def __init__(self, hwnd, kind, x, y, w, h, title=''):
        self.hwnd, self.kind, self.x, self.y, self.w, self.h, self.title = hwnd, kind, x, y, w, h, title

    @property
    def small(self):
        return any(part in self.kind for part in SMALL)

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
                rows.append(Win(hwnd, kind.value, box.left, box.top, box.right - box.left, box.bottom - box.top))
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

    def choose(self, rows):
        frames = [row for row in rows if not row.small and row.w >= 160 and row.h >= 100]
        known = {row.hwnd for row in frames}
        for row in frames:
            title = C.create_unicode_buffer(200)
            GetWindowTextW(row.hwnd, title, 200)
            row.title = title.value
        fresh = [row for row in frames if row.hwnd not in self.frames_before]
        if fresh and time.monotonic() < self.follow_until:
            self.selected = fresh[0].hwnd          # a window the user's own click just opened
        if self.selected not in known:
            main = [row for row in frames if row.title in MAIN_TITLES]
            self.selected = (main or frames or [Win(0, '', 0, 0, 0, 0)])[0].hwnd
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

    def keys_target(self):
        return self.keys_to if self.keys_to and IsWindow(self.keys_to) else self.selected

    def key(self, event):
        target, key = self.keys_target(), event['vk']
        if not target:
            return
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
            data = event['s'].encode('utf-16-le')
            for at in range(0, len(data), 2):
                self.post(target, 0x0102, data[at] | (data[at + 1] << 8), 1)

    def work(self):
        desktop = OpenDesktopW(self.options.desktop, 0, False, 0x10000000)
        if not desktop:
            raise OSError(f'the workspace desktop is not there (error {C.get_last_error()})')
        if not SetThreadDesktop(desktop):
            raise OSError(f'could not join the workspace desktop (error {C.get_last_error()})')
        self.screen = GetDC(None)
        self.frames_before, self.held_button = set(), 0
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
                elif kind in ('key',):
                    self.key(event)
                elif kind == 'text':
                    self.text(event)
                else:
                    self.mouse(event)
            if took_input:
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
                                self.shared.selected = self.selected
                                self.shared.seq += 1
                else:
                    self.layers = []
                    if self.shared.frame is not None:
                        with self.shared.lock:
                            self.shared.frame, self.shared.tabs, self.shared.selected = None, [], 0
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

    def run(self):
        klass = win32gui.WNDCLASS()
        klass.lpszClassName, klass.lpfnWndProc = CLASS, self.handle
        klass.hCursor = win32gui.LoadCursor(0, win32con.IDC_ARROW)
        klass.hInstance = win32api.GetModuleHandle(None)
        atom = win32gui.RegisterClass(klass)
        self.style = win32con.WS_OVERLAPPED | win32con.WS_CAPTION | win32con.WS_SYSMENU | win32con.WS_MINIMIZEBOX
        self.extended = win32con.WS_EX_NOACTIVATE if self.options.quiet else 0
        self.hwnd = win32gui.CreateWindowEx(self.extended, atom, '카카오톡 (작업 공간)', self.style, 80, 60, 420, 300,
                                            0, 0, klass.hInstance, None)
        self.shared.viewer = self.hwnd
        self.font = win32gui.GetStockObject(17)      # DEFAULT_GUI_FONT
        win32gui.ShowWindow(self.hwnd, win32con.SW_SHOWNOACTIVATE if self.options.quiet else win32con.SW_SHOW)
        SetTimer(self.hwnd, 1, 40, None)
        win32gui.PumpMessages()

    def put(self, **event):
        self.shared.events.put(event)

    def fit(self, width, height):
        outer, inner = W.RECT(), W.RECT()
        GetWindowRect(self.hwnd, C.byref(outer))
        GetClientRect(self.hwnd, C.byref(inner))
        extra_w = (outer.right - outer.left) - inner.right
        extra_h = (outer.bottom - outer.top) - inner.bottom
        if (inner.right, inner.bottom) != (width, height + TAB):
            SetWindowPos(self.hwnd, None, 0, 0, width + extra_w, height + TAB + extra_h, 0x0002 | 0x0004 | 0x0010)

    def draw(self, dc):
        box = W.RECT()
        GetClientRect(self.hwnd, C.byref(box))
        strip = win32gui.CreateSolidBrush(win32api.RGB(45, 45, 48))
        chosen = win32gui.CreateSolidBrush(win32api.RGB(254, 229, 0))
        win32gui.FillRect(dc, (0, 0, box.right, TAB), strip)
        old_font = win32gui.SelectObject(dc, self.font)
        win32gui.SetBkMode(dc, win32con.TRANSPARENT)
        each = min(170, max(60, box.right // max(1, len(self.tabs))))
        for index, (hwnd, title) in enumerate(self.tabs):
            cell = (index * each + 2, 3, (index + 1) * each - 2, TAB - 3)
            if hwnd == self.selected:
                win32gui.FillRect(dc, cell, chosen)
            win32gui.SetTextColor(dc, win32api.RGB(20, 20, 20) if hwnd == self.selected else win32api.RGB(230, 230, 230))
            win32gui.DrawText(dc, title or '(창)', -1, (cell[0] + 6, cell[1], cell[2] - 4, cell[3]),
                              win32con.DT_SINGLELINE | win32con.DT_VCENTER | win32con.DT_END_ELLIPSIS | win32con.DT_NOPREFIX)
        win32gui.SelectObject(dc, old_font)
        win32gui.DeleteObject(strip)
        win32gui.DeleteObject(chosen)
        if self.frame:
            width, height, data = self.frame
            header = BITMAPINFOHEADER(C.sizeof(BITMAPINFOHEADER), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
            SetDIBitsToDevice(dc, 0, TAB, width, height, 0, 0, 0, height, data, C.byref(header), 0)
        else:
            empty = win32gui.CreateSolidBrush(win32api.RGB(30, 30, 30))
            win32gui.FillRect(dc, (0, TAB, box.right, box.bottom), empty)
            win32gui.DeleteObject(empty)
            win32gui.SetTextColor(dc, win32api.RGB(220, 220, 220))
            note = self.shared.error or '작업 공간에 카카오톡 창이 없습니다'
            win32gui.DrawText(dc, note, -1, (10, TAB + 10, box.right - 10, box.bottom - 10), win32con.DT_WORDBREAK)

    def point(self, lparam):
        return C.c_short(lparam & 0xFFFF).value, C.c_short((lparam >> 16) & 0xFFFF).value - TAB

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
            if self.shared.seq != self.shown_seq:
                with self.shared.lock:
                    self.shown_seq, self.frame = self.shared.seq, self.shared.frame
                    self.tabs, self.selected = list(self.shared.tabs), self.shared.selected
                if self.frame:
                    self.fit(self.frame[0], self.frame[1])
                win32gui.InvalidateRect(hwnd, None, False)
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
            if y < 0:
                each = min(170, max(60, win32gui.GetClientRect(hwnd)[2] // max(1, len(self.tabs))))
                if message != win32con.WM_RBUTTONDOWN and x // each < len(self.tabs):
                    self.put(t='select', hwnd=self.tabs[x // each][0])
                return 0
            win32gui.SetCapture(hwnd)
            self.put(t='rdown' if message == win32con.WM_RBUTTONDOWN else 'down', x=x, y=y)
            return 0
        if message in (win32con.WM_LBUTTONUP, win32con.WM_RBUTTONUP):
            x, y = self.point(lparam)
            win32gui.ReleaseCapture()
            self.put(t='rup' if message == win32con.WM_RBUTTONUP else 'up', x=x, y=y)
            return 0
        if message == win32con.WM_MOUSEMOVE:
            now = time.monotonic()
            if now - self.last_move >= 0.025:
                self.last_move = now
                x, y = self.point(lparam)
                if y >= 0:
                    self.put(t='move', x=x, y=y)
            return 0
        if message == win32con.WM_MOUSEWHEEL:
            x, y = win32gui.ScreenToClient(hwnd, (C.c_short(lparam & 0xFFFF).value, C.c_short((lparam >> 16) & 0xFFFF).value))
            self.put(t='wheel', x=x, y=y - TAB, delta=C.c_short((wparam >> 16) & 0xFFFF).value)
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
            self.shared.stop.set()
            win32gui.PostQuitMessage(0)
            return 0
        return win32gui.DefWindowProc(hwnd, message, wparam, lparam)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--desktop', default='KakaoTalkUiMcpWorkspace')
    parser.add_argument('--image', default='KakaoTalkUI.exe')
    parser.add_argument('--quiet', action='store_true')
    parser.add_argument('--seconds', type=float, default=0)
    parser.add_argument('--state')
    parser.add_argument('--log')
    options = parser.parse_args()
    try:
        u.SetProcessDpiAwarenessContext(P(-4))      # sizes in real pixels, like the pictures
    except Exception:
        pass
    shared = Shared()
    Workspace(options, shared).start()
    View(options, shared).run()
    shared.stop.set()


if __name__ == '__main__':
    main()
