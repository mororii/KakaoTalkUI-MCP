"""Lock mode: the health check says so, and names what to do."""
from unittest.mock import Mock

from kakao_mcp import qt_controller as qt, server


def health(monkeypatch, worker):
    monkeypatch.setattr(qt, 'available', lambda: True)
    monkeypatch.setattr(qt, 'is_kakaotalk_running', lambda: {'running': True, 'pid': 4, 'hwnd': 1})
    monkeypatch.setattr(qt, 'list_chat_windows', lambda: [])
    monkeypatch.setattr(qt, 'call', worker)
    return server.kakao_health_check()


def test_health_check_reports_lock_mode(monkeypatch):
    worker = Mock(return_value={'running': True, 'locked': True})
    report = health(monkeypatch, worker)
    worker.assert_called_once_with('health')
    assert report['running'] is True and report['locked'] is True
    assert 'lock mode' in report['message']


def test_health_check_of_an_unlocked_kakaotalk_is_as_before(monkeypatch):
    report = health(monkeypatch, Mock(return_value={'running': True, 'locked': False}))
    assert report['locked'] is False and report['message'] == 'KakaoTalk is running'


def test_health_check_survives_a_failed_lock_question(monkeypatch):
    report = health(monkeypatch, Mock(side_effect=RuntimeError('UI Automation timed out')))
    assert report['running'] is True and 'locked' not in report and 'lock_check_error' in report
