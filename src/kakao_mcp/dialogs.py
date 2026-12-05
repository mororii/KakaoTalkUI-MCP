"""What the program shows a person outside of its own windows: questions whose buttons say what they do, and
the pieces its windows share (the name Windows knows the program by, sharp drawing on scaled screens, the mark
as an icon, signs for menu lines).
"""
import ctypes
import subprocess
from ctypes import wintypes
from pathlib import Path

from . import looks

APP_ID = 'KakaoTalkUI.MCP.Workspace'        # how Windows tells this program's windows and notices from other programs'
# The bundle's copy of pythonw.exe that the windows of this program run in (tools/brand_exe.py): Windows names a
# program's notices and its taskbar button after the file they come from, and that would be "Python".
PROGRAM = 'KakaoTalkWorkspace.exe'
user = ctypes.WinDLL('user32', use_last_error=True)
gdi = ctypes.WinDLL('gdi32', use_last_error=True)
P = ctypes.c_void_p


def _function(library, name, result, *arguments):
    function = getattr(library, name)
    function.restype, function.argtypes = result, list(arguments)
    return function


# ---------------------------------------------------------------- the name

def name(korean=None):
    """What the user sees this called: on its windows, on the taskbar and on its notices."""
    if korean is None:
        from . import workspace
        korean = workspace._korean()
    return '카카오톡 Workspace' if korean else 'KakaoTalk Workspace'


def identity(korean=None):
    """What Windows is told about the program for its notices. Without it they are headed "Python", which is
    the program this one runs in."""
    return {'DisplayName': name(korean), 'IconUri': str(Path(__file__).with_name('button.png'))}


def _name_process(app_id):
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(app_id))


def identify():
    """From now on this process is "카카오톡 Workspace" to Windows and not "Python": the heading and picture of its
    notices, and a taskbar button of its own. To be called before the first window."""
    import winreg
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, 'Software\\Classes\\AppUserModelId\\' + APP_ID) as key:
            for value, data in identity().items():
                winreg.SetValueEx(key, value, 0, winreg.REG_SZ, data)
    except OSError:
        pass            # the notices keep Python's name; everything else works
    try:
        _name_process(APP_ID)
    except (AttributeError, OSError):
        pass


def taskbar_facts(command):
    """What the taskbar is told about a window: whose it is, and the name, picture and command of its button
    (the name is seen when the button is pressed with the right mouse button; the command starts the window
    again from there, or when the button was pinned)."""
    return {'id': APP_ID, 'name': name(), 'command': subprocess.list2cmdline(command),
            'icon': str(Path(__file__).with_name('button.ico')) + ',0'}


def taskbar(hwnd, command):
    """The window's taskbar button gets the program's name and mark instead of Python's."""
    try:
        from win32com.propsys import propsys, pscon
        facts = taskbar_facts(command)
        store = propsys.SHGetPropertyStoreForWindow(hwnd, propsys.IID_IPropertyStore)
        for key, value in ((pscon.PKEY_AppUserModel_ID, facts['id']),
                           (pscon.PKEY_AppUserModel_RelaunchCommand, facts['command']),
                           (pscon.PKEY_AppUserModel_RelaunchDisplayNameResource, facts['name']),
                           (pscon.PKEY_AppUserModel_RelaunchIconResource, facts['icon'])):
            store.SetValue(key, propsys.PROPVARIANTType(value))
        store.Commit()
    except Exception:
        pass            # the window still shows its own icon there; only the button's name stays Python's


def brand(hwnd):
    """The mark in a window's title bar and on its taskbar button."""
    send = _function(user, 'SendMessageW', ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    scale = dpi(hwnd) / 96
    for which, size in ((0, 16), (1, 32)):
        send(hwnd, 0x0080, which, icon('normal', round(size * scale)))        # WM_SETICON


# ---------------------------------------------------------------- sharp, and the right size

def crisp():
    """From now on Windows draws this program's windows in real pixels. Without it a window on a scaled
    screen is drawn small and stretched: blurred text."""
    try:
        user.SetProcessDpiAwarenessContext(P(-4))        # per monitor, version 2
    except (AttributeError, OSError):
        pass


def dpi(hwnd=0):
    """Dots per inch of the screen a window is on (of the main screen without one); 96 is 100 %."""
    try:
        return (user.GetDpiForWindow(wintypes.HWND(hwnd)) if hwnd else 0) or user.GetDpiForSystem() or 96
    except (AttributeError, OSError):
        return 96


def taskbar_is_light():
    """What is behind the icon next to the clock. Windows 11's taskbar is dark unless the light mode is chosen."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as key:
            return bool(winreg.QueryValueEx(key, 'SystemUsesLightTheme')[0])
    except OSError:
        return False


# ---------------------------------------------------------------- pictures as Windows handles

_icons = {}


def icon(state='normal', size=32, backdrop='any', badge=False):
    """The mark as an icon handle. Kept for as long as the program runs."""
    key = (state, size, backdrop, badge)
    if key not in _icons:
        data = looks.icon_bits(looks.mark(state, size, backdrop, badge), size)
        make = _function(user, 'CreateIconFromResourceEx', P, ctypes.c_char_p, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD,
                         ctypes.c_int, ctypes.c_int, wintypes.UINT)
        _icons[key] = make(data, len(data), True, 0x00030000, size, size, 0)
    return _icons[key]


class _Header(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('width', ctypes.c_long), ('height', ctypes.c_long), ('planes', wintypes.WORD),
                ('bits', wintypes.WORD), ('compression', wintypes.DWORD), ('image', wintypes.DWORD), ('x', ctypes.c_long),
                ('y', ctypes.c_long), ('used', wintypes.DWORD), ('important', wintypes.DWORD)]


SIGNS = {'out': 0xE8A7, 'hide': 0xED1A, 'view': 0xE890, 'settings': 0xE713, 'quit': 0xE711}
_signs = {}


def sign(name, size, colour):
    """A sign of Windows' own icon font as a picture for a menu line (a bitmap handle), None where Windows has
    no such font. colour: 0x00bbggrr, as GetSysColor gives it."""
    key = (name, size, colour)
    if key not in _signs:
        _signs[key] = _sign(SIGNS[name], size, colour)
    return _signs[key]


def _sign(code, size, colour):
    create_font = _function(gdi, 'CreateFontW', P, *[ctypes.c_int] * 5, *[wintypes.DWORD] * 8, wintypes.LPCWSTR)
    create_dc = _function(gdi, 'CreateCompatibleDC', P, P)
    create_bits = _function(gdi, 'CreateDIBSection', P, P, P, wintypes.UINT, ctypes.POINTER(P), P, wintypes.DWORD)
    select = _function(gdi, 'SelectObject', P, P, P)
    delete = _function(gdi, 'DeleteObject', wintypes.BOOL, P)
    delete_dc = _function(gdi, 'DeleteDC', wintypes.BOOL, P)
    face_of = _function(gdi, 'GetTextFaceW', ctypes.c_int, P, ctypes.c_int, wintypes.LPWSTR)
    _function(gdi, 'SetTextColor', wintypes.DWORD, P, wintypes.DWORD)
    _function(gdi, 'SetBkMode', ctypes.c_int, P, ctypes.c_int)
    draw = _function(user, 'DrawTextW', ctypes.c_int, P, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(wintypes.RECT), wintypes.UINT)
    memory = create_dc(None)
    try:
        for face in ('Segoe Fluent Icons', 'Segoe MDL2 Assets'):
            font = create_font(-size, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 4, 0, face)       # 4: smooth, in greys
            before = select(memory, font)
            name = ctypes.create_unicode_buffer(64)
            face_of(memory, 64, name)
            if name.value.lower() == face.lower():
                break
            select(memory, before)
            delete(font)
        else:
            return None
        header = _Header(ctypes.sizeof(_Header), size, -size, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = P()
        bitmap = create_bits(memory, ctypes.byref(header), 0, ctypes.byref(bits), None, 0)
        if not bitmap:
            select(memory, before)
            delete(font)
            return None
        old = select(memory, bitmap)
        gdi.SetTextColor(memory, 0x00FFFFFF)
        gdi.SetBkMode(memory, 1)
        box = wintypes.RECT(0, 0, size, size)
        draw(memory, chr(code), 1, ctypes.byref(box), 0x0001 | 0x0004 | 0x0020 | 0x0100 | 0x0800)      # centred, one line
        gdi.GdiFlush()
        pixels = (ctypes.c_ubyte * (size * size * 4)).from_address(bits.value)
        red, green, blue = colour & 0xFF, (colour >> 8) & 0xFF, (colour >> 16) & 0xFF
        for at in range(0, size * size * 4, 4):
            much = pixels[at + 1]           # white on black: any channel is how much of the pixel the sign covers
            pixels[at], pixels[at + 1], pixels[at + 2], pixels[at + 3] = blue * much // 255, green * much // 255, red * much // 255, much
        select(memory, old)
        select(memory, before)
        delete(font)
        return bitmap
    finally:
        delete_dc(memory)


# ---------------------------------------------------------------- questions and messages

class Button(ctypes.Structure):
    _pack_ = 1
    _fields_ = [('ident', ctypes.c_int), ('text', wintypes.LPCWSTR)]


class Config(ctypes.Structure):          # TASKDIALOGCONFIG
    _pack_ = 1
    _fields_ = [('size', wintypes.UINT), ('parent', P), ('instance', P), ('flags', wintypes.DWORD),
                ('common_buttons', wintypes.DWORD), ('title', wintypes.LPCWSTR), ('main_icon', P),
                ('heading', wintypes.LPCWSTR), ('text', wintypes.LPCWSTR), ('button_count', wintypes.UINT),
                ('buttons', ctypes.POINTER(Button)), ('default_button', ctypes.c_int), ('radio_count', wintypes.UINT),
                ('radios', P), ('default_radio', ctypes.c_int), ('verification', wintypes.LPCWSTR),
                ('expanded', wintypes.LPCWSTR), ('expanded_label', wintypes.LPCWSTR), ('collapsed_label', wintypes.LPCWSTR),
                ('footer_icon', P), ('footer', wintypes.LPCWSTR), ('callback', P), ('callback_data', ctypes.c_ssize_t),
                ('width', wintypes.UINT)]


_NOTIFIED = ctypes.WINFUNCTYPE(ctypes.c_long, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, ctypes.c_ssize_t)


def parts(text):
    """(heading, the rest) of a message: its first paragraph is the heading."""
    heading, _, rest = text.partition('\n\n')
    return heading, rest


def _box(text, flags):
    # MB_SETFOREGROUND | MB_TOPMOST: the user pressed a button and is waiting for this
    return user.MessageBoxW(None, text, name(), flags | 0x00010000 | 0x00040000)


def _task(heading, text, buttons, default=0):
    """Windows' task dialog with a warning sign: the index of the button that was pressed, None when the window
    was closed. buttons: labels, or None for one "OK". OSError where Windows cannot show it."""
    crisp()
    identify()
    try:
        show = _function(ctypes.WinDLL('comctl32'), 'TaskDialogIndirect', ctypes.c_long, ctypes.POINTER(Config),
                         ctypes.POINTER(ctypes.c_int), P, P)
    except AttributeError as error:         # the old common controls: no task dialog
        raise OSError('no TaskDialogIndirect') from error
    _function(user, 'SetWindowPos', wintypes.BOOL, wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT)

    def notified(hwnd, message, wparam, lparam, data):
        if message == 0:                    # created: the user pressed a button and is waiting for this
            brand(hwnd)
            user.SetWindowPos(hwnd, wintypes.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002)
            user.SetForegroundWindow(hwnd)
        return 0

    callback = _NOTIFIED(notified)
    rows = (Button * len(buttons or []))(*[Button(100 + index, label) for index, label in enumerate(buttons or [])])
    config = Config(size=ctypes.sizeof(Config), flags=0x0008 | 0x01000000, title=name(),      # Esc closes it; as wide as its text
                    main_icon=0xFFFF, heading=heading, text=text or None,
                    common_buttons=0 if buttons else 1, button_count=len(rows), buttons=rows if buttons else None,
                    default_button=100 + default if buttons else 0, callback=ctypes.cast(callback, P))
    pressed = ctypes.c_int()
    result = show(ctypes.byref(config), ctypes.byref(pressed), None, None)
    if result != 0:
        raise OSError(f'TaskDialogIndirect: {result & 0xFFFFFFFF:#010x}')
    index = pressed.value - 100
    return index if buttons and 0 <= index < len(buttons) else None


def ask(heading, text, yes, no):
    """A question before something is lost: True only when the button that does it was pressed. The other
    button is the one Enter presses."""
    try:
        return _task(heading, text, [yes, no], default=1) == 0
    except OSError:
        return _box(f'{heading}\n\n{text}'.strip(), 0x00000004 | 0x00000030 | 0x00000100) == 6       # Yes/No, "No" first


def tell(heading, text=''):
    try:
        _task(heading, text, None)
    except OSError:
        _box(f'{heading}\n\n{text}'.strip(), 0x00000030)
