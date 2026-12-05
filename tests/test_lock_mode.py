"""Lock mode: the health check says so, and names what to do."""
import json
from unittest.mock import Mock

from kakao_mcp import qt_controller as qt, server, workspace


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


def test_the_health_check_opens_the_lock_with_the_kept_code(monkeypatch):
    # An AI tool restarted KakaoTalk, it came up locked, and the health check said "enter the lock code in the
    # KakaoTalk window" although the code was kept in the settings. The AI tool stopped there.
    screen = {'locked': True, 'asked': []}

    def worker(action, **arguments):
        screen['asked'].append(action)
        if action == 'unlock':
            assert arguments == {'code': '4071'}
            screen['locked'] = False
            return {'locked': False, 'typed': 4}
        return {'running': True, 'locked': screen['locked']}

    monkeypatch.setenv('KAKAOTALKUI_LOCK_PIN', '4071')
    monkeypatch.setattr(workspace, 'in_use', lambda: None)
    report = health(monkeypatch, worker)
    assert screen['asked'] == ['health', 'unlock']
    assert report['locked'] is False and report['unlocked'] is True and report['message'] == 'KakaoTalk is running'
    assert '4071' not in json.dumps(report)


def test_a_lock_the_kept_code_does_not_open_stays_reported(monkeypatch):
    def worker(action, **arguments):
        if action == 'unlock':
            raise RuntimeError('KakaoTalk did not accept the lock code. It was typed once and is not typed again.')
        return {'running': True, 'locked': True}

    monkeypatch.setenv('KAKAOTALKUI_LOCK_PIN', '4071')
    monkeypatch.setattr(workspace, 'in_use', lambda: None)
    report = health(monkeypatch, worker)
    assert report['locked'] is True and 'did not accept' in report['unlock_error'] and 'lock mode' in report['message']
    assert '4071' not in json.dumps(report)


def test_without_a_kept_code_the_health_check_says_where_to_keep_one(monkeypatch):
    report = health(monkeypatch, Mock(return_value={'running': True, 'locked': True}))
    assert report['locked'] is True and '카카오톡 Workspace 설정' in report['message'] and 'unlocked' not in report
