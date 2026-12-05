"""Keep unit tests isolated from the Windows desktop and outgoing messages."""
from unittest.mock import MagicMock

import pytest


@pytest.fixture(autouse=True)
def isolate_desktop_io(monkeypatch, tmp_path):
    from kakao_mcp import controller, qt_controller

    for name in ('_user32', 'win32gui', 'win32api', 'win32clipboard', 'win32process'):
        monkeypatch.setattr(controller, name, MagicMock(name=name))
    monkeypatch.setattr(qt_controller, 'win32gui', MagicMock(name='qt_win32gui'))

    def reject_process(*args, **kwargs):
        raise AssertionError('Unit tests must mock external process execution')

    monkeypatch.setattr(qt_controller.subprocess, 'run', reject_process)
    monkeypatch.setattr(qt_controller.bridge, 'start', reject_process)
    # KakaoTalk is "on the user's screen" for every test that does not say otherwise, and nothing is started.
    from kakao_mcp import workspace
    monkeypatch.setattr(workspace, 'place', lambda: 'normal')
    monkeypatch.setattr(workspace.backend, 'start', reject_process)
    monkeypatch.setattr(workspace.desktops, 'start', reject_process)
    from kakao_mcp import tray
    monkeypatch.setattr(tray, 'ensure', lambda: False)
    # What this PC's user chose in the settings window (and the kept lock code) is not part of any test.
    monkeypatch.setattr(workspace, 'settings_file', lambda: tmp_path / 'KakaoTalkUI-MCP-settings' / 'settings.json')
    # No test opens or closes the view of this PC.
    from kakao_mcp import view as the_view
    monkeypatch.setattr(the_view, 'ensure', lambda: False)
    monkeypatch.setattr(the_view, 'bring', lambda: False)
    monkeypatch.setattr(the_view, 'close', lambda: False)
    monkeypatch.delenv('KAKAOTALKUI_VIEW', raising=False)
    # Nor where this PC's user keeps the view window.
    from kakao_mcp import view
    monkeypatch.setattr(view, 'memory_file', lambda: tmp_path / 'KakaoTalkUI-MCP-settings' / 'view.json')
    # (the workspace is where this program works unless told otherwise: a test that means it says so)
    monkeypatch.setenv('KAKAOTALKUI_SCREEN', 'normal')
    monkeypatch.delenv('KAKAOTALKUI_LOCK_PIN', raising=False)
    # The lock that keeps KakaoTalk work one at a time is a file in the temp folder, shared with every server
    # running on this PC. A test run waits for (and holds up) nobody's real work: it gets a file of its own.
    from kakao_mcp import ui_lock
    monkeypatch.setattr(ui_lock.tempfile, 'gettempdir', lambda: str(tmp_path))
