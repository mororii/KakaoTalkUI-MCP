"""The send contract: one call sends once, and every item reports sent / not_sent / unconfirmed."""
import asyncio
from unittest.mock import Mock

import pytest

from kakao_mcp import delivery as d, qt_controller as qt, controller as legacy, server
from kakao_mcp.qt_bridge import WorkerError


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(d, 'resolve', Mock(side_effect=lambda name: d.Room(name, 23, 17, True)))
    send = Mock(return_value={'sent': True, 'confirmation': 'new_room_bubble'})
    monkeypatch.setattr(d, 'dispatch', send)
    monkeypatch.setattr(d.time, 'sleep', lambda _: None)
    return send


def statuses(result):
    return [row['status'] for row in result['results']]


def test_every_call_sends_again_without_receipts_or_replay(fake):
    first = server.kakao_send_message('one', 'message')
    second = server.kakao_send_message('one', 'message')
    assert first['success'] and second['success'] and fake.call_count == 2
    assert first['results'] == [{'room': 'one', 'status': 'sent', 'confirmation': 'new_room_bubble'}]
    assert 'request_id' not in first and 'replayed' not in first


def test_bulk_goes_on_after_a_room_that_cannot_be_opened(fake):
    def resolve(name):
        if name == 'two':
            raise d.DeliveryError('room_not_found', "No chat room or friend named 'two'")
        return d.Room(name, 23, 17, True)
    d.resolve.side_effect = resolve
    result = server.kakao_send_bulk(['one', 'two', 'three'], 'notice')
    assert statuses(result) == ['sent', 'not_sent', 'sent']
    assert not result['success'] and result['sent_count'] == 2 and result['code'] == 'room_not_found'
    assert [call.args[0].name for call in fake.call_args_list] == ['one', 'three']


def test_lost_reply_is_unconfirmed_and_never_retried(fake):
    fake.side_effect = RuntimeError('UI Automation timed out after 15s')
    result = server.kakao_send_message('one', 'message')
    assert statuses(result) == ['unconfirmed'] and not result['success']
    fake.assert_called_once()


def test_refusal_before_sending_is_not_sent(fake):
    fake.side_effect = WorkerError({'error': 'Chat has an existing draft', 'before_send': True, 'code': 'draft_exists'})
    result = server.kakao_send_message('one', 'message')
    assert statuses(result) == ['not_sent'] and result['code'] == 'draft_exists'


def test_unconfirmed_outcome_from_the_worker_keeps_its_reason(fake):
    fake.return_value = {'success': False, 'code': 'send_unconfirmed', 'error': 'bubble not seen'}
    result = server.kakao_send_message('one', 'message')
    assert statuses(result) == ['unconfirmed'] and 'bubble not seen' in result['error']


def test_a_failed_file_skips_the_rest_of_that_room_only(fake, tmp_path):
    files = [tmp_path / f'{index}.txt' for index in range(3)]
    for file in files:
        file.touch()
    fake.side_effect = [{'sent': True}, RuntimeError('dialog closed'), {'sent': True}]
    result = server.kakao_send_file('one', [str(file) for file in files])
    assert statuses(result) == ['sent', 'unconfirmed', 'not_attempted']
    assert [row['file'] for row in result['results']] == ['0.txt', '1.txt', '2.txt']
    assert fake.call_count == 2


def test_attachments_are_checked_before_any_room_is_opened(fake, tmp_path):
    photo = tmp_path / 'photo.png'
    photo.touch()
    document = tmp_path / 'report.pdf'
    document.touch()
    for call in (lambda: server.kakao_send_file('one', ['relative.txt']),
                 lambda: server.kakao_send_file('one', [str(tmp_path / 'missing.txt')]),
                 lambda: server.kakao_send_image('one', [str(document)])):
        with pytest.raises(d.DeliveryError) as error:
            call()
        assert error.value.code == 'invalid_argument'
    d.resolve.assert_not_called()
    assert server.kakao_send_image('one', [str(photo)])['success']
    assert fake.call_args.args[1:3] == ('image', str(photo.resolve()))


def test_the_same_content_to_the_same_room_goes_once_per_call(fake):
    assert len(server.kakao_send_bulk(['one', 'one', 'two'], 'notice')['results']) == 2
    assert fake.call_count == 2


def test_empty_arguments_are_rejected(fake):
    for call in (lambda: server.kakao_send_message(' ', 'x'), lambda: server.kakao_send_message('one', ''),
                 lambda: server.kakao_send_bulk([], 'x'), lambda: server.kakao_send_mention('one', '', 'x')):
        with pytest.raises(d.DeliveryError):
            call()
    fake.assert_not_called()


@pytest.mark.parametrize('setting,value', [('KAKAO_MCP_BLOCKED_ROOMS', 'two'),
                                          ('KAKAO_MCP_ALLOWED_ROOMS', 'one'),
                                          ('KAKAO_MCP_MAX_BULK_ROOMS', '1'),
                                          ('KAKAO_MCP_READ_ONLY', '1')])
def test_owner_policy_denies_before_the_first_room(fake, monkeypatch, setting, value):
    monkeypatch.setenv(setting, value)
    with pytest.raises(d.DeliveryError) as error:
        server.kakao_send_bulk(['one', 'two'], 'test')
    assert error.value.code == 'policy_denied'
    d.resolve.assert_not_called()
    fake.assert_not_called()


@pytest.mark.parametrize('use_qt', [False, True])
def test_closed_exact_room_is_opened_through_search(monkeypatch, use_qt):
    impl = qt if use_qt else legacy
    monkeypatch.setattr(qt, 'available', lambda: use_qt)
    monkeypatch.setattr(impl, 'find_chat_window', Mock(side_effect=[None, 71]))
    open_room = Mock(return_value={'success': True, 'hwnd': 23})
    monkeypatch.setattr(impl, 'search_and_open_room', open_room)
    legacy.win32process.GetWindowThreadProcessId.return_value = (5, 17)
    room = d.resolve('fixture')
    assert (room.hwnd, room.pid, room.is_qt) == (23, 17, use_qt)
    open_room.assert_called_once_with('fixture')
    with pytest.raises(d.DeliveryError, match='changed'):
        room.verify()
    open_room.return_value = {'success': False, 'code': 'room_not_found', 'error': 'no such room'}
    impl.find_chat_window.side_effect = [None]
    with pytest.raises(d.DeliveryError) as error:
        d.resolve('missing')
    assert error.value.code == 'room_not_found'


def test_qt_requests_are_one_worker_call_per_item(monkeypatch):
    worker = Mock(return_value={'sent': True, 'confirmation': 'room_bubble'})
    monkeypatch.setattr(d.bridge, 'request', worker)
    room = d.Room('fixture', 23, 17, True)
    target = dict(room='fixture', hwnd=23, process_id=17, qt=True)
    assert d.dispatch(room, 'text', '안녕하세요', None) == {'sent': True, 'confirmation': 'room_bubble'}
    assert worker.call_args.args == (dict(action='send', text='안녕하세요', verify_bubble=True, **target), 15)
    d.dispatch(room, 'file', 'C:/a.pdf', None)
    assert worker.call_args.args == (dict(action='file', path='C:/a.pdf', **target), 45)
    d.dispatch(room, 'image', 'C:/a.png', None)
    assert worker.call_args.args == (dict(action='file', path='C:/a.png', attach_kind='image', **target), 45)
    d.dispatch(room, 'mention', 'hello', 'Kim')
    assert worker.call_args.args == (dict(action='mention', text='hello', mention='Kim', **target), 15)
    assert worker.call_count == 4


def test_legacy_mention_preserves_draft_and_never_sends_blind_enter(monkeypatch):
    monkeypatch.setattr(legacy, 'find_chat_window', lambda name: 1)
    monkeypatch.setattr(legacy, 'find_chat_input', lambda *args: 2)
    monkeypatch.setattr(legacy, '_edit_text', lambda _: 'my draft')
    key = Mock()
    monkeypatch.setattr(legacy, '_press_key', key)
    assert legacy.send_mention_message('fixture', 'Alice', 'test')['code'] == 'draft_exists'
    key.assert_not_called()
    legacy.win32api.SendMessage.assert_not_called()
    monkeypatch.setattr(legacy, '_edit_text', lambda _: '')
    for name in ('bring_window_to_front', '_focus_control', '_require_focus'):
        monkeypatch.setattr(legacy, name, Mock())
    monkeypatch.setattr(legacy.time, 'sleep', Mock())
    monkeypatch.setattr(legacy.bridge, 'request', Mock(side_effect=RuntimeError('no exact mention candidate')))
    with pytest.raises(RuntimeError, match='no exact'):
        legacy.send_mention_message('fixture', 'Alice', 'test')
    assert all(args.args[0] != 13 for args in key.call_args_list)


def test_legacy_editor_uses_known_id_and_rejects_ambiguous_fallback(monkeypatch):
    gui = legacy.win32gui
    gui.EnumChildWindows.side_effect = lambda _, visit, arg: [visit(h, arg) for h in (11, 12, 13)]
    gui.GetClassName.return_value = legacy.config.KAKAO_EDIT_CLASS
    gui.IsWindowVisible.side_effect = lambda h: h != 13
    gui.GetDlgCtrlID.side_effect = lambda h: 1006 if h in (12, 13) else 1
    assert legacy.find_chat_input(1) == 12
    gui.GetDlgCtrlID.side_effect = lambda h: 2
    with pytest.raises(RuntimeError, match='Multiple'):
        legacy.find_chat_input(1)
    gui.IsWindowEnabled.side_effect = lambda h: h == 11
    assert legacy.find_chat_input(1) == 11


def test_new_bubble_requires_exact_new_content_and_an_anchored_tail():
    def row(text, outgoing=True):
        return (None, '10:34', text, False, False, outgoing)
    test = row('테스트')
    old = [row('one'), row('two'), test]

    def check(after):
        return d._new_bubble(old, after, 'text', '테스트', None)
    assert check(old + [test]) and check(old[1:] + [test])
    assert not check(old) and not check([test])
    assert not check(old + [row('테스트 수정')])
    assert not check(old + [row('테스트', False)])
    assert not check(old + [test, test])
    assert not d._new_bubble(None, [test], 'text', '테스트', None)


def test_new_bubble_accepts_file_name_variants(tmp_path):
    path = str(tmp_path / 'report.pdf')
    before = [(None, '10:34', '이전', False, False, True)]
    for label in ('report.pdf', '파일: report.pdf', '파일:report.pdf', '파일: report.pdf (1.2MB)'):
        after = before + [(None, '10:35', label, False, True, True)]
        assert d._new_bubble(before, after, 'file', path, None)
    assert not d._new_bubble(before, before + [(None, '10:35', '파일: other.pdf', False, True, True)], 'file', path, None)


def test_old_client_send_looks_for_the_new_bubble_and_reports_when_it_is_missing(monkeypatch):
    room = d.Room('Room', 11, 22, False)
    monkeypatch.setattr(d.Room, 'verify', lambda self: None)
    monkeypatch.setattr(d.legacy, 'find_chat_input', lambda _: 33)
    monkeypatch.setattr(d, '_submit', lambda *args, **kwargs: {'sent': True, 'confirmation': 'draft_cleared'})
    monkeypatch.setattr(d.time, 'sleep', lambda _: None)
    before = [('Other', '10:00', 'hi', False, False, False)]
    after_late = before + [('Me', '10:01', 'Test', False, False, True)]
    monkeypatch.setattr(d, '_conversation', Mock(side_effect=[
        (before, 'complete'), (before, 'complete'), (before, 'complete'), (after_late, 'complete')]))
    assert d.dispatch(room, 'text', 'Test', None) == {'sent': True, 'confirmation': 'new_room_bubble'}
    monkeypatch.setattr(d, '_conversation', Mock(return_value=(before, 'complete')))
    assert d.dispatch(room, 'text', 'Test', None)['code'] == 'send_unconfirmed'


def test_tool_list_is_the_working_set():
    names = {tool.name for tool in asyncio.run(server.app.list_tools())}
    assert names == {
        'kakao_health_check', 'kakao_self_check', 'kakao_list_open_rooms', 'kakao_list_chats', 'kakao_list_friends',
        'kakao_search', 'kakao_workspace',
        'kakao_open_room', 'kakao_close_room', 'kakao_list_participants', 'kakao_read_messages',
        'kakao_save_messages', 'kakao_extract_links', 'kakao_download_images', 'kakao_download_files',
        'kakao_send_message', 'kakao_send_bulk',
        'kakao_send_file', 'kakao_send_image', 'kakao_send_mention', 'kakao_start_monitor',
        'kakao_stop_monitor', 'kakao_get_monitor_events'}
    send = next(tool for tool in asyncio.run(server.app.list_tools()) if tool.name == 'kakao_send_message')
    assert set(send.inputSchema['properties']) == {'room_name', 'message'}


@pytest.mark.parametrize('label,expected', [
    ('홍길동, 내일 봅시다, 오후 3:07', dict(title='홍길동', last_message='내일 봅시다', time='오후 3:07')),
    ('팀채팅, 공사팀, 12명, 사진, 26. 12. 3.',
     dict(title='공사팀', last_message='사진', time='26. 12. 3.', kind='팀채팅', member_count=12)),
    ('김철수, 이영희, 박민수, 3명, 네, 알겠습니다, 어제',
     dict(title='김철수, 이영희, 박민수', last_message='네, 알겠습니다', time='어제', member_count=3)),
    ('나와의 채팅, 나, 메모', dict(title='나', last_message='메모', time=None, kind='나와의 채팅')),
    ('이름만', dict(title='이름만', last_message=None, time=None)),
])
def test_chat_row_text_is_split_into_title_message_and_time(label, expected):
    assert server._chat_row(label) == expected


def test_rooms_that_jumped_to_the_top_during_a_walk_are_kept_once():
    walked = ['홍길동, 안녕, 오후 2:10', '팀채팅, 공사팀, 5명, 사진, 어제']
    head = ['김철수, 방금 온 글, 오후 2:11', '홍길동, 새 글, 오후 2:11']
    assert server._with_moved_rooms(walked, head) == [head[0]] + walked
    assert server._with_moved_rooms(walked, []) == walked
