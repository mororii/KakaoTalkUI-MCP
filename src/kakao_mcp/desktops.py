"""Windows desktops: start a program on one, run a function on one, ask a program to exit.

Windows keeps the windows, the front window and the keyboard focus of every desktop apart, and lets window
messages reach only windows of the sender's own desktop. A program is on the desktop it was started on; a thread
that has no window yet may join another desktop.
"""
import contextlib
import ctypes as C
import msvcrt
import os
import subprocess
import threading
import time
from ctypes import wintypes as W
from pathlib import Path

u = C.WinDLL('user32', use_last_error=True)
k = C.WinDLL('kernel32', use_last_error=True)
a = C.WinDLL('advapi32', use_last_error=True)
e = C.WinDLL('userenv', use_last_error=True)

USERS = 'Default'            # the desktop the user works on
QUERY_END, END, CLOSE_APP = 0x0011, 0x0016, 0x00000001


def _fn(lib, name, result, *arguments):
    function = getattr(lib, name)
    function.restype, function.argtypes = result, list(arguments)
    return function


class STARTUPINFO(C.Structure):
    _fields_ = [('cb', W.DWORD), ('lpReserved', W.LPWSTR), ('lpDesktop', W.LPWSTR), ('lpTitle', W.LPWSTR),
                ('dwX', W.DWORD), ('dwY', W.DWORD), ('dwXSize', W.DWORD), ('dwYSize', W.DWORD),
                ('dwXCountChars', W.DWORD), ('dwYCountChars', W.DWORD), ('dwFillAttribute', W.DWORD),
                ('dwFlags', W.DWORD), ('wShowWindow', W.WORD), ('cbReserved2', W.WORD), ('lpReserved2', C.c_void_p),
                ('hStdInput', W.HANDLE), ('hStdOutput', W.HANDLE), ('hStdError', W.HANDLE)]


class STARTUPINFOEX(C.Structure):
    _fields_ = [('StartupInfo', STARTUPINFO), ('lpAttributeList', C.c_void_p)]


class PROCESS_INFORMATION(C.Structure):
    _fields_ = [('hProcess', W.HANDLE), ('hThread', W.HANDLE), ('dwProcessId', W.DWORD), ('dwThreadId', W.DWORD)]


class SECURITY_ATTRIBUTES(C.Structure):
    _fields_ = [('nLength', W.DWORD), ('lpSecurityDescriptor', C.c_void_p), ('bInheritHandle', W.BOOL)]


class WINDOWPLACEMENT(C.Structure):
    _fields_ = [('length', W.UINT), ('flags', W.UINT), ('showCmd', W.UINT), ('ptMinPosition', W.POINT),
                ('ptMaxPosition', W.POINT), ('rcNormalPosition', W.RECT)]


ENUM = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
CreateDesktopW = _fn(u, 'CreateDesktopW', W.HANDLE, W.LPCWSTR, W.LPCWSTR, C.c_void_p, W.DWORD, W.DWORD, C.c_void_p)
OpenDesktopW = _fn(u, 'OpenDesktopW', W.HANDLE, W.LPCWSTR, W.DWORD, W.BOOL, W.DWORD)
CloseDesktop = _fn(u, 'CloseDesktop', W.BOOL, W.HANDLE)
SetThreadDesktop = _fn(u, 'SetThreadDesktop', W.BOOL, W.HANDLE)
EnumWindows = _fn(u, 'EnumWindows', W.BOOL, ENUM, W.LPARAM)
GetWindowThreadProcessId = _fn(u, 'GetWindowThreadProcessId', W.DWORD, W.HWND, C.POINTER(W.DWORD))
GetShellWindow = _fn(u, 'GetShellWindow', W.HWND)
GetThreadDesktop = _fn(u, 'GetThreadDesktop', W.HANDLE, W.DWORD)
GetUserObjectInformationW = _fn(u, 'GetUserObjectInformationW', W.BOOL, W.HANDLE, C.c_int, C.c_void_p, W.DWORD,
                                C.POINTER(W.DWORD))
GetForegroundWindow = _fn(u, 'GetForegroundWindow', W.HWND)
GetLastInputInfo = _fn(u, 'GetLastInputInfo', W.BOOL, C.c_void_p)
GetTickCount = _fn(k, 'GetTickCount', W.DWORD)
SendMessageTimeoutW = _fn(u, 'SendMessageTimeoutW', C.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM, W.UINT, W.UINT,
                          C.POINTER(C.c_size_t))
GetWindowPlacement = _fn(u, 'GetWindowPlacement', W.BOOL, W.HWND, C.POINTER(WINDOWPLACEMENT))
SetWindowPlacement = _fn(u, 'SetWindowPlacement', W.BOOL, W.HWND, C.POINTER(WINDOWPLACEMENT))
REAL_PIXELS = -4            # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
try:
    SetThreadDpiAwarenessContext = _fn(u, 'SetThreadDpiAwarenessContext', C.c_void_p, C.c_void_p)
except AttributeError:      # before Windows 10 1607: Windows answers every program in the same units
    SetThreadDpiAwarenessContext = None
CreateProcessW = _fn(k, 'CreateProcessW', W.BOOL, W.LPCWSTR, W.LPWSTR, C.c_void_p, C.c_void_p, W.BOOL, W.DWORD,
                     C.c_void_p, W.LPCWSTR, C.c_void_p, C.POINTER(PROCESS_INFORMATION))
CreatePipe = _fn(k, 'CreatePipe', W.BOOL, C.POINTER(W.HANDLE), C.POINTER(W.HANDLE), C.POINTER(SECURITY_ATTRIBUTES), W.DWORD)
CreateFileW = _fn(k, 'CreateFileW', W.HANDLE, W.LPCWSTR, W.DWORD, W.DWORD, C.POINTER(SECURITY_ATTRIBUTES), W.DWORD,
                  W.DWORD, W.HANDLE)
SetHandleInformation = _fn(k, 'SetHandleInformation', W.BOOL, W.HANDLE, W.DWORD, W.DWORD)
CloseHandle = _fn(k, 'CloseHandle', W.BOOL, W.HANDLE)
OpenProcess = _fn(k, 'OpenProcess', W.HANDLE, W.DWORD, W.BOOL, W.DWORD)
WaitForSingleObject = _fn(k, 'WaitForSingleObject', W.DWORD, W.HANDLE, W.DWORD)
GetExitCodeProcess = _fn(k, 'GetExitCodeProcess', W.BOOL, W.HANDLE, C.POINTER(W.DWORD))
TerminateProcess = _fn(k, 'TerminateProcess', W.BOOL, W.HANDLE, W.UINT)
GetCurrentProcess = _fn(k, 'GetCurrentProcess', W.HANDLE)
GetCurrentThreadId = _fn(k, 'GetCurrentThreadId', W.DWORD)
QueryFullProcessImageNameW = _fn(k, 'QueryFullProcessImageNameW', W.BOOL, W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD))
InitializeProcThreadAttributeList = _fn(k, 'InitializeProcThreadAttributeList', W.BOOL, C.c_void_p, W.DWORD, W.DWORD,
                                        C.POINTER(C.c_size_t))
UpdateProcThreadAttribute = _fn(k, 'UpdateProcThreadAttribute', W.BOOL, C.c_void_p, W.DWORD, C.c_size_t, C.c_void_p,
                                C.c_size_t, C.c_void_p, C.c_void_p)
DeleteProcThreadAttributeList = _fn(k, 'DeleteProcThreadAttributeList', None, C.c_void_p)
OpenProcessToken = _fn(a, 'OpenProcessToken', W.BOOL, W.HANDLE, W.DWORD, C.POINTER(W.HANDLE))
CreateEnvironmentBlock = _fn(e, 'CreateEnvironmentBlock', W.BOOL, C.POINTER(C.c_void_p), W.HANDLE, W.BOOL)
DestroyEnvironmentBlock = _fn(e, 'DestroyEnvironmentBlock', W.BOOL, C.c_void_p)

_kept = {}          # desktops this process made: held open so that they outlive a program that is still starting


def _failed(what):
    return OSError(f'{what} (Windows error {C.get_last_error()})')


def make(name):
    """Create the desktop, or open it when it is there. It is kept open as long as this process lives."""
    if name not in _kept:
        handle = CreateDesktopW(name, None, None, 0, 0x10000000, None)
        if not handle:
            raise _failed(f'Could not create the desktop {name}')
        _kept[name] = handle
    return _kept[name]


def exists(name):
    handle = OpenDesktopW(name, 0, False, 0x0001)       # DESKTOP_READOBJECTS
    if handle:
        CloseDesktop(handle)
    return bool(handle)


def here():
    """The name of the desktop the calling thread is on (the user's, where Windows does not say)."""
    text, needed = C.create_unicode_buffer(256), W.DWORD()
    handle = GetThreadDesktop(GetCurrentThreadId())
    if handle and GetUserObjectInformationW(handle, 2, text, C.sizeof(text), C.byref(needed)):     # UOI_NAME
        return text.value or USERS
    return USERS


def on(name, function, *arguments):
    """Run function(*arguments) on that desktop, in a thread of its own, and give back what it returns."""
    handle = OpenDesktopW(name, 0, False, 0x10000000)
    if not handle:
        raise LookupError(f'The desktop {name} is not there')
    outcome = {}

    def body():
        try:
            if not SetThreadDesktop(handle):
                raise _failed(f'Could not join the desktop {name}')
            outcome['value'] = function(*arguments)
        except BaseException as error:      # handed to the caller
            outcome['error'] = error

    thread = threading.Thread(target=body, name=f'desktop-{name}')
    thread.start()
    thread.join()
    CloseDesktop(handle)
    if 'error' in outcome:
        raise outcome['error']
    return outcome['value']


class Started:
    """A started program: what subprocess.Popen gives, as far as this package uses it."""

    def __init__(self, handle, pid, stdin=None, stdout=None):
        self.handle, self.pid, self.stdin, self.stdout = handle, pid, stdin, stdout

    def poll(self):
        if self.handle is None or WaitForSingleObject(self.handle, 0) != 0:
            return None
        code = W.DWORD()
        GetExitCodeProcess(self.handle, C.byref(code))
        return code.value

    def wait(self, timeout=None):
        if self.handle is not None:
            WaitForSingleObject(self.handle, 0xFFFFFFFF if timeout is None else int(timeout * 1000))
        return self.poll()

    def kill(self):
        if self.handle is not None and self.poll() is None:
            TerminateProcess(self.handle, 1)

    def close(self):
        for stream in (self.stdin, self.stdout):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass
        if self.handle is not None:
            CloseHandle(self.handle)
            self.handle = None


def _environment(values):
    if values is None:
        return None, None
    if values == 'user':        # what a program started from the Start menu gets: nothing of this process
        token, block = W.HANDLE(), C.c_void_p()
        if not OpenProcessToken(GetCurrentProcess(), 0x0008 | 0x0002, C.byref(token)):
            raise _failed('Could not read the user of this process')
        try:
            if not CreateEnvironmentBlock(C.byref(block), token, False):
                raise _failed('Could not make the user environment')
        finally:
            CloseHandle(token)
        return block, lambda: DestroyEnvironmentBlock(block)
    text = ''.join(f'{key}={value}\0' for key, value in sorted(values.items(), key=lambda item: item[0].upper())) + '\0'
    return (C.c_wchar * len(text))(*text), None


def _shell():
    """The process of the Windows shell (it shows the desktop and the taskbar), opened for starting a program as
    its child - no more than that. None where there is no shell or it may not be used so."""
    window = GetShellWindow()
    if not window:
        return None
    pid = W.DWORD()
    GetWindowThreadProcessId(window, C.byref(pid))
    return OpenProcess(0x0080, False, pid.value) or None        # PROCESS_CREATE_PROCESS


def start(command, *, desktop=None, pipes=False, environment=None, folder=None, leave_job=False):
    """Start a program on a desktop (None: the user's). With pipes it gets a pipe for its input and one for its
    output and inherits nothing else; without, it gets no standard handles at all. No window for a console.

    leave_job: the program must outlive the one that asked for this process (KakaoTalk, the button, the view).
    An AI tool may keep the server in a Windows job that is ended, hard, when the connection closes, with
    everything the server started (the MCP Python SDK does, and its job lets nothing leave). So the program is
    started as a child of the Windows shell, as a double click starts it: that is in no job of the AI tool.
    Where the shell cannot be used, it is asked to leave the job, and where that is refused it starts as any
    child does."""
    line = C.create_unicode_buffer(subprocess.list2cmdline([str(part) for part in command]))
    info = STARTUPINFOEX()
    info.StartupInfo.cb = C.sizeof(STARTUPINFOEX if pipes else STARTUPINFO)
    info.StartupInfo.lpDesktop = 'WinSta0\\' + (desktop or USERS)
    info.StartupInfo.dwFlags = 0x00000100       # STARTF_USESTDHANDLES
    flags = 0x00000400 | 0x08000000             # unicode environment, no console window
    if pipes:
        flags |= 0x00080000                     # the startup info carries the list of handles to inherit
    block, release = _environment(environment)
    opened, attributes, ours = [], None, (None, None)
    try:
        if pipes:
            share = SECURITY_ATTRIBUTES(C.sizeof(SECURITY_ATTRIBUTES), None, True)
            child_in, our_in, our_out, child_out = W.HANDLE(), W.HANDLE(), W.HANDLE(), W.HANDLE()
            if not CreatePipe(C.byref(child_in), C.byref(our_in), C.byref(share), 0):
                raise _failed('Could not make a pipe')
            opened += [child_in, our_in]
            if not CreatePipe(C.byref(our_out), C.byref(child_out), C.byref(share), 0):
                raise _failed('Could not make a pipe')
            opened += [our_out, child_out]
            nothing = W.HANDLE(CreateFileW('NUL', 0x40000000, 0x3, C.byref(share), 3, 0, None))
            opened.append(nothing)
            for handle in (our_in, our_out):
                SetHandleInformation(handle, 1, 0)       # ours: not inherited
            passed = (W.HANDLE * 3)(child_in, child_out, nothing)
            size = C.c_size_t()
            InitializeProcThreadAttributeList(None, 1, 0, C.byref(size))
            attributes = C.create_string_buffer(size.value)
            if not InitializeProcThreadAttributeList(attributes, 1, 0, C.byref(size)):
                raise _failed('Could not prepare the start')
            if not UpdateProcThreadAttribute(attributes, 0, 0x00020002, passed, C.sizeof(passed), None, None):
                raise _failed('Could not prepare the start')     # only these three handles are inherited
            info.lpAttributeList = C.cast(attributes, C.c_void_p)
            info.StartupInfo.hStdInput, info.StartupInfo.hStdOutput, info.StartupInfo.hStdError = child_in, child_out, nothing
            ours = (our_in, our_out)
        made = PROCESS_INFORMATION()
        ways = [(flags, info)]
        if leave_job:
            ways.insert(0, (flags | 0x01000000, info))       # CREATE_BREAKAWAY_FROM_JOB: where the job allows it
            shell = None if pipes else _shell()             # (pipes are handles of this process, not the shell's)
            if shell:
                parent = W.HANDLE(shell)
                opened.append(parent)
                size = C.c_size_t()
                InitializeProcThreadAttributeList(None, 1, 0, C.byref(size))
                room = C.create_string_buffer(size.value)
                if InitializeProcThreadAttributeList(room, 1, 0, C.byref(size)):
                    attributes = room
                    # PROC_THREAD_ATTRIBUTE_PARENT_PROCESS: the new program is the shell's child, not ours
                    if UpdateProcThreadAttribute(attributes, 0, 0x00020000, C.byref(parent), C.sizeof(parent), None, None):
                        as_the_shell = STARTUPINFOEX()
                        C.memmove(C.byref(as_the_shell), C.byref(info), C.sizeof(STARTUPINFOEX))
                        as_the_shell.StartupInfo.cb = C.sizeof(STARTUPINFOEX)
                        as_the_shell.lpAttributeList = C.cast(attributes, C.c_void_p)
                        ways.insert(0, (flags | 0x00080000, as_the_shell))
        for index, (attempt, startup) in enumerate(ways):
            if CreateProcessW(None, line, None, None, bool(pipes), attempt, block, folder and str(folder),
                              C.byref(startup), C.byref(made)):
                break
            if index == len(ways) - 1:
                raise _failed(f'Could not start {Path(str(command[0])).name}')
        CloseHandle(made.hThread)
        stdin = stdout = None
        if pipes:
            stdin = os.fdopen(msvcrt.open_osfhandle(ours[0].value, 0), 'wb', buffering=0)
            stdout = os.fdopen(msvcrt.open_osfhandle(ours[1].value, os.O_RDONLY), 'rb')
            opened.remove(ours[0])
            opened.remove(ours[1])
        return Started(made.hProcess, made.dwProcessId, stdin, stdout)
    finally:
        for handle in opened:
            CloseHandle(handle)
        if attributes is not None:
            DeleteProcThreadAttributeList(attributes)
        if release:
            release()


def image_path(pid):
    handle = OpenProcess(0x1000, False, pid)
    if not handle:
        return ''
    try:
        text, size = C.create_unicode_buffer(1024), W.DWORD(1024)
        return text.value if QueryFullProcessImageNameW(handle, 0, text, C.byref(size)) else ''
    finally:
        CloseHandle(handle)


class LASTINPUTINFO(C.Structure):
    _fields_ = [('cbSize', W.UINT), ('dwTime', W.DWORD)]


def idle_seconds():
    """How long the user has left the keyboard and the mouse alone, in seconds (0.0 where Windows does not say)."""
    last = LASTINPUTINFO(C.sizeof(LASTINPUTINFO), 0)
    if not GetLastInputInfo(C.byref(last)):
        return 0.0
    return float((GetTickCount() - last.dwTime) & 0xFFFFFFFF) / 1000


def front_process():
    """The process whose window is in front on the calling thread's desktop (0: none)."""
    pid = W.DWORD()
    window = GetForegroundWindow()
    if window:
        GetWindowThreadProcessId(window, C.byref(pid))
    return pid.value


def ask_to_exit(pids, wait=30.0):
    """Ask these programs to exit the way Windows does at sign-out: their windows on the calling thread's desktop
    are asked first and told second. A program may refuse; nothing is forced."""
    pids, targets = set(pids), []

    def each(hwnd, _):
        pid = W.DWORD()
        GetWindowThreadProcessId(hwnd, C.byref(pid))
        if pid.value in pids:
            targets.append(hwnd)
        return True

    EnumWindows(ENUM(each), 0)
    facts = {'windows': len(targets), 'refused': 0, 'exited': False, 'seconds': 0.0}
    if not targets:
        return facts
    handles = [handle for handle in (OpenProcess(0x00100000, False, pid) for pid in pids) if handle]    # SYNCHRONIZE
    answer, began = C.c_size_t(), time.monotonic()
    try:
        for hwnd in targets:
            delivered = SendMessageTimeoutW(hwnd, QUERY_END, 0, CLOSE_APP, 0x0002, 5000, C.byref(answer))
            facts['refused'] += bool(delivered) and answer.value == 0
        if not facts['refused']:
            for hwnd in targets:
                SendMessageTimeoutW(hwnd, END, 1, CLOSE_APP, 0x0002, 5000, C.byref(answer))
            deadline = time.monotonic() + wait
            facts['exited'] = all(WaitForSingleObject(handle, max(0, int((deadline - time.monotonic()) * 1000))) == 0
                                  for handle in handles)
    finally:
        for handle in handles:
            CloseHandle(handle)
    facts['seconds'] = round(time.monotonic() - began, 1)
    return facts


@contextlib.contextmanager
def real_pixels():
    """Inside, Windows gives and takes window places in real pixels, whatever this program told it about screen
    scaling. The programs of this package told it different things (the server nothing, the button and the
    view that they draw sharp), and Windows answers each in its own units: a place one of them read and another
    puts back would land elsewhere and smaller on a scaled screen."""
    before = None
    if SetThreadDpiAwarenessContext:
        before = SetThreadDpiAwarenessContext(REAL_PIXELS) or SetThreadDpiAwarenessContext(-3)     # -3: Windows 10 before 1703
    try:
        yield
    finally:
        if before:
            SetThreadDpiAwarenessContext(before)


def placement(hwnd):
    """Where a window sits when it is neither minimized nor maximized, and how it is shown. In real pixels."""
    place = WINDOWPLACEMENT(length=C.sizeof(WINDOWPLACEMENT))
    with real_pixels():
        found = GetWindowPlacement(hwnd, C.byref(place))
    if not found:
        return None
    box = place.rcNormalPosition
    return {'show': place.showCmd, 'box': [box.left, box.top, box.right, box.bottom]}


def place_window(hwnd, saved):
    """Put a window where placement() found it. A window that was minimized is shown normally."""
    place = WINDOWPLACEMENT(length=C.sizeof(WINDOWPLACEMENT))
    if not saved:
        return False
    with real_pixels():
        if not GetWindowPlacement(hwnd, C.byref(place)):
            return False
        place.rcNormalPosition = W.RECT(*saved['box'])
        place.showCmd = 3 if saved.get('show') == 3 else 1
        return bool(SetWindowPlacement(hwnd, C.byref(place)))
