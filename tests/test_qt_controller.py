"""Qt KakaoTalk backend: what each call asks the UI worker to do."""
from pathlib import Path
from unittest.mock import Mock

from kakao_mcp import qt_controller as qt, ui_lock


def test_nested_ui_operations_release_lock_after_error():
    try:
        with qt.operation(), qt.operation():
            raise ValueError('interrupted')
    except ValueError:
        pass
    assert ui_lock._lock_state.held is False
    with qt.operation():
        assert ui_lock._lock_state.held is True


def test_monitor_only_emits_new_occurrences(monkeypatch):
    from kakao_mcp import backend
    monitor = qt.legacy.ChatMonitor()
    msg = {'date': 'day', 'time': '10:00', 'text': 'repeat', 'sender': 'A'}
    baseline = {'success': True, 'parsed': {'messages': [msg]}}
    repeated = {'success': True, 'parsed': {'messages': [msg, msg]}}
    read = Mock(side_effect=[baseline, repeated, repeated])
    monkeypatch.setattr(backend, 'read_chat_messages', read)
    monitor._keywords = ['repeat']
    monitor._load_initial_messages()
    monitor._check_for_new_messages()
    monitor._check_for_new_messages()
    assert [e['trigger_message'] for e in monitor.get_events()] == [msg]
    assert monitor.get_events() == []


def test_default_read_is_the_exposed_room_without_keyboard_or_clipboard(monkeypatch):
    payload = {'messages': [{'text': 'recent', 'sender': None}], 'partial': True}
    bridge = Mock(return_value=payload)
    monkeypatch.delenv('KAKAO_QT_READ_MODE', raising=False)
    monkeypatch.setattr(qt, 'call', bridge)
    assert qt.read_chat_messages('fixture')['parsed'] == payload
    assert qt.read_chat_messages('fixture', monitoring=True, max_messages=30)['parsed'] == payload
    for old_name in ('uia', 'auto', 'background'):
        assert qt.read_chat_messages('fixture', old_name)['parsed'] == payload
    assert all(call == (('read',), {'room': 'fixture'}) for call in bridge.call_args_list)
    assert bridge.call_count == 5


def test_a_requested_count_pages_up_instead_of_copying(monkeypatch):
    payload = {'messages': [{'text': 'm', 'sender': 'A', 'date': 'day'}]}
    bridge = Mock(return_value=payload)
    monkeypatch.delenv('KAKAO_QT_READ_MODE', raising=False)
    monkeypatch.setattr(qt, 'call', bridge)
    assert qt.read_chat_messages('fixture', None, 120)['parsed'] == payload
    bridge.assert_called_once_with('read', room='fixture', min_messages=120)
    bridge.reset_mock()
    qt.read_chat_messages('fixture', 'background', scroll_pages=3)
    bridge.assert_called_once_with('read', room='fixture', scroll_pages=3)
    bridge.reset_mock()
    assert not qt.read_chat_messages('fixture', scroll_pages=-1)['success']
    assert not qt.read_chat_messages('fixture', 'everything')['success']
    bridge.assert_not_called()


def test_complete_read_copies_and_parses_sender_date_and_urls(monkeypatch):
    raw = '2026년 11월 12일 목요일\n[A] [오전 9:03] https://example.org'
    bridge = Mock(return_value={'raw_text': raw})
    monkeypatch.setattr(qt, 'call', bridge)
    monkeypatch.delenv('KAKAO_QT_READ_MODE', raising=False)
    data = qt.read_chat_messages('fixture', 'complete')['parsed']
    assert data['messages'][0]['date'] == '2026년 11월 12일 목요일'
    assert data['messages'][0]['sender'] == 'A'
    assert data['messages'][0]['urls'] == ['https://example.org']
    assert data['room_name'] == 'fixture' and data['read_method'] == 'uia_clipboard'
    bridge.assert_called_once_with('copy', room='fixture')


def test_read_failure_is_reported_with_its_code(monkeypatch):
    error = RuntimeError('Multiple open rooms have this name')
    error.code = 'room_ambiguous'
    monkeypatch.setattr(qt, 'call', Mock(side_effect=error))
    result = qt.read_chat_messages('duplicate')
    assert not result['success'] and result['code'] == 'room_ambiguous'


def test_clipboard_restoration_preserves_a_concurrent_user_copy():
    clipboard = qt.legacy.win32clipboard
    clipboard.GetClipboardSequenceNumber.return_value = 3
    qt.legacy._restore_plain_clipboard((1, 'original'), 1, 2)
    clipboard.EmptyClipboard.assert_not_called()
    clipboard.GetClipboardSequenceNumber.return_value = 2
    qt.legacy._restore_plain_clipboard((1, 'original'), 1, 2)
    clipboard.SetClipboardText.assert_called_once_with('original', qt.legacy.win32con.CF_UNICODETEXT)


def test_server_read_opens_the_room_and_selects_the_read_path(monkeypatch):
    from kakao_mcp import server
    monkeypatch.setattr(qt, 'available', lambda: True)
    monkeypatch.delenv('KAKAO_QT_READ_MODE', raising=False)
    opened = Mock()
    monkeypatch.setattr(server.delivery, 'resolve', opened)
    visible = {'room_name': 'fixture', 'read_method': 'uia',
               'messages': [{'text': 'older', 'sender': 'A'}, {'text': 'latest https://example.org', 'sender': None,
                                                                'urls': ['https://example.org']}]}
    bridge = Mock(side_effect=[visible, visible, {'raw_text': '[A] [오전 9:30] history'}, visible])
    monkeypatch.setattr(qt, 'call', bridge)
    assert server.kakao_read_messages('fixture')['read_method'] == 'uia'
    assert [m['text'] for m in server.kakao_read_messages('fixture', max_messages=1)['messages']] == [
        'latest https://example.org']
    assert server.kakao_read_messages('fixture', read_mode='complete')['read_method'] == 'uia_clipboard'
    assert [row['url'] for row in server.kakao_extract_links('fixture')['links']] == ['https://example.org']
    assert [c.args[0] for c in bridge.call_args_list] == ['read', 'read', 'copy', 'read']
    assert bridge.call_args_list[1].kwargs == {'room': 'fixture', 'min_messages': 1}
    assert opened.call_count == 4
    assert server.kakao_read_messages('fixture', max_messages=0)['code'] == 'invalid_argument'


def test_open_room_only_comes_to_the_front_when_asked(monkeypatch):
    from kakao_mcp import server
    monkeypatch.setattr(qt, 'available', lambda: True)
    monkeypatch.setattr(qt, 'find_chat_window', lambda room: 42)
    activate = Mock()
    monkeypatch.setattr(qt, 'bring_window_to_front', activate)
    assert server.kakao_open_room('fixture') == {'message': "Opened 'fixture'"}
    activate.assert_not_called()
    server.kakao_open_room('fixture', focus=True)
    activate.assert_called_once_with(42)


def test_deferred_legacy_baseline_does_not_report_existing_messages(monkeypatch):
    from kakao_mcp import backend
    monitor = qt.legacy.ChatMonitor()
    msg = {'sender': 'A', 'text': 'match', 'time': '9:00'}
    initial = {'success': True, 'parsed': {'messages': [msg]}}
    later = {'success': True, 'parsed': {'messages': [msg, msg]}}
    read = Mock(side_effect=[{'success': False, 'deferred': True}, initial, later])
    monkeypatch.setattr(backend, 'read_chat_messages', read)
    monitor._keywords = ['match']
    monitor._load_initial_messages()
    assert not monitor.baseline_ready
    monitor._check_for_new_messages()
    assert monitor.baseline_ready and not monitor.get_events()
    monitor._check_for_new_messages()
    assert len(monitor.get_events()) == 1


def test_controller_actions_ask_the_worker_for_the_expected_action(monkeypatch):
    bridge = Mock(return_value={})
    monkeypatch.setattr(qt, 'call', bridge)
    monkeypatch.setattr(qt, 'find_chat_window', lambda room: 5)
    qt.close_chat_window('팀방')
    qt.list_chats()
    qt.list_chats(False, 30)
    qt.list_chats(True, 30)
    qt.list_friends()
    qt.search('홍길동')
    qt.list_participants('팀방')
    assert [(c.args[0], c.kwargs) for c in bridge.call_args_list] == [
        ('close', {'room': '팀방'}), ('chats', {}), ('chats', {'limit': 30}), ('chats', {}), ('friends', {}),
        ('search', {'query': '홍길동'}), ('participants', {'room': '팀방', 'qt': True, 'hwnd': 5})]
    assert not hasattr(qt, 'inspect_ui')


def test_worker_timeouts_match_how_long_each_action_can_take(monkeypatch):
    monkeypatch.setattr(qt, '_qt_windows', lambda: [(17, 23, '카카오톡')])
    req = Mock(return_value={'ok': True})
    monkeypatch.setattr(qt.bridge, 'request', req)

    def timeout(action, **arguments):
        qt.call(action, **arguments)
        return req.call_args.args[1]
    for action in ('close', 'read', 'rooms', 'search', 'health'):
        assert timeout(action, room='r') == 10
    assert timeout('read', room='r', scroll_pages=4) == 75
    assert timeout('read', room='r', min_messages=300) == 75
    assert timeout('chats') == 180 and timeout('friends') == 180
    assert timeout('chats', limit=40) == 30
    assert timeout('participants', room='r') == 20
    assert timeout('download', room='r', budget_ms=90000) == 330
    assert timeout('read', room='r', until_date='2026-12-02') == 75


def test_ps1_files_have_utf8_bom():
    root = Path(__file__).resolve().parents[1]
    for rel in ('src/kakao_mcp/qt_uia.ps1', 'tests/test_qt_ui.ps1'):
        assert (root / rel).read_bytes().startswith(b'\xef\xbb\xbf'), f'Missing UTF-8 BOM: {rel}'


class Screen:
    """One KakaoTalk (pid 7) whose main window (100) is shown or not; what was started and asked is kept."""

    def __init__(self, monkeypatch, shown, windows=((7, 100, '카카오톡'), (7, 101, '')), age=3600):
        from kakao_mcp import desktops
        self.shown, self.started, self.asked, self.clock = list(shown), [], [], 0.0
        monkeypatch.setattr(qt, '_age', lambda pid: age, raising=False)
        monkeypatch.setattr(qt, '_qt_windows', lambda: list(windows))
        monkeypatch.setattr(qt.win32gui, 'IsWindowVisible', self.visible)
        monkeypatch.setattr(desktops, 'image_path', lambda pid: 'C:/k/KakaoTalk.exe')
        monkeypatch.setattr(desktops, 'here', lambda: 'SomeDesktop', raising=False)
        monkeypatch.setattr(desktops, 'start', self.start)
        monkeypatch.setattr(qt.time, 'sleep', self.sleep)
        monkeypatch.setattr(qt.time, 'monotonic', lambda: self.clock)
        monkeypatch.setattr(qt.bridge, 'request', lambda payload, timeout: self.asked.append(payload['action']) or {'chats': []})

    def visible(self, hwnd):
        if hwnd != 100:
            return False
        return self.shown.pop(0) if len(self.shown) > 1 else self.shown[0]

    def sleep(self, seconds):
        self.clock += seconds

    def start(self, command, **options):
        self.started.append((list(command), options.get('desktop'), options.get('leave_job'), options.get('environment')))
        self.shown = [True]
        return type('Started', (), {'close': lambda self: None})()


def test_a_main_window_that_was_closed_is_opened_again(monkeypatch):
    # KakaoTalk whose main window is closed goes on running next to the clock, and every tool answered
    # "KakaoTalk main window not found" (an AI tool then ended KakaoTalk by force). Starting KakaoTalk's
    # program once more makes the running one show its window, as the user's double click on its icon does.
    screen = Screen(monkeypatch, [False])
    assert qt.call('chats') == {'chats': []}
    assert screen.started == [(['C:/k/KakaoTalk.exe'], 'SomeDesktop', True, 'user')]      # on the desktop it runs on
    assert screen.asked == ['chats']
    qt.call('chats')
    assert len(screen.started) == 1             # the window is there: nothing is started


def test_kakaotalk_that_is_starting_is_given_a_moment(monkeypatch):
    # While KakaoTalk starts, its window is not shown for a moment. That is not a closed window.
    screen = Screen(monkeypatch, [False, False, False, True])
    assert qt.call('chats') == {'chats': []}
    assert screen.started == [] and 0 < screen.clock < 2.5


def test_kakaotalk_that_started_just_now_gets_longer(monkeypatch):
    # A start takes longer on a slow PC (and after a move there is the login in between). Starting KakaoTalk
    # a second time in the middle of its start helps nothing.
    screen = Screen(monkeypatch, [False] * 40 + [True], age=5)         # its window comes after four seconds
    assert qt.call('chats') == {'chats': []}
    assert screen.started == [] and 3 < screen.clock < 6
    unknown = Screen(monkeypatch, [False] * 40 + [True], age=None)     # Windows does not say when it started
    qt.call('chats')
    assert len(unknown.started) == 1


def test_a_window_that_does_not_come_back_leaves_the_answer_to_the_worker(monkeypatch):
    from kakao_mcp import desktops
    screen = Screen(monkeypatch, [False])
    monkeypatch.setattr(desktops, 'start', lambda command, **options: screen.started.append(list(command)) or type('Started', (), {'close': lambda self: None})())
    assert qt.call('chats') == {'chats': []}    # (the worker says what KakaoTalk shows instead)
    assert len(screen.started) == 1 and screen.clock < 20


def test_kakaotalk_without_a_window_of_that_title_is_left_to_the_worker(monkeypatch):
    screen = Screen(monkeypatch, [False], windows=((7, 101, '어느 방'),))
    assert qt.call('rooms') == {'chats': []}
    assert screen.started == [] and screen.clock == 0
