"""The button: an icon in the notification area (next to the clock).

    pythonw -m kakao_mcp --tray

It shows where KakaoTalk is, puts it in the workspace and takes it out, opens the settings window and the
view, and tells about new messages while KakaoTalk is in the workspace (where its own notices are not seen).
It needs no AI tool. One per Windows user: a second start ends at once.

The icon is the mark of looks.py: solid on the user's screen, a ghost on the hidden one (with a red dot when
a room in view has unread messages), grey when KakaoTalk is not running. While KakaoTalk is being moved it goes
back and forth between the first two.
"""
import ctypes
import re
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

from . import desktops, dialogs, workspace

MUTEX = 'Local\\KakaoTalkUiMcpTray'
WINDOW_CLASS = 'KakaoTalkUiMcpTray'
WM_ICON = 0x0400 + 20           # WM_USER + 20: the icon tells about the mouse
WM_NEWS = 0x8000 + 1            # WM_APP + 1: a worker thread has something for the icon
HIDE_SHOW, VIEW, SETTINGS, QUIT = 1, 2, 3, 9        # commands; another program may post them as WM_COMMAND
HIDE, SHOW = 4, 5                                   # the menu's first line: what it says, not "the other place"
VERBS = {HIDE_SHOW: 'toggle', HIDE: 'hide', SHOW: 'show'}
LOOK_EVERY, UNREAD_EVERY = 3, 15                    # seconds
BEAT = 500                                          # milliseconds between the two pictures while KakaoTalk is moved
# The settings window's controls. Another program may read and set the first five.
NORMAL, HIDDEN, CODE, STATE, FORGET, WATCH = 100, 101, 102, 103, 104, 105
MARK, HEADING, LEAD, PLACE, NOTE_NORMAL, NOTE_HIDDEN, LOCK, NOTE_CODE = range(110, 118)


# ---------------------------------------------------------------- what to say

def news(known, rows):
    """(what to tell or None, what is known now). known: {title: unread count} from the looks before, None at
    the first look. The list shows only its top rows, so a room that is not in view keeps its count."""
    now = {str(row.get('title')): int(row.get('unread') or 0) for row in rows}
    if known is None:
        return None, now
    risen = [(title, count - known.get(title, 0)) for title, count in now.items() if count > known.get(title, 0)]
    merged = {**known, **now}
    if not risen:
        return None, merged
    return {'rooms': [title for title, _ in risen], 'messages': sum(more for _, more in risen)}, merged


def unread_in(rows):
    """True when a room among the rows in view has unread messages (the red dot)."""
    return any(int(row.get('unread') or 0) > 0 for row in rows)


def notice(found, korean):
    """(title, text) of the notice for news()."""
    rooms, count = found['rooms'], found['messages']
    others = len(rooms) - 1
    if korean:
        return f'카카오톡 새 메시지 {count}개', rooms[0] + (f' 외 {others}곳' if others else '')
    return f"KakaoTalk: {count} new message{'' if count == 1 else 's'}", rooms[0] + (f' and {others} more' if others else '')


def tip(place, moving, korean, unread=False):
    if korean:
        said = '옮기는 중…' if moving else {'workspace': '숨김', 'normal': '카카오톡이 내 화면에 있음'}.get(place, '카카오톡이 꺼져 있음')
        more = ' · 새 메시지 있음'
    else:
        said = 'moving…' if moving else {'workspace': 'hidden', 'normal': 'KakaoTalk is on your screen'}.get(place, 'KakaoTalk is not running')
        more = ' · unread messages'
    return f'{dialogs.name(korean)} · {said}' + (more if unread and place == 'workspace' and not moving else '')


def menu_lines(place, moving):
    """The menu, top to bottom: (command, label, sign, greyed) or None for a line between. The first line says
    what it does and does that, also when KakaoTalk was moved (by an AI tool) while the menu was open."""
    there = place == 'workspace'
    lines = [(SHOW if there else HIDE, 'show' if there else 'hide', 'out' if there else 'hide', bool(moving) or place == 'off')]
    if there:
        lines.append((VIEW, 'view', 'view', False))
    return lines + [None, (SETTINGS, 'settings', 'settings', False), (QUIT, 'quit', 'quit', False)]


def picture(place, moving, unread, beat=0):
    """(state of the mark, red dot) for the icon."""
    if moving:
        return ('workspace' if beat % 2 else 'normal'), False
    if place == 'workspace':
        return 'workspace', bool(unread)
    return ('normal' if place == 'normal' else 'off'), False


def code_fits(code):
    """A lock code is 4 to 8 digits; nothing typed leaves the kept one as it is."""
    return not code or bool(re.fullmatch(r'[0-9]{4,8}', code))


def keep_words(text, width, measure):
    """The text with line breaks at spaces only, each line as wide as fits (measure(text) is its width).
    Windows breaks a Korean line in the middle of a word."""
    lines, line = [], ''
    for word in text.split(' '):
        longer = f'{line} {word}' if line else word
        if line and measure(longer) > width:
            lines.append(line)
            line = word
        else:
            line = longer
    return '\n'.join(lines + [line])


TEXT = {
    True: {'show': '카카오톡 꺼내기', 'hide': '카카오톡 숨기기', 'view': 'Workspace 들여다보기', 'settings': '설정…',
           'quit': '아이콘 닫기', 'title': '카카오톡 Workspace 설정',
           'heading': '카카오톡 Workspace', 'lead': 'AI 도구가 일하는 동안 카카오톡을 어디에 둘지 정합니다.',
           'place': '카카오톡을 둘 곳',
           'normal': '내 화면',
           'normal_note': '지금처럼 씁니다. AI 도구가 일할 때 카카오톡 창이 잠깐 앞으로 나올 수 있습니다.',
           'hidden': 'Workspace (숨긴 화면)',
           'hidden_note': 'AI 도구가 일할 때 카카오톡 창이 앞으로 나오지 않습니다. AI 도구가 일을 시작하면 카카오톡을 '
                          '한 번 껐다 켜서 Workspace로 옮깁니다. 꺼내 둔 카카오톡도 AI 도구가 다음에 일할 때 다시 '
                          '옮깁니다(카카오톡을 직접 쓰는 중이면 그대로 둡니다).',
           'watch': 'AI 도구가 일하는 동안 Workspace 창 띄워서 보여 주기',
           'lock': '카카오톡 잠금모드 암호',
           'kept': '저장되어 있습니다', 'none': '저장된 암호가 없습니다', 'typing': '숫자 4~8자리',
           'ready': '확인을 누르면 저장합니다', 'bad': '숫자 4~8자리로 넣어 주세요',
           'cue_kept': '새 암호', 'cue_none': '숫자 4~8자리', 'forget': '저장된 암호 지우기',
           'code_note': '잠금모드를 쓸 때만 넣습니다. AI 도구가 일할 때 잠금 화면이 떠 있으면 대신 풀어 줍니다. '
                        '이 Windows 계정만 풀 수 있게 암호화해서 이 PC에만 둡니다.',
           'ok': '확인', 'cancel': '취소'},
    False: {'show': 'Take KakaoTalk out', 'hide': 'Hide KakaoTalk', 'view': 'Look into the Workspace', 'settings': 'Settings…',
            'quit': 'Close this icon', 'title': 'KakaoTalk Workspace settings',
            'heading': 'KakaoTalk Workspace', 'lead': 'Where KakaoTalk is kept while an AI tool works.',
            'place': 'Keep KakaoTalk on',
            'normal': 'My screen',
            'normal_note': 'As it is now. KakaoTalk windows may come in front for a moment while an AI tool works.',
            'hidden': 'The Workspace (a hidden screen)',
            'hidden_note': 'KakaoTalk windows no longer come in front while an AI tool works. When an AI tool '
                           'starts work, KakaoTalk is closed once and started in the Workspace. KakaoTalk you took '
                           'out is moved there again the next time an AI tool works (not while you are using it).',
            'watch': 'Show the Workspace window while an AI tool works',
            'lock': 'KakaoTalk lock mode code',
            'kept': 'A code is kept', 'none': 'No code is kept', 'typing': '4 to 8 digits',
            'ready': 'OK keeps this code', 'bad': 'Type 4 to 8 digits',
            'cue_kept': 'New code', 'cue_none': '4 to 8 digits', 'forget': 'Forget the kept code',
            'code_note': 'Only for lock mode: a lock screen that is up when an AI tool works is opened for you. '
                         'Kept on this PC, readable by this Windows account only.',
            'ok': 'OK', 'cancel': 'Cancel'},
}


# ---------------------------------------------------------------- starting and finding it

def _part(part, call='main'):
    """The command for another window of this program: the same copy of this package, in the bundle's own copy
    of Python's windowless program (dialogs.PROGRAM) where there is one. Run from source there is none: then
    pythonw.exe, and Windows calls what it shows "Python"."""
    program = Path(sys.executable)
    own, windowless = program.with_name(dialogs.PROGRAM), program.with_name('pythonw.exe')
    code = f'import sys; sys.path.insert(0, sys.argv.pop(1)); from kakao_mcp import {part}; {part}.{call}()'
    return [str(own if own.exists() else windowless if windowless.exists() else program),
            *(['-X', 'utf8'] if sys.flags.utf8_mode else []), '-c', code, str(Path(__file__).resolve().parent.parent)]


def running():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenMutexW.restype = ctypes.c_void_p
    kernel.OpenMutexW.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_wchar_p]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenMutexW(0x00100000, False, MUTEX)
    if handle:
        kernel.CloseHandle(handle)
    return bool(handle)


def ensure():
    """Start the button unless it is there. The server does this when it hides KakaoTalk, so that there is
    always something on the screen that says where KakaoTalk went and brings it back."""
    if running():
        return False
    desktops.start(_part('tray'), leave_job=True).close()
    return True


def stop(wait=5.0):
    """Close the button (the uninstaller, before the files go)."""
    import win32con
    import win32gui
    try:
        win32gui.PostMessage(win32gui.FindWindow(WINDOW_CLASS, None), win32con.WM_COMMAND, QUIT, 0)
    except win32gui.error:
        return not running()
    deadline = time.monotonic() + wait
    while running() and time.monotonic() < deadline:
        time.sleep(0.1)
    return not running()


# ---------------------------------------------------------------- the settings window

def settings_form(text, kept):
    """The window as Windows wants it described: [the window, a row for each control]. Places are in the units
    of dialogs (they grow with the font). Top: the mark and what this is about; then where KakaoTalk is kept, as
    one choice of two; then the lock code; at the bottom a band with the two buttons."""
    import win32con as c
    child = c.WS_CHILD | c.WS_VISIBLE
    stop_here = child | c.WS_TABSTOP
    width, left = 252, 14
    inner = width - 2 * left
    rows = [['STATIC', '', MARK, (left, 12, 20, 20), child | c.SS_ICON],
            ['STATIC', text['heading'], HEADING, (left + 28, 10, inner - 28, 14), child],
            ['STATIC', text['lead'], LEAD, (left + 28, 25, inner - 28, 8), child]]
    y = 48
    rows.append(['STATIC', text['place'], PLACE, (left, y, inner, 10), child])
    y += 14
    rows.append(['BUTTON', text['normal'], NORMAL, (left, y, inner, 11), stop_here | c.WS_GROUP | c.BS_AUTORADIOBUTTON])
    y += 12
    rows.append(['STATIC', text['normal_note'], NOTE_NORMAL, (left + 12, y, inner - 12, 16), child])
    y += 23
    rows.append(['BUTTON', text['hidden'], HIDDEN, (left, y, inner, 11), child | c.BS_AUTORADIOBUTTON])
    y += 12
    rows.append(['STATIC', text['hidden_note'], NOTE_HIDDEN, (left + 12, y, inner - 12, 24), child])
    y += 28
    rows.append(['BUTTON', text['watch'], WATCH, (left + 12, y, inner - 12, 11), stop_here | c.BS_AUTOCHECKBOX])
    y += 22
    rows.append(['STATIC', text['lock'], LOCK, (left, y, inner, 10), child | c.WS_GROUP])
    y += 14
    rows.append(['EDIT', '', CODE, (left, y, 64, 13),
                 stop_here | c.WS_BORDER | c.ES_PASSWORD | c.ES_NUMBER | c.ES_AUTOHSCROLL])
    rows.append(['STATIC', '', STATE, (left + 70, y + 2, inner - 70, 10), child])
    y += 19
    rows.append(['STATIC', text['code_note'], NOTE_CODE, (left, y, inner, 24), child])
    y += 30
    if kept:
        rows.append(['BUTTON', text['forget'], FORGET, (left, y, inner, 11), stop_here | c.BS_AUTOCHECKBOX])
        y += 14
    y += 6                      # from here down: the band with the buttons
    rows.append(['BUTTON', text['ok'], c.IDOK, (width - left - 108, y + 8, 52, 14), stop_here | c.WS_GROUP | c.BS_DEFPUSHBUTTON])
    rows.append(['BUTTON', text['cancel'], c.IDCANCEL, (width - left - 52, y + 8, 52, 14), stop_here])
    window = [text['title'], (0, 0, width, y + 30), c.WS_POPUP | c.WS_VISIBLE | c.WS_CAPTION | c.WS_SYSMENU | c.DS_SETFONT
              | c.DS_MODALFRAME | c.DS_CENTER | c.DS_SETFOREGROUND, None, (9, 'Segoe UI')]
    return [window] + rows


def settings_window(korean=None, parent=0):
    """Ask where KakaoTalk is to work and for the lock code. True when something was saved."""
    import win32api
    import win32con as c
    import win32gui
    dialogs.crisp()
    dialogs.identify()
    text = TEXT[workspace._korean() if korean is None else bool(korean)]
    kept = bool(workspace.lock_code({}))
    form = settings_form(text, kept)
    rgb = win32api.RGB
    white, band, edge = (win32gui.CreateSolidBrush(colour) for colour in (rgb(255, 255, 255), rgb(243, 243, 243), rgb(223, 223, 223)))
    ink, quiet, good, wrong = rgb(26, 26, 26), rgb(96, 96, 96), rgb(16, 124, 16), rgb(196, 43, 28)
    look = {'state': 'kept' if kept else 'none', 'band': 0, 'fonts': []}

    def item(hwnd, ident):
        return win32gui.GetDlgItem(hwnd, ident)

    def checked(hwnd, ident):
        return win32gui.SendMessage(item(hwnd, ident), c.BM_GETCHECK, 0, 0) == 1

    def say(hwnd, state):
        look['state'] = state
        win32gui.SetWindowText(item(hwnd, STATE), text[state])

    def font(hwnd, idents, taller=1.0):
        described = win32gui.GetObject(win32gui.SendMessage(hwnd, c.WM_GETFONT, 0, 0))
        described.lfHeight, described.lfWeight = round(described.lfHeight * taller), 700
        made = win32gui.CreateFontIndirect(described)
        look['fonts'].append(made)              # deleted with the object: keep it while the window is there
        for ident in idents:
            win32gui.SendMessage(item(hwnd, ident), c.WM_SETFONT, int(made), 1)

    def reflow(hwnd):
        """The notes are broken between words and made as tall as their lines; what is below a note moves by
        what that changed, and so does the window's lower edge. No text is cut off at any size of the font."""
        dc = win32gui.GetDC(hwnd)
        before = win32gui.SelectObject(dc, win32gui.SendMessage(hwnd, c.WM_GETFONT, 0, 0))
        shift = 0
        for row in form[1:]:
            control = item(hwnd, row[2])
            box = win32gui.GetWindowRect(control)
            (left, top), (right, bottom) = win32gui.ScreenToClient(hwnd, box[:2]), win32gui.ScreenToClient(hwnd, box[2:])
            height = bottom - top
            if row[2] in (LEAD, NOTE_NORMAL, NOTE_HIDDEN, NOTE_CODE):
                broken = keep_words(row[1], right - left, lambda words: win32gui.GetTextExtentPoint32(dc, words)[0])
                win32gui.SetWindowText(control, broken)
                needed = win32gui.DrawText(dc, broken, -1, (0, 0, right - left, 0), c.DT_CALCRECT | c.DT_NOPREFIX)[0]
                win32gui.MoveWindow(control, left, top + shift, right - left, needed, False)
                shift += needed - height
            elif shift:
                win32gui.MoveWindow(control, left, top + shift, right - left, height, False)
        win32gui.SelectObject(dc, before)
        win32gui.ReleaseDC(hwnd, dc)
        look['band'] += shift
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        win32gui.MoveWindow(hwnd, left, top - shift // 2, right - left, bottom - top + shift, False)

    def handle(hwnd, message, wparam, lparam):
        if message == c.WM_INITDIALOG:
            scale = dialogs.dpi(hwnd) / 96
            win32gui.SendMessage(item(hwnd, MARK), 0x0170, dialogs.icon('normal', round(32 * scale), 'light'), 0)       # STM_SETICON
            dialogs.brand(hwnd)
            dialogs.taskbar(hwnd, _part('tray', 'settings_window'))
            font(hwnd, [HEADING], 1.45)
            font(hwnd, [PLACE, LOCK])
            where = wintypes.RECT(0, form[0][1][3] - 30, 0, 0)
            ctypes.windll.user32.MapDialogRect(wintypes.HWND(hwnd), ctypes.byref(where))
            look['band'] = where.top
            reflow(hwnd)
            hidden = workspace.wanted({}) == 'hidden'
            win32gui.SendMessage(item(hwnd, HIDDEN if hidden else NORMAL), c.BM_SETCHECK, 1, 0)
            win32gui.SendMessage(item(hwnd, WATCH), c.BM_SETCHECK, 1 if workspace.watching({}) else 0, 0)
            win32gui.SendMessage(item(hwnd, CODE), c.EM_SETLIMITTEXT, 8, 0)
            win32gui.SendMessage(item(hwnd, CODE), 0x1501, 1, text['cue_kept' if kept else 'cue_none'])     # EM_SETCUEBANNER
            say(hwnd, look['state'])
            return True
        if message == c.WM_ERASEBKGND:          # white, and a grey band at the bottom for the buttons
            _, _, right, bottom = win32gui.GetClientRect(hwnd)
            win32gui.FillRect(wparam, (0, 0, right, look['band']), white)
            win32gui.FillRect(wparam, (0, look['band'], right, look['band'] + 1), edge)
            win32gui.FillRect(wparam, (0, look['band'] + 1, right, bottom), band)
            return 1
        if message in (c.WM_CTLCOLORSTATIC, c.WM_CTLCOLORBTN):
            ident = win32gui.GetDlgCtrlID(lparam)
            win32gui.SetBkMode(wparam, c.TRANSPARENT)
            if ident in (c.IDOK, c.IDCANCEL):
                return int(band)
            colour = ink
            if ident in (LEAD, NOTE_NORMAL, NOTE_HIDDEN, NOTE_CODE):
                colour = quiet
            elif ident == STATE:
                colour = {'kept': good, 'bad': wrong}.get(look['state'], quiet)
            win32gui.SetTextColor(wparam, colour)
            return int(white)
        if message == c.WM_CLOSE:
            win32gui.EndDialog(hwnd, 0)
            return True
        if message != c.WM_COMMAND:
            return False
        ident, what = wparam & 0xFFFF, (wparam >> 16) & 0xFFFF
        if ident == CODE and what == c.EN_CHANGE:
            code = win32gui.GetWindowText(item(hwnd, CODE))
            say(hwnd, ('kept' if kept else 'none') if not code else 'ready' if code_fits(code) else 'typing')
        elif ident == c.IDCANCEL:
            win32gui.EndDialog(hwnd, 0)
        elif ident == c.IDOK:
            code = win32gui.GetWindowText(item(hwnd, CODE)).strip()
            if not code_fits(code):             # said next to the field, which gets the keyboard back
                say(hwnd, 'bad')
                win32gui.SetFocus(item(hwnd, CODE))
                win32gui.SendMessage(item(hwnd, CODE), c.EM_SETSEL, 0, -1)
                return True
            forget = kept and checked(hwnd, FORGET)
            workspace.save_settings(screen='hidden' if checked(hwnd, HIDDEN) else 'normal',
                                    lock_code=code or ('' if forget else None), watch=checked(hwnd, WATCH))
            win32gui.EndDialog(hwnd, 1)
        return True

    return win32gui.DialogBoxIndirect(win32api.GetModuleHandle(None), form, parent, handle) == 1


# ---------------------------------------------------------------- the icon

class Tray:
    def __init__(self):
        import win32api
        import win32con
        import win32gui
        self.gui, self.con, self.api = win32gui, win32con, win32api
        self.korean = workspace._korean()
        self.text = TEXT[self.korean]
        self.place, self.moving, self.known, self.pending = 'off', None, None, None
        self.unread, self.beat, self.asking = False, 0, False
        self.size = win32api.GetSystemMetrics(49) or 16            # SM_CXSMICON: the size of an icon next to the clock
        self.light = dialogs.taskbar_is_light()
        window = win32gui.WNDCLASS()
        window.hInstance = win32api.GetModuleHandle(None)
        window.lpszClassName = WINDOW_CLASS
        window.lpfnWndProc = {WM_ICON: self.on_icon, WM_NEWS: self.on_news, win32con.WM_COMMAND: self.on_command,
                              win32con.WM_DESTROY: self.on_destroy, win32con.WM_TIMER: self.on_timer,
                              win32con.WM_SETTINGCHANGE: self.on_setting,
                              win32gui.RegisterWindowMessage('TaskbarCreated'): self.on_taskbar}
        win32gui.RegisterClass(window)
        self.hwnd = win32gui.CreateWindow(WINDOW_CLASS, dialogs.name(self.korean), 0, 0, 0, 0, 0, 0, 0, window.hInstance, None)
        try:
            self.place = workspace.place()
        except Exception:
            pass
        self.draw(win32gui.NIM_ADD)
        threading.Thread(target=self.watch, daemon=True).start()

    def draw(self, how=None, balloon=None):
        gui = self.gui
        state, dot = picture(self.place, self.moving, self.unread, self.beat)
        entry = (self.hwnd, 0, gui.NIF_ICON | gui.NIF_MESSAGE | gui.NIF_TIP, WM_ICON,
                 dialogs.icon(state, self.size, 'light' if self.light else 'dark', dot),
                 tip(self.place, self.moving, self.korean, self.unread))
        if balloon:     # 4: NIIF_USER, the notice shows this icon and not Windows' "i"
            entry = (entry[0], entry[1], entry[2] | gui.NIF_INFO, *entry[3:], balloon[1][:255], 10, balloon[0][:63], 4)
        try:
            gui.Shell_NotifyIcon(gui.NIM_MODIFY if how is None else how, entry)
        except gui.error:
            pass        # no taskbar right now (Explorer is restarting): "TaskbarCreated" comes when there is one

    def tell(self):
        self.gui.PostMessage(self.hwnd, WM_NEWS, 0, 0)

    def on_taskbar(self, hwnd, message, wparam, lparam):
        self.draw(self.gui.NIM_ADD)
        return 0

    def on_setting(self, hwnd, message, wparam, lparam):
        light = dialogs.taskbar_is_light()      # the user changed Windows' colours: the icon follows the taskbar
        if light != self.light:
            self.light = light
            self.draw()
        return 0

    def on_timer(self, hwnd, message, wparam, lparam):
        if self.moving:
            self.beat += 1
            self.draw()
        else:
            ctypes.windll.user32.KillTimer(wintypes.HWND(self.hwnd), 1)
        return 0

    def on_news(self, hwnd, message, wparam, lparam):
        balloon, self.pending = self.pending, None
        self.draw(balloon=balloon)
        return 0

    def on_destroy(self, hwnd, message, wparam, lparam):
        try:
            self.gui.Shell_NotifyIcon(self.gui.NIM_DELETE, (self.hwnd, 0))
        except self.gui.error:
            pass
        workspace.backend.close()
        self.gui.PostQuitMessage(0)
        return 0

    def on_icon(self, hwnd, message, wparam, lparam):
        con = self.con
        if lparam in (con.WM_LBUTTONUP, con.WM_RBUTTONUP):
            self.menu()
        elif lparam == 0x0405 and self.place == 'workspace':      # NIN_BALLOONUSERCLICK: the notice was pressed
            self.command(VIEW)
        return 0

    def on_command(self, hwnd, message, wparam, lparam):
        self.command(wparam & 0xFFFF)
        return 0

    def menu(self):
        """What can be done now, the first line in bold: it is what a press on the icon is mostly for."""
        import win32gui_struct
        gui, con = self.gui, self.con
        lines = menu_lines(self.place, self.moving)
        menu, kept = gui.CreatePopupMenu(), []
        size = round(16 * dialogs.dpi() / 96)
        for position, line in enumerate(lines):
            if line is None:
                described, more = win32gui_struct.PackMENUITEMINFO(fType=con.MFT_SEPARATOR)
            else:
                ident, label, sign, grey = line
                drawn = dialogs.sign(sign, size, self.api.GetSysColor(con.COLOR_GRAYTEXT if grey else con.COLOR_MENUTEXT))
                described, more = win32gui_struct.PackMENUITEMINFO(text=self.text[label], wID=ident, hbmpItem=drawn or None,
                                                                   fState=con.MFS_GRAYED if grey else con.MFS_ENABLED)
            kept.append(more)
            gui.InsertMenuItem(menu, position, True, described)
        gui.SetMenuDefaultItem(menu, lines[0][0], False)
        x, y = gui.GetCursorPos()
        try:
            gui.SetForegroundWindow(self.hwnd)      # or the menu stays open when the user clicks elsewhere
        except gui.error:
            pass
        chosen = gui.TrackPopupMenu(menu, con.TPM_LEFTALIGN | con.TPM_RIGHTBUTTON | con.TPM_RETURNCMD | con.TPM_NONOTIFY,
                                    x, y, 0, self.hwnd, None)
        gui.PostMessage(self.hwnd, con.WM_NULL, 0, 0)
        gui.DestroyMenu(menu)
        self.command(chosen)

    def command(self, chosen):
        if chosen in VERBS:
            self.move(VERBS[chosen])
        elif chosen == VIEW:
            subprocess.Popen(_part('view'), close_fds=True, creationflags=0x08000000)
        elif chosen == SETTINGS:
            self.settings()
        elif chosen == QUIT:
            self.gui.DestroyWindow(self.hwnd)

    def settings(self):
        if self.asking:         # the window is open already: bring it up
            try:
                self.gui.SetForegroundWindow(self.gui.FindWindow('#32770', self.text['title']))
            except self.gui.error:
                pass
            return
        self.asking = True
        try:
            settings_window(self.korean)
        finally:
            self.asking = False

    def move(self, verb):
        if self.moving:
            return
        self.moving, self.beat = verb, 0
        self.draw()
        ctypes.windll.user32.SetTimer(wintypes.HWND(self.hwnd), 1, BEAT, None)

        def work():
            try:
                workspace.button(verb)
            finally:
                try:
                    self.place = workspace.place()
                except Exception:
                    pass
                self.moving, self.known, self.unread = None, None, False
                self.tell()

        threading.Thread(target=work, daemon=True).start()

    def watch(self):
        """Where KakaoTalk is, and while it is on the workspace: has a room got more unread messages?"""
        looked = 0.0
        while True:
            time.sleep(LOOK_EVERY)
            if self.moving:
                continue
            try:
                spot = workspace.place()
                if spot != self.place:
                    self.place = spot
                    self.tell()
                if spot != 'workspace':
                    if self.unread:
                        self.unread = False
                        self.tell()
                    self.known = None
                    workspace.backend.close()
                    continue
                if time.monotonic() - looked < UNREAD_EVERY:
                    continue
                looked = time.monotonic()
                seen = workspace.backend.call('__unread__', {}, 30)
                if seen.get('shown') and not self.moving:
                    rows = seen.get('rows') or []
                    found, self.known = news(self.known, rows)
                    if found:
                        self.pending = notice(found, self.korean)
                    if found or unread_in(rows) != self.unread:
                        self.unread = unread_in(rows)
                        self.tell()
            except Exception:
                continue        # KakaoTalk is busy, starting or exiting: look again next time


def main():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    held = kernel.CreateMutexW(None, False, MUTEX)
    if not held or ctypes.get_last_error() == 183:      # ERROR_ALREADY_EXISTS: the button is there
        return
    if sys.stderr is None:
        import os
        sys.stderr = open(os.devnull, 'w', encoding='utf-8')
    dialogs.crisp()
    dialogs.identify()          # or the notices are headed "Python"
    tray = Tray()
    tray.gui.PumpMessages()
