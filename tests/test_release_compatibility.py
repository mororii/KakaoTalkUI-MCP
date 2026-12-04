from io import BytesIO
from unittest.mock import Mock

import pytest

from kakao_mcp import controller, qt_bridge


def worker(output):
    process = Mock()
    process.stdin, process.stdout = BytesIO(), BytesIO(output)
    process.poll.return_value = None
    return process


def test_worker_reused_and_ambiguous_message_never_replayed(monkeypatch):
    first = worker(b'{"success":true,"data":{"count":1}}\n')
    second = worker(b'{"success":true,"data":{"count":2}}\n')
    bridge = qt_bridge.Bridge()
    launch = Mock(side_effect=[first, second])
    monkeypatch.setattr(bridge, 'start', launch)
    assert bridge.request({'action': 'rooms'}, 1)['count'] == 1
    with pytest.raises(RuntimeError, match='before retrying'):
        bridge.request({'action': 'send'}, 1)
    launch.assert_called_once()
    assert bridge.request({'action': 'rooms'}, 1)['count'] == 2
    assert b'send' not in second.stdin.getvalue()
    bridge.close()


def test_worker_restarts_when_script_mtime_changes(monkeypatch):
    first = worker(b'{"success":true,"data":{"v":1}}\n')
    second = worker(b'{"success":true,"data":{"v":2}}\n')
    bridge = qt_bridge.Bridge()
    mtimes = iter([100, 100, 200])
    monkeypatch.setattr(bridge, '_current_script_mtime', lambda: next(mtimes))
    launch = Mock(side_effect=[first, second])
    monkeypatch.setattr(bridge, 'start', launch)
    assert bridge.request({'action': 'rooms'}, 1)['v'] == 1
    first.stdout = BytesIO(b'{"success":true,"data":{"v":11}}\n')
    assert bridge.request({'action': 'rooms'}, 1)['v'] == 11
    assert launch.call_count == 1
    assert bridge.request({'action': 'rooms'}, 1)['v'] == 2
    assert launch.call_count == 2
    bridge.close()


def test_existing_draft_is_not_acknowledgement(monkeypatch):
    monkeypatch.setattr(controller, '_edit_text', lambda _: 'sample\n')
    monkeypatch.setattr(controller, '_wait_until', lambda check, _: check())
    assert not controller._sent_when_cleared(1, 'fixture')['success']
    controller._user32.keybd_event.assert_not_called()


def test_search_never_uses_hidden_or_ambiguous_edits(monkeypatch):
    monkeypatch.setattr(controller, '_find_chat_list_view', lambda _: 2)
    monkeypatch.setattr(controller, '_wait_until', lambda check, _: check())
    focus = Mock()
    monkeypatch.setattr(controller, '_focus_control', focus)
    controller.win32gui.GetClassName.return_value = 'Edit'
    controller.win32gui.EnumChildWindows.side_effect = lambda root, visit, _: [visit(i, None) for i in (3, 4)]
    controller.win32gui.IsWindowVisible.side_effect = lambda hwnd: hwnd != 3
    assert controller._activate_search_and_get_edit(1) == 4
    focus.assert_called_once_with(1, 4)
    controller.win32gui.IsWindowVisible.side_effect = lambda hwnd: True
    assert controller._activate_search_and_get_edit(1) is None


def test_server_lists_rooms_and_monitor_route_to_the_installed_client(monkeypatch):
    import asyncio
    from kakao_mcp import delivery, qt_controller, server

    monkeypatch.setattr(delivery, 'resolve', Mock())
    monkeypatch.setattr(qt_controller, 'available', lambda: True)
    labels = ['홍길동, 안녕하세요, 오후 2:10', '팀채팅, 공사팀, 5명, 사진, 어제', 'C, 내용, 26. 12. 1.']
    walk = Mock(return_value={'chats': labels, 'complete': False})
    monkeypatch.setattr(qt_controller, 'list_chats', walk)
    listed = server.kakao_list_chats(max_chats=2)
    assert [c['title'] for c in listed['chats']] == ['홍길동', '공사팀'] and listed['partial']
    walk.assert_called_once_with(False, 2)
    assert server.kakao_list_chats(max_chats=0)['code'] == 'invalid_argument'

    # The whole list is walked once and then served from the ten-minute cache.
    server._LIST_CACHE.clear()
    walk.reset_mock()
    walk.return_value = {'chats': labels, 'complete': True}
    assert server.kakao_list_chats(all_chats=True)['total'] == 3
    assert server.kakao_list_chats(all_chats=True)['partial'] is False
    walk.assert_called_once_with(True)
    server.kakao_list_chats(all_chats=True, refresh=True)
    assert walk.call_count == 2
    server._LIST_CACHE.clear()

    friends = {'friends': [{'name': '나', 'section': None, 'kind': 'ContactMeDelegate'},
                           {'name': '김철수, 오늘도 화이팅', 'section': '친구, 2명, 확장됨', 'kind': 'ContactFriendDelegate'}],
               'complete': True}
    monkeypatch.setattr(qt_controller, 'list_friends', lambda: friends)
    listed = server.kakao_list_friends()
    assert listed['friends'] == [{'name': '나', 'section': None, 'is_me': True},
                                 {'name': '김철수', 'section': '친구', 'status_message': '오늘도 화이팅'}]
    server._LIST_CACHE.clear()

    monkeypatch.setattr(qt_controller, 'search', lambda query: {'results': [
        {'name': labels[1], 'kind': 'ChatRoomItemDelegate', 'section': None},
        {'name': '김철수, 오늘도 화이팅', 'kind': 'ContactFriendDelegate', 'section': '친구'}]})
    found = server.kakao_search('공사')['results']
    assert [(row['type'], row.get('title') or row.get('name')) for row in found] == [('chat', '공사팀'), ('friend', '김철수')]

    monkeypatch.setattr(qt_controller, 'find_chat_window', lambda room: 11 if room == 'A' else None)
    close = Mock(return_value={'closed': True})
    monkeypatch.setattr(qt_controller, 'close_chat_window', close)
    assert server.kakao_close_room('A') == {'message': "Closed 'A'"}
    assert 'not open' in server.kakao_close_room('B')['message']
    close.assert_called_once_with('A')

    monkeypatch.setattr(qt_controller, 'list_participants', lambda room: {
        'participants': [{'name': 'Kim', 'raw_label': '방장, Kim', 'role': '방장'}, {'name': 'Lee', 'role': None}], 'count': 2})
    assert server.kakao_list_participants('A')['participants'] == [{'name': 'Kim', 'role': '방장'}, {'name': 'Lee'}]

    # A requested count returns only the newest ones, whatever the reader loaded.
    many = [{'sender': 'A', 'time': '오전 9:00', 'date': '2026년 11월 17일 화요일', 'text': f'm{i}'} for i in range(60)]
    read_mock = Mock(return_value={'success': True, 'parsed': {'room_name': 'A', 'messages': many}})
    monkeypatch.setattr(qt_controller, 'read_chat_messages', read_mock)
    assert len(server.kakao_read_messages('A')['messages']) == 60
    assert [m['text'] for m in server.kakao_read_messages('A', max_messages=2)['messages']] == ['m58', 'm59']
    assert read_mock.call_args.args == ('A', None, 2)

    # The old KakaoTalk client still answers through its own backend.
    monkeypatch.setattr(qt_controller, 'available', lambda: False)
    monkeypatch.setattr(controller, 'list_chats_legacy', lambda limit=50: {'chats': [{'title': 'LegacyRoom'}]})
    assert server.kakao_list_chats()['chats'][0]['title'] == 'LegacyRoom'
    monkeypatch.setattr(controller, 'close_chat_window', lambda room: {'success': True, 'closed': True, 'hwnd': 5})
    assert server.kakao_close_room('A')['closed'] is True
    assert server.kakao_list_friends()['code'] == 'unsupported_client'

    # Multi-room monitor routing on server
    fake_monitor = Mock()
    fake_monitor.stop.return_value = {'success': True, 'message': 'Stopped A'}
    fake_monitor.get_events.return_value = [{'room_name': 'A', 'keyword': 'hi'}]
    fake_monitor.status.return_value = {'monitoring': True, 'baseline_ready': True}
    monkeypatch.setattr(controller, '_chat_monitor', fake_monitor)
    assert server.kakao_stop_monitor('A')['message'] == 'Stopped A'
    fake_monitor.stop.assert_called_once_with('A')
    ev = asyncio.run(server.kakao_get_monitor_events(room_name='A'))
    assert ev['event_count'] == 1 and ev['monitoring'] is True
    fake_monitor.get_events.assert_called_once_with(0, 'A')


def test_trimmed_environment_gets_the_windows_basics_back(monkeypatch):
    import os
    from kakao_mcp import winenv
    for name in ('SystemRoot', 'WINDIR', 'TEMP', 'TMP', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA'):
        monkeypatch.delenv(name, raising=False)
    winenv.ensure()
    assert os.path.isdir(os.environ['SystemRoot']) and os.path.isdir(os.environ['TEMP'])
    assert os.path.isdir(os.environ['USERPROFILE']) and os.path.isdir(os.environ['LOCALAPPDATA'])
    assert os.path.isdir(winenv.documents_folder())
