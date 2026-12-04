"""The self check: try the main parts once and say which work. Nothing is sent."""
from unittest.mock import Mock

import pytest

from kakao_mcp import server


@pytest.fixture
def talk(monkeypatch):
    """A KakaoTalk where everything works and one room is open; a test breaks what it needs."""
    parts = Mock()
    parts.health.return_value = {'running': True, 'locked': False, 'kakaotalk_version': '26.10.0.492',
                                 'message': 'KakaoTalk is running'}
    parts.chats.return_value = {'chats': [{'title': '가족'}, {'title': '현장'}], 'total': 2}
    parts.search.return_value = {'results': [{'type': 'chat', 'title': '가족'}]}
    parts.rooms.return_value = {'rooms': ['현장']}
    parts.read.return_value = {'messages': [{'sender': 'A', 'text': '네', 'time': '오전 9:00'}] * 3}
    parts.qt.call.return_value = {'message_box': True, 'file_button': True, 'rows': 12}
    parts.qt.find_chat_window.return_value = 77
    parts.qt.save_media.return_value = {'posts': [{'kind': 'photo', 'files': ['a.jpg'], 'status': 'saved'}]}
    monkeypatch.setattr(server, 'kakao_health_check', parts.health)
    monkeypatch.setattr(server, 'kakao_list_chats', parts.chats)
    monkeypatch.setattr(server, 'kakao_search', parts.search)
    monkeypatch.setattr(server, 'kakao_list_open_rooms', parts.rooms)
    monkeypatch.setattr(server, 'kakao_read_messages', parts.read)
    monkeypatch.setattr(server, '_qt', lambda: parts.qt)
    return parts


def names(result, ok):
    return [check['check'] for check in result['checks'] if check['ok'] is ok]


def test_everything_works(talk):
    result = server.kakao_self_check()
    assert names(result, True) == ['kakaotalk', 'chat list', 'open rooms', 'search', 'read messages', 'room controls']
    assert result['failed'] == [] and 'error' not in result and result['kakaotalk_version'] == '26.10.0.492'
    assert result['room'] == '현장' and 'All 6' in result['message']
    talk.search.assert_called_once_with('가족')
    talk.read.assert_called_once_with('현장', max_messages=20)
    talk.qt.call.assert_called_once_with('room_check', room='현장', hwnd=77)
    talk.qt.save_media.assert_not_called()
    assert any('sending' in item for item in result['not_checked'])


def test_a_broken_part_is_named_and_the_others_are_still_tried(talk):
    talk.chats.side_effect = RuntimeError('KakaoTalk main tab not found')
    talk.qt.call.return_value = {'message_box': True, 'file_button': False, 'rows': 12}
    result = server.kakao_self_check()
    assert result['failed'] == ['chat list', 'room controls']
    assert 'main tab not found' in result['checks'][1]['error']
    assert 'file button' in result['checks'][-1]['error']
    assert 'search' in names(result, True) and 'read messages' in names(result, True)
    assert 'chat list' in result['message'] and 'error' in result
    talk.search.assert_called_once_with('현장')  # no chat list: the open room's name is searched instead


def test_a_tool_that_answers_with_an_error_counts_as_broken(talk):
    talk.read.return_value = {'error': 'Unique chat input not found', 'code': 'target_not_verified'}
    result = server.kakao_self_check()
    assert result['failed'] == ['read messages']


def test_lock_mode_stops_the_check_and_says_so(talk):
    talk.health.return_value = {'running': True, 'locked': True, 'message': 'KakaoTalk is in lock mode. Enter ...'}
    result = server.kakao_self_check()
    assert result['code'] == 'kakaotalk_locked' and 'lock mode' in result['error']
    talk.chats.assert_not_called()


def test_kakaotalk_not_running(talk):
    talk.health.return_value = {'running': False, 'message': 'KakaoTalk is not running'}
    result = server.kakao_self_check()
    assert result['code'] == 'not_running'
    talk.chats.assert_not_called()


def test_without_an_open_room_the_room_parts_are_left_out_and_that_is_said(talk):
    talk.rooms.return_value = {'rooms': []}
    result = server.kakao_self_check()
    assert names(result, True) == ['kakaotalk', 'chat list', 'open rooms', 'search'] and result['failed'] == []
    assert 'room' not in result and any('open a chat room' in item for item in result['not_checked'])
    talk.read.assert_not_called()


def test_a_named_room_is_checked_and_a_photo_is_saved_only_when_asked(talk, tmp_path, monkeypatch):
    monkeypatch.setattr(server.tempfile, 'mkdtemp', lambda prefix: str(tmp_path / 'try'))
    (tmp_path / 'try').mkdir()
    result = server.kakao_self_check(room_name='가족', try_photo=True)
    assert result['room'] == '가족' and names(result, True)[-1] == 'save a photo'
    kwargs = talk.qt.save_media.call_args
    assert kwargs.args[0] == '가족' and kwargs.kwargs['limit'] == 1
    assert not (tmp_path / 'try').exists()
    talk.qt.save_media.return_value = {'posts': []}
    (tmp_path / 'try').mkdir()
    again = server.kakao_self_check(room_name='가족', try_photo=True)
    assert again['failed'] == [] and any('no photo' in item for item in again['not_checked'])
