"""Starting programs: one that must outlive the AI tool's connection is started as the Windows shell would start it."""
import ctypes as C

import pytest

from kakao_mcp import desktops

START = desktops.start          # (conftest puts a refusal in its place for every test)
PARENT_PROCESS, EXTENDED_STARTUP, LEAVE_JOB = 0x00020000, 0x00080000, 0x01000000


class Windows:
    """What start() asks of Windows, and what it tried, in order. works: the ways CreateProcessW succeeds with."""

    def __init__(self, monkeypatch, shell=77, works=('shell', 'leave', 'plain')):
        self.tried, self.closed, self.parent, self.asked_for_the_shell = [], [], None, 0
        self.shell, self.works = shell, works
        monkeypatch.setattr(desktops, '_shell', self.the_shell, raising=False)
        monkeypatch.setattr(desktops, 'InitializeProcThreadAttributeList', self.size)
        monkeypatch.setattr(desktops, 'UpdateProcThreadAttribute', self.update)
        monkeypatch.setattr(desktops, 'DeleteProcThreadAttributeList', lambda attributes: None)
        monkeypatch.setattr(desktops, 'CloseHandle', lambda handle: self.closed.append(getattr(handle, 'value', handle)) or True)
        monkeypatch.setattr(desktops, 'CreateProcessW', self.create)

    def the_shell(self):
        self.asked_for_the_shell += 1
        return self.shell

    def size(self, attributes, count, flags, size):
        size._obj.value = 64
        return True

    def update(self, attributes, flags, attribute, value, size, previous, returned):
        if attribute == PARENT_PROCESS:
            self.parent = value._obj.value
        return True

    def create(self, name, line, process, thread, inherit, flags, block, folder, info, made):
        startup = info._obj
        with_parent = bool(flags & EXTENDED_STARTUP) and bool(getattr(startup, 'lpAttributeList', None)) and self.parent is not None
        way = 'shell' if with_parent else 'leave' if flags & LEAVE_JOB else 'plain'
        self.tried.append(way)
        assert not inherit                      # nothing of this process is handed to a program that stays
        if way not in self.works:
            return False
        made._obj.hProcess, made._obj.hThread, made._obj.dwProcessId = 500, 501, 4321
        return True


def test_a_program_that_stays_is_started_as_a_child_of_the_windows_shell(monkeypatch):
    # AI tools built on the MCP Python SDK keep the server in a Windows job that is ended with the connection, and
    # the job lets nothing leave: KakaoTalk moved by a tool call was closed, hard, when the AI tool disconnected.
    # What the shell starts (as a double click does) is in no job of the AI tool.
    windows = Windows(monkeypatch)
    made = START(['C:/k/KakaoTalk.exe'], leave_job=True)
    assert windows.tried == ['shell'] and windows.parent == 77
    assert made.pid == 4321
    assert 77 in windows.closed                 # the shell's process is not kept open


def test_where_the_shell_cannot_start_it_the_older_ways_are_tried(monkeypatch):
    windows = Windows(monkeypatch, works=('plain',))
    assert START(['C:/k/KakaoTalk.exe'], leave_job=True).pid == 4321
    assert windows.tried == ['shell', 'leave', 'plain']
    without = Windows(monkeypatch, shell=None, works=('leave',))        # no shell (another program is the desktop)
    assert START(['C:/k/KakaoTalk.exe'], leave_job=True).pid == 4321
    assert without.tried == ['leave']


def test_a_program_of_the_server_is_started_plainly(monkeypatch):
    # The helper on the workspace is the server's own: it ends with the server.
    windows = Windows(monkeypatch)
    START(['python.exe', '-c', 'pass'])
    assert windows.tried == ['plain'] and windows.asked_for_the_shell == 0


def test_a_program_no_way_starts_is_an_error(monkeypatch):
    Windows(monkeypatch, works=())
    with pytest.raises(OSError):
        START(['C:/k/KakaoTalk.exe'], leave_job=True)


def test_the_shell_is_the_program_that_shows_the_desktop(monkeypatch):
    opened = []
    monkeypatch.setattr(desktops, 'GetShellWindow', lambda: 9, raising=False)

    def thread_of(window, pid):
        pid._obj.value = 1234 if window == 9 else 0
        return 1

    monkeypatch.setattr(desktops, 'GetWindowThreadProcessId', thread_of)
    monkeypatch.setattr(desktops, 'OpenProcess', lambda access, inherit, pid: opened.append((access, pid)) or 77)
    assert desktops._shell() == 77
    assert opened == [(0x0080, 1234)]           # PROCESS_CREATE_PROCESS, and no more than that
    monkeypatch.setattr(desktops, 'GetShellWindow', lambda: 0)
    assert desktops._shell() is None and len(opened) == 1
    assert isinstance(C.sizeof(desktops.STARTUPINFOEX), int)


def test_how_long_the_user_has_left_keyboard_and_mouse_alone():
    quiet = desktops.idle_seconds()
    assert isinstance(quiet, float) and 0 <= quiet < 60 * 60 * 24 * 50


def test_the_desktop_a_thread_is_on_has_a_name(monkeypatch):
    # KakaoTalk is started again on the desktop it runs on: the user's, or the workspace (from the helper there).
    def told(handle, what, text, size, needed):
        assert (handle, what) == (55, 2)        # UOI_NAME
        text.value = 'KakaoTalkUiMcpWorkspace'
        return True

    monkeypatch.setattr(desktops, 'GetThreadDesktop', lambda thread: 55, raising=False)
    monkeypatch.setattr(desktops, 'GetUserObjectInformationW', told, raising=False)
    assert desktops.here() == 'KakaoTalkUiMcpWorkspace'
    monkeypatch.setattr(desktops, 'GetUserObjectInformationW', lambda *arguments: False)
    assert desktops.here() == desktops.USERS    # Windows does not say: the user's
