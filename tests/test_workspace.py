"""KakaoTalk on a desktop of its own (the workspace): the setting, where a call runs, and the helper that runs it there."""
import io
import json
import os
import threading
import time

import pytest

from kakao_mcp import server, workspace, workspace_backend


# ---------------------------------------------------------------- settings

def test_kakaotalk_is_worked_on_the_workspace_unless_the_users_screen_is_asked_for():
    # The workspace is how this program works. The user's own screen is the choice that has to be made.
    assert workspace.wanted({}) == 'hidden'
    for value in ('hidden', 'Hidden', ' workspace ', '숨김', '', 'sideways'):       # said, not said, not understood
        assert workspace.wanted({'KAKAOTALKUI_SCREEN': value}) == 'hidden'
    for value in ('normal', 'Normal', ' off ', '보통', '끔'):
        assert workspace.wanted({'KAKAOTALKUI_SCREEN': value}) == 'normal'


def test_a_word_the_mcp_settings_do_not_mean_leaves_it_to_the_settings_window(tmp_path, monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    monkeypatch.setattr(workspace, 'settings_file', lambda: tmp_path / 'settings.json')
    workspace.save_settings(screen='normal')
    assert workspace.wanted({'KAKAOTALKUI_SCREEN': 'sideways'}) == 'normal'
    assert workspace.wanted({'KAKAOTALKUI_SCREEN': 'hidden'}) == 'hidden'


def test_a_lock_code_is_plain_digits_or_nothing():
    assert workspace.lock_code({'KAKAOTALKUI_LOCK_PIN': ' 4071 '}) == '4071'
    for value in ('', '40a1', '４０７１', '12', '1' * 12):
        assert workspace.lock_code({'KAKAOTALKUI_LOCK_PIN': value}) == ''
    assert workspace.lock_code({}) == ''


def test_where_a_call_runs():
    assert workspace.plan('workspace', 'normal', None) == 'there'      # whoever moved it, the tools follow
    assert workspace.plan('workspace', 'hidden', 'kakaotalk_locked') == 'there'
    assert workspace.plan('normal', 'hidden', None) == 'move'           # the workspace is where the tools work
    assert workspace.plan('normal', 'hidden', 'kakaotalk_locked') == 'here'    # a lock nothing opened: not again by itself
    assert workspace.plan('normal', 'normal', None) == 'here'           # the user turned the workspace off
    assert workspace.plan('off', 'hidden', None) == 'here'              # the tool itself says "not running"


def test_what_is_remembered_is_kept_in_a_file(tmp_path, monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    assert workspace.state() == {}
    workspace.remember(held={'why': 'kakaotalk_locked'}, exe='C:/k/KakaoTalkUI.exe')
    assert workspace.state() == {'held': {'why': 'kakaotalk_locked'}, 'exe': 'C:/k/KakaoTalkUI.exe'}
    workspace.remember(held=None)
    assert workspace.state() == {'held': None, 'exe': 'C:/k/KakaoTalkUI.exe'}
    workspace.state_file().write_text('{broken', encoding='utf-8')
    assert workspace.state() == {}


# ---------------------------------------------------------------- routing

@pytest.fixture
def routing(tmp_path, monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    monkeypatch.delenv(workspace.BACKEND, raising=False)
    monkeypatch.setenv('KAKAOTALKUI_SCREEN', 'normal')         # (each test says when it is otherwise)
    calls = {'hide': 0, 'place': 0, 'closed': 0}
    where = {'now': 'normal'}

    def place():
        calls['place'] += 1
        return where['now']

    def hide():
        calls['hide'] += 1
        where['now'] = 'workspace'
        return {'screen': 'workspace'}

    monkeypatch.setattr(workspace, 'place', place)
    monkeypatch.setattr(workspace, 'hide', hide)
    monkeypatch.setattr(workspace, 'in_use', lambda: None)
    monkeypatch.setattr(workspace.backend, 'close', lambda: calls.__setitem__('closed', calls['closed'] + 1))
    return calls, where


def test_calls_follow_kakaotalk_to_the_workspace(routing):
    calls, where = routing
    where['now'] = 'workspace'
    assert workspace.route() is True
    assert calls['hide'] == 0


def test_with_nothing_set_the_first_call_moves_kakaotalk_to_the_workspace(routing, monkeypatch):
    calls, where = routing
    monkeypatch.delenv('KAKAOTALKUI_SCREEN')
    assert workspace.route() is True
    assert calls['hide'] == 1 and where['now'] == 'workspace'


def test_the_first_call_moves_kakaotalk_when_hidden_is_set(routing, monkeypatch):
    calls, where = routing
    monkeypatch.setenv('KAKAOTALKUI_SCREEN', 'hidden')
    assert workspace.route() is True
    assert calls['hide'] == 1 and where['now'] == 'workspace'
    assert workspace.route() is True
    assert calls['hide'] == 1


def test_kakaotalk_that_was_taken_out_goes_in_again_at_the_next_call(routing, monkeypatch):
    # "Use the workspace" in the settings means the tools work there. Taking KakaoTalk out does not turn the
    # setting off (two AI tools were tried on a PC where it had been taken out hours before, and all their work
    # ran on the user's screen). The mark earlier builds left in the file means nothing any more.
    calls, where = routing
    monkeypatch.setenv('KAKAOTALKUI_SCREEN', 'hidden')
    workspace.remember(out=True)
    assert workspace.route() is True
    assert calls['hide'] == 1 and where['now'] == 'workspace'


def test_a_call_that_only_looks_leaves_kakaotalk_where_it_is(routing, monkeypatch):
    # A health check, or a read that needs the real keyboard: KakaoTalk the user took out is not closed for it.
    calls, where = routing
    monkeypatch.setenv('KAKAOTALKUI_SCREEN', 'hidden')
    assert workspace.route(move=False) is False and calls['hide'] == 0
    where['now'] = 'workspace'
    assert workspace.route(move=False) is True              # hidden KakaoTalk is asked where it is


def test_a_lock_nothing_could_open_is_not_tried_again_by_itself(routing, monkeypatch):
    # A move that ended at a lock screen put KakaoTalk back on the user's screen. The next call must not close
    # and start it again only to end the same way: it works where KakaoTalk is...
    calls, _ = routing
    monkeypatch.setenv('KAKAOTALKUI_SCREEN', 'hidden')
    workspace.remember(held={'why': 'kakaotalk_locked', 'had_code': False})
    assert workspace.held() == 'kakaotalk_locked'
    assert workspace.route() is False and calls['hide'] == 0
    monkeypatch.setenv('KAKAOTALKUI_LOCK_PIN', '4071')      # ...until there is a lock code where there was none,
    assert workspace.held() is None
    assert workspace.route() is True and calls['hide'] == 1


def test_saving_the_settings_lets_kakaotalk_be_moved_again(routing, monkeypatch):
    calls, _ = routing
    monkeypatch.setenv('KAKAOTALKUI_SCREEN', 'hidden')
    workspace.remember(held={'why': 'lock_code_refused', 'had_code': True})
    assert workspace.held() == 'lock_code_refused' and workspace.route() is False
    workspace.save_settings(lock_code='9024')               # ...or the user gave another one in the settings window
    assert workspace.held() is None
    assert workspace.route() is True and calls['hide'] == 1


def test_the_status_says_what_the_next_call_does(routing, monkeypatch):
    # What an AI tool reads when it asks. "taken_out: true" told it nothing about what would happen next.
    _, where = routing
    monkeypatch.setenv('KAKAOTALKUI_SCREEN', 'hidden')
    told = workspace.status()
    assert (told['screen'], told['setting'], told['next_call']) == ('normal', 'hidden', 'moves_to_workspace')
    assert 'moves it there first' in told['message'] and 'restarts' in told['message'] and 'taken_out' not in told
    workspace.remember(held={'why': 'kakaotalk_locked', 'had_code': False})
    told = workspace.status()
    assert told['next_call'] == 'users_screen' and told['not_moved_because'] == 'kakaotalk_locked'
    assert 'lock' in told['message'] and '카카오톡 Workspace 설정' in told['message'] and '"hide"' in told['message']
    workspace.remember(held=None)
    monkeypatch.setenv('KAKAOTALKUI_SCREEN', 'normal')
    told = workspace.status()
    assert told['next_call'] == 'users_screen' and 'turned off' in told['message'] and 'not_moved_because' not in told
    where['now'] = 'workspace'
    told = workspace.status()
    assert told['next_call'] == 'workspace' and '"view"' in told['message'] and '카카오톡 Workspace' in told['message']
    where['now'] = 'off'
    assert workspace.status()['message'] == 'KakaoTalk is not running.'


def test_kakaotalk_the_user_is_in_is_not_moved(routing, monkeypatch):
    calls, _ = routing
    monkeypatch.setenv('KAKAOTALKUI_SCREEN', 'hidden')
    monkeypatch.setattr(workspace, 'in_use', lambda: 'KakaoTalk is the window in front')
    assert workspace.route() is False
    assert calls['hide'] == 0


def test_the_normal_setting_leaves_everything_as_it_was(routing):
    calls, _ = routing
    assert workspace.route() is False
    assert calls['hide'] == 0 and calls['closed'] == 1      # a helper left on the workspace is let go


def test_the_helper_on_the_workspace_never_forwards(routing, monkeypatch):
    calls, where = routing
    where['now'] = 'workspace'
    monkeypatch.setenv(workspace.BACKEND, '1')
    assert workspace.route() is False
    assert calls['place'] == 0


def test_a_move_that_fails_is_the_answer_of_the_call(routing, monkeypatch):
    monkeypatch.setenv('KAKAOTALKUI_SCREEN', 'hidden')

    def hide():
        raise RuntimeError('KakaoTalk did not exit when asked')

    monkeypatch.setattr(workspace, 'hide', hide)
    with pytest.raises(RuntimeError, match='did not exit'):
        workspace.route()


# ---------------------------------------------------------------- the helper process, with real pipes

class Helper:
    """workspace_backend.serve on real pipes, in a thread: what the started process is to the server."""

    def __init__(self):
        to_helper, self.stdin = os.pipe()
        self.out, from_helper = os.pipe()
        self.stdin = os.fdopen(self.stdin, 'wb', buffering=0)
        self.stdout = os.fdopen(self.out, 'rb')
        self._in, self._out = os.fdopen(to_helper, 'rb'), os.fdopen(from_helper, 'wb', buffering=0)
        self.code = None
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        try:
            workspace_backend.serve(self._in, self._out)
        finally:
            self.code = 0
            self._out.close()

    def poll(self):
        return self.code

    def kill(self):
        self.stdin.close()

    def wait(self, timeout=None):
        self.thread.join(timeout)
        return self.code

    def close(self):
        pass


@pytest.fixture
def helper(monkeypatch):
    started = []

    def start():
        started.append(Helper())
        return started[-1]

    proxy = workspace.Backend()
    monkeypatch.setattr(proxy, 'start', start)
    yield proxy, started
    proxy.close()


def test_a_tool_runs_in_the_helper_and_its_answer_comes_back(helper, monkeypatch):
    proxy, started = helper
    monkeypatch.setitem(server.TOOLS, 'kakao_search', lambda query: {'query': query, 'thread': threading.current_thread().name})
    answer = proxy.call('kakao_search', {'query': '회의'}, timeout=5)
    assert answer['query'] == '회의' and answer['thread'] != threading.current_thread().name
    proxy.call('kakao_search', {'query': 'x'}, timeout=5)
    assert len(started) == 1


def test_a_failure_in_the_helper_is_an_error_answer_with_its_code(helper, monkeypatch):
    proxy, _ = helper

    def refuse(room_name):
        error = RuntimeError("Expected one open chat named 'x'; found 0")
        error.candidates = ['x1', 'x2']
        raise error

    monkeypatch.setitem(server.TOOLS, 'kakao_open_room', refuse)
    answer = proxy.call('kakao_open_room', {'room_name': 'x'}, timeout=5)
    assert 'found 0' in answer['error'] and answer['code'] == 'not_found' and answer['candidates'] == ['x1', 'x2']


def test_only_tools_can_be_asked_of_the_helper(helper):
    proxy, _ = helper
    answer = proxy.call('main', {}, timeout=5)
    assert answer['code'] == 'invalid_argument' and 'main' in answer['error']


def test_a_tool_that_waits_is_awaited(helper, monkeypatch):
    proxy, _ = helper

    async def events(wait_sec=0):
        return {'event_count': 0, 'waited': wait_sec}

    monkeypatch.setitem(server.TOOLS, 'kakao_get_monitor_events', events)
    assert proxy.call('kakao_get_monitor_events', {'wait_sec': 0}, timeout=5) == {'event_count': 0, 'waited': 0}


def test_two_calls_at_once_get_their_own_answers(helper, monkeypatch):
    proxy, _ = helper

    def slow(query):
        time.sleep(0.4)
        return {'query': query}

    monkeypatch.setitem(server.TOOLS, 'kakao_search', slow)
    monkeypatch.setitem(server.TOOLS, 'kakao_list_open_rooms', lambda: {'rooms': []})
    answers = {}
    waiting = threading.Thread(target=lambda: answers.setdefault('slow', proxy.call('kakao_search', {'query': 'a'}, timeout=5)))
    waiting.start()
    time.sleep(0.05)
    began = time.monotonic()
    answers['fast'] = proxy.call('kakao_list_open_rooms', {}, timeout=5)
    quick = time.monotonic() - began
    waiting.join()
    assert answers == {'slow': {'query': 'a'}, 'fast': {'rooms': []}} and quick < 0.3


def test_a_helper_that_is_gone_is_started_again_for_the_next_call(helper, monkeypatch):
    proxy, started = helper
    monkeypatch.setitem(server.TOOLS, 'kakao_list_open_rooms', lambda: {'rooms': []})
    proxy.call('kakao_list_open_rooms', {}, timeout=5)
    started[0].kill()
    started[0].wait(5)
    assert proxy.call('kakao_list_open_rooms', {}, timeout=5) == {'rooms': []}
    assert len(started) == 2


def test_a_call_that_takes_too_long_ends_with_an_answer(helper, monkeypatch):
    proxy, started = helper
    monkeypatch.setitem(server.TOOLS, 'kakao_search', lambda query: time.sleep(3) or {})
    with pytest.raises(RuntimeError, match='did not answer'):
        proxy.call('kakao_search', {'query': 'a'}, timeout=0.3)
    assert proxy.process is None       # let go: the next call starts a fresh one


def test_the_lock_code_is_never_sent_to_the_helper(helper, monkeypatch):
    proxy, _ = helper
    monkeypatch.setattr(workspace_backend, 'unlock', lambda: {'locked': False})
    assert proxy.call('__unlock__', {}, timeout=5) == {'locked': False}      # the helper has the setting itself


def test_the_helper_types_the_code_of_the_settings(monkeypatch):
    from kakao_mcp import qt_controller
    asked = []
    monkeypatch.setattr(qt_controller, 'call', lambda action, **arguments: asked.append((action, arguments)) or {'locked': False, 'typed': 4})
    monkeypatch.setenv('KAKAOTALKUI_LOCK_PIN', '4071')
    assert workspace_backend.unlock() == {'locked': False, 'typed': 4}
    assert asked == [('unlock', {'code': '4071'})]


def test_without_a_code_nothing_is_typed(monkeypatch):
    from kakao_mcp import qt_controller
    monkeypatch.setattr(qt_controller, 'call', lambda *a, **k: (_ for _ in ()).throw(AssertionError('nothing to type')))
    monkeypatch.delenv('KAKAOTALKUI_LOCK_PIN', raising=False)
    answer = workspace_backend.unlock()
    assert answer['code'] == 'kakaotalk_locked' and 'KAKAOTALKUI_LOCK_PIN' in answer['error']


class Locked(RuntimeError):
    code = 'kakaotalk_locked'


@pytest.fixture
def lock_screen(monkeypatch):
    """KakaoTalk that locked itself: tools fail until the lock screen is opened."""
    screen = {'locked': True, 'opens': True, 'unlocks': 0, 'runs': 0}

    def a_tool(**arguments):
        screen['runs'] += 1
        if screen['locked']:
            raise Locked('KakaoTalk is in lock mode.')
        return {'done': True}

    def unlock():
        screen['unlocks'] += 1
        if not screen['opens']:
            raise RuntimeError('KakaoTalk did not accept the lock code.')
        screen['locked'] = False
        return {'locked': False, 'typed': 4}

    monkeypatch.setitem(server.TOOLS, 'kakao_read_messages', a_tool)
    monkeypatch.setitem(server.TOOLS, 'kakao_send_message', a_tool)
    monkeypatch.setattr(workspace, 'unlock', unlock)
    monkeypatch.setenv('KAKAOTALKUI_LOCK_PIN', '4071')
    return screen


def test_a_lock_that_came_by_itself_is_opened_and_the_call_runs(lock_screen):
    answer = workspace_backend.answer({'id': 1, 'tool': 'kakao_read_messages', 'arguments': {'room_name': '방'}})
    assert answer == {'id': 1, 'result': {'done': True}} and lock_screen['unlocks'] == 1 and lock_screen['runs'] == 2


def test_a_send_is_not_repeated_after_the_lock_is_opened(lock_screen):
    answer = workspace_backend.answer({'id': 1, 'tool': 'kakao_send_message', 'arguments': {'room_name': '방', 'message': 'x'}})
    assert answer['code'] == 'kakaotalk_locked' and 'open now' in answer['error']
    assert lock_screen['unlocks'] == 1 and lock_screen['runs'] == 1 and lock_screen['locked'] is False


def test_a_lock_that_does_not_open_is_the_answer(lock_screen, monkeypatch):
    lock_screen['opens'] = False
    answer = workspace_backend.answer({'id': 1, 'tool': 'kakao_read_messages', 'arguments': {}})
    assert answer['code'] == 'kakaotalk_locked' and lock_screen['runs'] == 1
    monkeypatch.delenv('KAKAOTALKUI_LOCK_PIN')
    lock_screen['opens'], lock_screen['unlocks'] = True, 0
    answer = workspace_backend.answer({'id': 2, 'tool': 'kakao_read_messages', 'arguments': {}})
    assert answer['code'] == 'kakaotalk_locked' and lock_screen['unlocks'] == 0      # no code: nothing is typed


def test_a_send_that_answers_locked_is_opened_and_not_repeated(lock_screen, monkeypatch):
    # A send does not fail with an error: it answers "not_sent" and the code. That answer went back as it was,
    # and nobody can type the lock code into a KakaoTalk nobody sees.
    def send(**arguments):
        lock_screen['runs'] += 1
        return {'success': False, 'sent_count': 0, 'code': 'kakaotalk_locked', 'error': 'Sent 0 of 1. First problem: lock mode',
                'results': [{'room': '방', 'status': 'not_sent', 'code': 'kakaotalk_locked'}]}

    monkeypatch.setitem(server.TOOLS, 'kakao_send_message', send)
    answer = workspace_backend.answer({'id': 1, 'tool': 'kakao_send_message', 'arguments': {'room_name': '방', 'message': 'x'}})
    told = answer['result']
    assert told['code'] == 'kakaotalk_locked' and 'open now' in told['error'] and told['results'][0]['status'] == 'not_sent'
    assert lock_screen['unlocks'] == 1 and lock_screen['runs'] == 1 and lock_screen['locked'] is False


def test_on_the_users_screen_the_kept_code_opens_the_lock_too(lock_screen, monkeypatch):
    # KakaoTalk came up locked on the user's screen (an AI tool had restarted it) and every tool answered "enter
    # the lock code in the KakaoTalk window", with the code kept in the settings.
    monkeypatch.setattr(workspace, 'route', lambda move=True: False)
    monkeypatch.delenv(workspace.BACKEND, raising=False)

    def kakao_read_messages(room_name):
        return server.TOOLS['kakao_read_messages'](room_name=room_name)

    def kakao_send_message(room_name, message):
        return server.TOOLS['kakao_send_message'](room_name=room_name)

    assert server.run_tool(kakao_read_messages, ('방',), {}) == {'done': True}
    assert lock_screen['unlocks'] == 1 and lock_screen['runs'] == 2
    lock_screen.update(locked=True, unlocks=0, runs=0)
    with pytest.raises(Exception) as told:
        server.run_tool(kakao_send_message, ('방', 'x'), {})
    assert told.value.code == 'kakaotalk_locked' and 'open now' in str(told.value)
    assert lock_screen['unlocks'] == 1 and lock_screen['runs'] == 1 and lock_screen['locked'] is False
    lock_screen.update(locked=True, opens=False, unlocks=0, runs=0)
    with pytest.raises(Locked):                                    # a code that does not open it: the first answer stands
        server.run_tool(kakao_read_messages, ('방',), {})
    assert lock_screen['runs'] == 1


def test_nothing_is_typed_while_the_user_is_at_kakaotalk(monkeypatch):
    # On the user's own screen. KakaoTalk in front and a key or the mouse used just now: the user is at the lock
    # screen, typing the code themselves. In front alone is not that: KakaoTalk that was started a moment ago
    # stands in front with its lock screen and nobody at it (found on the real one: the code was never typed).
    from kakao_mcp import desktops, qt_controller
    typed, idle, slept = [], [0.2], []
    clock = iter(range(10_000))
    monkeypatch.setattr(desktops, 'idle_seconds', lambda: idle[0], raising=False)
    monkeypatch.setattr(workspace.time, 'sleep', slept.append)
    monkeypatch.setattr(workspace.time, 'monotonic', lambda: next(clock) / 4)
    monkeypatch.setattr(qt_controller, 'call', lambda action, **arguments: typed.append(action) or {'locked': False, 'typed': 4})
    monkeypatch.setenv('KAKAOTALKUI_LOCK_PIN', '4071')
    monkeypatch.delenv(workspace.BACKEND, raising=False)
    monkeypatch.setattr(workspace, 'in_use', lambda: 'KakaoTalk is the window in front')
    answer = workspace.unlock()                                     # at it for as long as is waited
    assert answer['code'] == 'kakaotalk_locked' and 'at the lock screen' in answer['error'] and typed == []
    assert 'again in a few seconds' in answer['error'] and slept and sum(slept) <= 5
    idle[0] = 30.0                                                  # in front, nobody at it
    assert workspace.unlock() == {'locked': False, 'typed': 4} and typed == ['unlock']
    seen = iter([0.1, 0.1, 0.1, 9.0, 9.0, 9.0])                     # the user lets go while it waits
    monkeypatch.setattr(desktops, 'idle_seconds', lambda: next(seen))
    assert workspace.unlock() == {'locked': False, 'typed': 4} and typed == ['unlock'] * 2
    monkeypatch.setattr(desktops, 'idle_seconds', lambda: 0.0)
    monkeypatch.setenv(workspace.BACKEND, '1')                      # the helper on the workspace: nobody is there
    assert workspace.unlock() == {'locked': False, 'typed': 4} and typed == ['unlock'] * 3
    monkeypatch.delenv(workspace.BACKEND)
    monkeypatch.setattr(workspace, 'in_use', lambda: None)          # the user is at another program
    assert workspace.unlock() == {'locked': False, 'typed': 4} and typed == ['unlock'] * 4
    assert '4071' not in str(answer)


def test_serve_answers_one_line_for_one_line(monkeypatch):
    monkeypatch.setitem(server.TOOLS, 'kakao_list_open_rooms', lambda: {'rooms': ['가']})
    out = io.BytesIO()
    workspace_backend.serve(io.BytesIO(b'{"id": 7, "tool": "kakao_list_open_rooms", "arguments": {}}\n'), out, wait=True)
    assert json.loads(out.getvalue()) == {'id': 7, 'result': {'rooms': ['가']}}
    assert out.getvalue().isascii()


# ---------------------------------------------------------------- the server sends calls there

def test_a_tool_call_goes_to_the_workspace_when_kakaotalk_is_there(monkeypatch):
    sent = []
    monkeypatch.setattr(workspace, 'route', lambda move=True: True)
    monkeypatch.setattr(workspace, 'forward', lambda name, arguments: sent.append((name, arguments)) or {'rooms': []})

    def kakao_read_messages(room_name, max_messages=None):
        raise AssertionError('must not run on this desktop')

    assert server.run_tool(kakao_read_messages, ('방',), {'max_messages': 5}) == {'rooms': []}
    assert sent == [('kakao_read_messages', {'room_name': '방', 'max_messages': 5})]


def test_a_tool_call_runs_here_when_kakaotalk_is_here(monkeypatch):
    monkeypatch.setattr(workspace, 'route', lambda move=True: False)
    assert server.run_tool(lambda room_name: {'room': room_name}, ('방',), {}) == {'room': '방'}


def test_the_health_check_says_which_screen_and_what_comes_next(monkeypatch):
    monkeypatch.setattr(workspace, 'route', lambda move=True: True)
    monkeypatch.setattr(workspace, 'forward', lambda name, arguments: {'running': True})
    monkeypatch.setattr(workspace, 'status', lambda: {'screen': 'workspace', 'message': 'what the next call does'})

    def kakao_health_check():
        return {'running': True}

    report = server.run_tool(kakao_health_check, (), {})
    assert report['screen'] == 'workspace' and report['workspace'] == 'what the next call does'
    monkeypatch.setattr(workspace, 'route', lambda move=True: False)
    assert server.run_tool(kakao_health_check, (), {})['screen'] == 'normal'


def test_checks_and_complete_reads_do_not_move_kakaotalk(monkeypatch):
    # After "take KakaoTalk out" an AI tool often checks the state: that check must not put it in again. And a
    # 'complete' read is what the user took it out for.
    asked = []
    monkeypatch.setattr(workspace, 'route', lambda move=True: asked.append(move) or False)
    monkeypatch.setattr(workspace, 'status', lambda: {'message': ''})
    monkeypatch.delenv('KAKAO_QT_READ_MODE', raising=False)

    def kakao_health_check():
        return {}

    def kakao_list_open_rooms():
        return {}

    def kakao_stop_monitor(room_name=None):
        return {}

    def kakao_read_messages(room_name, read_mode=None):
        return {}

    def kakao_send_message(room_name, message):
        return {}

    server.run_tool(kakao_health_check, (), {})
    server.run_tool(kakao_list_open_rooms, (), {})
    server.run_tool(kakao_stop_monitor, (), {})
    server.run_tool(kakao_read_messages, ('방',), {'read_mode': 'complete'})
    assert asked == [False, False, False, False]
    server.run_tool(kakao_read_messages, ('방',), {})
    server.run_tool(kakao_read_messages, ('방',), {'read_mode': 'background'})
    server.run_tool(kakao_send_message, ('방', '글'), {})
    assert asked[4:] == [True, True, True]
    monkeypatch.setenv('KAKAO_QT_READ_MODE', 'complete')        # 'complete' is this PC's way of reading
    server.run_tool(kakao_read_messages, ('방',), {})
    server.run_tool(kakao_send_message, ('방', '글'), {})       # (a send is not a read)
    assert asked[-2:] == [False, True]


def test_the_workspace_tool_itself_runs_here(monkeypatch):
    monkeypatch.setattr(workspace, 'route', lambda: (_ for _ in ()).throw(AssertionError('not asked')))
    monkeypatch.setattr(workspace, 'status', lambda: {'screen': 'workspace'})
    assert server.run_tool(server.kakao_workspace, (), {}) == {'screen': 'workspace'}


def test_the_workspace_tool_hides_and_shows(monkeypatch):
    asked = []
    monkeypatch.setattr(workspace, 'hide', lambda discard_drafts=False: asked.append(discard_drafts) or {'screen': 'workspace', 'seconds': 9.1})
    monkeypatch.setattr(workspace, 'show', lambda discard_drafts=False: asked.append(discard_drafts) or {'screen': 'normal', 'seconds': 6.0})
    assert server.kakao_workspace('hide')['screen'] == 'workspace'
    assert server.kakao_workspace('show', discard_drafts=True)['screen'] == 'normal'
    assert asked == [False, True]
    assert server.kakao_workspace('sideways')['code'] == 'invalid_argument'


def test_the_user_is_shown_hidden_kakaotalk_without_taking_it_out(monkeypatch):
    # "Let me see it" had one answer, taking KakaoTalk out (a restart, and the work was on the user's screen
    # again). The Workspace window shows it where it is.
    from kakao_mcp import view
    brought = []
    monkeypatch.setattr(view, 'bring', lambda: brought.append(1))
    monkeypatch.setattr(workspace, 'place', lambda: 'workspace')
    answer = server.kakao_workspace('view')
    assert brought == [1] and answer['screen'] == 'workspace' and answer['view'] == 'open'
    monkeypatch.setattr(workspace, 'place', lambda: 'normal')
    answer = server.kakao_workspace('view')
    assert brought == [1] and answer['view'] == 'not_needed'        # KakaoTalk's own windows are on the screen
    assert "user's screen" in answer['message']


def test_hiding_through_the_tool_shows_the_workspace_window_at_once(monkeypatch):
    # An AI tool hid KakaoTalk and the user saw nothing that said so until the next tool call.
    from kakao_mcp import view
    opened = []
    monkeypatch.setattr(view, 'ensure', lambda: opened.append(1))
    monkeypatch.setattr(workspace, 'hide', lambda discard_drafts=False: {'screen': 'workspace'})
    assert server.kakao_workspace('hide') == {'screen': 'workspace'} and opened == [1]
    workspace.save_settings(watch=False)                            # the user turned the watching off
    server.kakao_workspace('hide')
    assert opened == [1]


def test_a_move_stopped_for_typed_text_names_the_rooms(monkeypatch):
    import asyncio

    def hide(discard_drafts=False):
        error = workspace.Refused('2 open chat room(s) hold text', 'draft_exists')
        error.candidates = ['가', '나']
        raise error

    monkeypatch.setattr(workspace, 'hide', hide)
    answer = asyncio.run(server.app.call_tool('kakao_workspace', {'action': 'hide'}))
    text = json.loads(answer.content[0].text if hasattr(answer, 'content') else answer[0].text)
    assert text['code'] == 'draft_exists' and text['candidates'] == ['가', '나']


# ---------------------------------------------------------------- moving KakaoTalk (Windows is played by a fake)

class World:
    def __init__(self):
        self.here = [(10, 100, '카카오톡'), (10, 101, '어느 방')]
        self.there = []
        self.log = []
        self.drafts = {'open': 1, 'rooms': [], 'unknown': []}
        self.exits = True
        self.starts_there = True
        self.locked = False
        self.unlocks = True
        self.flaky = 0

    def did(self, *names):
        return [entry for entry in self.log if entry[0] in names]


@pytest.fixture
def world(tmp_path, monkeypatch):
    import contextlib
    from kakao_mcp import desktops, qt_bridge, qt_controller
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    w = World()

    def ask_to_exit(pids, wait=30.0):
        w.log.append(('exit', sorted(pids)))
        if w.exits:
            w.here = [row for row in w.here if row[0] not in pids]
            w.there = [row for row in w.there if row[0] not in pids]
        return {'windows': 1, 'refused': 0, 'exited': w.exits, 'seconds': 0.1}

    def start(command, desktop=None, **options):
        w.log.append(('start', desktop, list(command)))
        if desktop == workspace.NAME and w.starts_there:
            w.there = [(20, 200, '카카오톡')]
        elif desktop is None:
            w.here = [(30, 300, '카카오톡')]
        return type('Started', (), {'close': lambda self: None})()

    def helper(tool, arguments, timeout=900):
        w.log.append(('helper', tool))
        if tool == 'kakao_health_check':
            return {'running': True, 'locked': w.locked}
        if tool == '__unlock__':
            if not workspace.lock_code():
                return {'error': 'no lock code is set', 'code': 'kakaotalk_locked'}
            if not w.unlocks:
                return {'error': 'KakaoTalk did not accept the lock code', 'code': 'lock_code_refused'}
            w.locked = False
            return {'locked': False, 'typed': 4}
        if tool == '__drafts__':
            return w.drafts
        return {'chats': ['x']}

    def worker(action, **arguments):
        w.log.append(('worker', action))
        if action == 'drafts':
            return w.drafts
        if action == 'health':
            if w.flaky:
                w.flaky -= 1
                raise RuntimeError('KakaoTalk main window not found')
            return {'running': True, 'locked': w.locked}
        if action == 'unlock':
            w.locked = False
            return {'locked': False, 'typed': 4}
        raise AssertionError(action)

    monkeypatch.setattr(workspace, '_windows_here', lambda: list(w.here))
    monkeypatch.setattr(workspace, '_windows_there', lambda: list(w.there))
    monkeypatch.setattr(workspace, 'place', lambda: 'workspace' if w.there else 'normal' if w.here else 'off')
    monkeypatch.setattr(workspace, 'operation', contextlib.nullcontext)
    monkeypatch.setattr(workspace.time, 'sleep', lambda seconds: None)
    monkeypatch.setattr(workspace, '_wait_for', lambda windows, seconds: windows())      # no waiting in tests
    monkeypatch.setattr(desktops, 'image_path', lambda pid: 'C:/k/KakaoTalk.exe')
    monkeypatch.setattr(desktops, 'placement', lambda hwnd: {'show': 1, 'box': [1, 2, 3, 4]})
    monkeypatch.setattr(desktops, 'place_window', lambda hwnd, saved: w.log.append(('placed', hwnd, saved['box'])) or True)
    monkeypatch.setattr(desktops, 'ask_to_exit', ask_to_exit)
    monkeypatch.setattr(desktops, 'on', lambda name, function, *arguments: function(*arguments))
    monkeypatch.setattr(desktops, 'make', lambda name: w.log.append(('make', name)))
    monkeypatch.setattr(desktops, 'start', start)
    monkeypatch.setattr(desktops, 'front_process', lambda: 0)
    monkeypatch.setattr(qt_bridge.bridge, 'close', lambda: w.log.append(('worker closed',)))
    monkeypatch.setattr(qt_controller, 'call', worker)
    monkeypatch.setattr(workspace.backend, 'call', helper)
    monkeypatch.setattr(workspace.backend, 'close', lambda: w.log.append(('helper closed',)))
    return w


def test_hiding_asks_kakaotalk_to_exit_and_starts_it_on_the_workspace(world):
    answer = workspace.hide()
    steps = [entry[0] for entry in world.did('worker', 'worker closed', 'exit', 'start')]
    assert steps == ['worker', 'worker closed', 'exit', 'start']          # drafts are looked at first
    assert world.did('start') == [('start', workspace.NAME, ['C:/k/KakaoTalk.exe'])]
    assert answer['screen'] == 'workspace' and answer['locked'] is False
    saved = workspace.state()
    assert not saved.get('held') and saved['exe'] == 'C:/k/KakaoTalk.exe' and saved['placement']['box'] == [1, 2, 3, 4]
    assert ('placed', 200, [1, 2, 3, 4]) in world.log                      # the window keeps the user's size


def test_text_typed_and_not_sent_stops_a_move(world):
    world.drafts = {'open': 2, 'rooms': ['어느 방'], 'unknown': ['다른 방']}
    with pytest.raises(workspace.Refused) as refused:
        workspace.hide()
    assert refused.value.code == 'draft_exists' and refused.value.candidates == ['어느 방', '다른 방']
    assert not world.did('exit', 'start', 'worker closed')
    assert workspace.hide(discard_drafts=True)['screen'] == 'workspace'    # the user said the text may go


def test_kakaotalk_that_does_not_exit_is_left_alone(world):
    world.exits = False
    with pytest.raises(workspace.Refused, match='did not exit'):
        workspace.hide()
    assert not world.did('start') and world.here


def test_kakaotalk_that_does_not_start_there_is_started_here_again(world):
    world.starts_there = False
    with pytest.raises(workspace.Refused, match='did not start on the workspace'):
        workspace.hide()
    assert [entry[1] for entry in world.did('start')] == [workspace.NAME, None]
    assert world.here and not world.there


def test_lock_mode_is_opened_with_the_code_of_the_settings(world, monkeypatch):
    world.locked = True
    monkeypatch.setenv('KAKAOTALKUI_LOCK_PIN', '4071')
    answer = workspace.hide()
    assert ('helper', '__unlock__') in world.log
    assert answer['screen'] == 'workspace' and answer['locked'] is False
    assert '4071' not in json.dumps(answer) and '4071' not in json.dumps(world.log)


@pytest.mark.parametrize('code,unlocks,expected', [('', True, 'kakaotalk_locked'), ('4071', False, 'lock_code_refused')])
def test_lock_mode_that_cannot_be_opened_brings_kakaotalk_back(world, monkeypatch, code, unlocks, expected):
    world.locked, world.unlocks = True, unlocks
    monkeypatch.setenv('KAKAOTALKUI_LOCK_PIN', code)
    with pytest.raises(workspace.Refused) as refused:
        workspace.hide()
    assert refused.value.code == expected and 'back on your screen' in str(refused.value)
    assert [entry[1] for entry in world.did('start')] == [workspace.NAME, None]
    assert world.here and not world.there
    assert workspace.held() == expected                 # not moved again by itself: no loop of restarts
    assert '4071' not in str(refused.value) and '4071' not in workspace.state_file().read_text(encoding='utf-8')
    monkeypatch.setenv('KAKAOTALKUI_LOCK_PIN', '4071')
    world.unlocks = True
    assert workspace.hide()['screen'] == 'workspace'    # asked for, with a code that opens it
    assert workspace.held() is None


def test_showing_starts_kakaotalk_on_the_users_screen_again(world):
    workspace.hide()
    world.log.clear()
    answer = workspace.show()
    steps = [entry for entry in world.log if entry[0] in ('helper', 'helper closed', 'exit', 'start')]
    assert [entry[:2] for entry in steps] == [('helper', '__drafts__'), ('helper closed',), ('exit', [20]), ('start', None)]
    assert answer['screen'] == 'normal'
    assert ('placed', 300, [1, 2, 3, 4]) in world.log


def test_showing_stops_for_text_typed_in_the_workspace(world):
    workspace.hide()
    world.drafts = {'open': 1, 'rooms': ['어느 방'], 'unknown': []}
    with pytest.raises(workspace.Refused) as refused:
        workspace.show()
    assert refused.value.code == 'draft_exists' and world.there


def test_showing_what_is_already_out_starts_nothing(world):
    answer = workspace.show()
    assert answer['screen'] == 'normal' and not world.did('exit', 'start')


def test_after_a_start_kakaotalk_is_asked_until_it_says_the_same_twice(world, monkeypatch):
    workspace.hide()
    world.log.clear()
    world.locked, world.flaky = True, 2          # the first two looks fail: KakaoTalk is still starting
    monkeypatch.setenv('KAKAOTALKUI_LOCK_PIN', '4071')
    answer = workspace.show()
    assert [entry[1] for entry in world.did('worker')] == ['health', 'health', 'health', 'health', 'unlock']
    assert answer['locked'] is False and 'lock' not in answer and answer['window_restored'] is True
    placed = next(index for index, entry in enumerate(world.log) if entry[0] == 'placed')
    assert world.log.index(('worker', 'unlock')) < placed       # KakaoTalk sizes its window itself until then


def test_without_a_code_the_lock_screen_is_left_to_the_user(world):
    workspace.hide()
    world.log.clear()
    world.locked = True
    answer = workspace.show()
    assert ('worker', 'unlock') not in world.log and answer['locked'] is True and 'lock' not in answer


def test_hiding_when_kakaotalk_is_off(world):
    world.here = []
    with pytest.raises(workspace.Refused) as refused:
        workspace.hide()
    assert refused.value.code == 'not_running'


def test_the_first_call_works_here_while_the_user_is_writing(world, monkeypatch):
    monkeypatch.delenv(workspace.BACKEND, raising=False)
    monkeypatch.setenv('KAKAOTALKUI_SCREEN', 'hidden')
    world.drafts = {'open': 1, 'rooms': ['어느 방'], 'unknown': []}
    assert workspace.route() is False and world.here and not world.did('exit')


def test_after_taking_out_the_next_work_puts_kakaotalk_in_again(world, monkeypatch):
    monkeypatch.delenv(workspace.BACKEND, raising=False)
    monkeypatch.setenv('KAKAOTALKUI_SCREEN', 'hidden')
    workspace.hide()
    assert workspace.show()['next_call'] == 'moves_to_workspace'    # the answer says what the next call will do
    world.log.clear()
    assert workspace.route(move=False) is False and world.here and not world.did('exit')    # a check leaves it out
    assert workspace.route() is True and world.there and not world.here                     # work goes to the workspace
    world.log.clear()
    monkeypatch.setenv('KAKAOTALKUI_SCREEN', 'normal')              # the workspace turned off in the settings:
    workspace.show()
    world.log.clear()
    assert workspace.route() is False and world.here and not world.did('exit')              # the tools work on the screen


# ---------------------------------------------------------------- the button

def test_the_button_puts_in_what_is_out_and_takes_out_what_is_in(world):
    said = []
    assert workspace.button('toggle', ask=lambda text: True, tell=said.append)['screen'] == 'workspace'
    assert workspace.button('toggle', ask=lambda text: True, tell=said.append)['screen'] == 'normal'
    assert said == []


def test_hide_and_show_do_what_they_say_and_no_more(world):
    # The menu next to the clock said "hide" while an AI tool was hiding KakaoTalk; pressed a moment later it
    # took out what had just been hidden. A line that says "hide" hides, and where KakaoTalk is hidden already
    # nothing is asked of it.
    said = []
    workspace.hide()
    world.log.clear()
    answer = workspace.button('hide', ask=lambda text: True, tell=said.append)
    assert answer['screen'] == 'workspace' and world.log == [] and said == []
    workspace.show()
    world.log.clear()
    answer = workspace.button('show', ask=lambda text: True, tell=said.append)
    assert answer['screen'] == 'normal' and world.log == [] and said == []


def test_the_button_asks_before_typed_text_is_lost(world):
    world.drafts = {'open': 1, 'rooms': ['어느 방'], 'unknown': []}
    asked = []
    answer = workspace.button('hide', ask=lambda text: asked.append(text) or False, tell=None)
    assert answer['code'] == 'draft_exists' and world.here and len(asked) == 1 and '어느 방' in asked[0]
    answer = workspace.button('hide', ask=lambda text: True, tell=None)
    assert answer['screen'] == 'workspace'


def test_the_button_says_why_it_could_not(world):
    world.exits = False
    said = []
    answer = workspace.button('hide', ask=lambda text: True, tell=said.append)
    assert 'error' in answer and len(said) == 1


def test_the_button_waits_while_a_tool_call_is_at_work(world, monkeypatch):
    busy = [TimeoutError('Another KakaoTalk operation is busy; no action started')] * 3
    real = workspace.hide

    def hide(**options):
        if busy:
            raise busy.pop()
        return real(**options)

    monkeypatch.setattr(workspace, 'hide', hide)
    said = []
    assert workspace.button('hide', ask=lambda text: True, tell=said.append)['screen'] == 'workspace'
    assert said == [] and not busy


def test_the_button_gives_up_on_a_tool_call_that_never_ends(world, monkeypatch):
    def hide(**options):
        raise TimeoutError('Another KakaoTalk operation is busy; no action started')

    clock = iter(range(0, 100000, 10))
    monkeypatch.setattr(workspace, 'hide', hide)
    monkeypatch.setattr(workspace.time, 'monotonic', lambda: next(clock))
    said = []
    answer = workspace.button('hide', ask=lambda text: True, tell=said.append)
    assert answer['code'] == 'busy' and world.here and len(said) == 1


# ---------------------------------------------------------------- what the settings window keeps

def test_the_settings_window_is_used_where_the_mcp_settings_say_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    assert workspace.wanted({}) == 'hidden' and workspace.lock_code({}) == ''         # nothing chosen yet
    workspace.save_settings(screen='hidden', lock_code='4071')
    assert workspace.wanted({}) == 'hidden' and workspace.lock_code({}) == '4071'
    assert workspace.wanted({'KAKAOTALKUI_SCREEN': 'normal'}) == 'normal'          # the MCP settings of a tool win
    assert workspace.lock_code({'KAKAOTALKUI_LOCK_PIN': '9024'}) == '9024'
    workspace.save_settings(screen='normal')                                        # the code is left as it was
    assert workspace.wanted({}) == 'normal' and workspace.lock_code({}) == '4071'
    workspace.save_settings(lock_code='')
    assert workspace.lock_code({}) == ''


def test_the_kept_lock_code_cannot_be_read_in_the_file(tmp_path, monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    workspace.save_settings(lock_code='4071')
    kept = workspace.settings_file().read_text(encoding='utf-8')
    assert '4071' not in kept and 'lock' in kept
    workspace.settings_file().write_text(kept.replace('"lock": "', '"lock": "AAAA'), encoding='utf-8')
    assert workspace.lock_code({}) == ''            # a file that was changed or copied from another account


def test_a_lock_code_that_is_not_digits_is_not_kept(tmp_path, monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    for value in ('40a1', '12', '1' * 12):
        with pytest.raises(ValueError):
            workspace.save_settings(lock_code=value)
    assert workspace.lock_code({}) == '' and not workspace.settings_file().exists()


def test_the_helper_asks_for_the_unread_rows_without_a_room(monkeypatch):
    from kakao_mcp import qt_controller
    asked = []
    monkeypatch.setattr(qt_controller, 'available', lambda: True)
    monkeypatch.setattr(qt_controller, 'call', lambda action, **arguments: asked.append((action, arguments)) or {'shown': True, 'rows': []})
    assert workspace_backend.answer({'id': 3, 'tool': '__unread__', 'arguments': {}}) == {'id': 3, 'result': {'shown': True, 'rows': []}}
    assert asked == [('unread', {'select': True})]


def test_taking_out_waits_for_a_tool_call_that_is_at_work_there(world, monkeypatch):
    # The helper cannot look at the rooms while a tool call holds KakaoTalk. That is "busy", not "text may be lost".
    workspace.hide()
    world.log.clear()
    answers = [{'error': 'Another KakaoTalk operation is busy; no action started', 'code': 'busy'}] * 2
    real = workspace.backend.call

    def helper(tool, arguments, timeout=900):
        if tool == '__drafts__' and answers:
            return answers.pop()
        return real(tool, arguments, timeout)

    monkeypatch.setattr(workspace.backend, 'call', helper)
    with pytest.raises(TimeoutError):
        workspace.show()
    assert world.there and not world.did('exit')
    asked, said = [], []
    answer = workspace.button('show', ask=lambda text: asked.append(text) or False, tell=said.append)
    assert answer['screen'] == 'normal' and asked == [] and said == [] and not answers


# ---------------------------------------------------------------- the button is there, the uninstaller, the installer

def test_the_button_is_there_whenever_a_call_goes_to_the_workspace(routing, monkeypatch):
    # After an update, a restart of Windows or a button that was closed: KakaoTalk is hidden and nothing on
    # the screen says so. The next tool call puts the button back.
    from kakao_mcp import tray
    shown = []
    monkeypatch.setattr(tray, 'ensure', lambda: shown.append(1))
    routing[1]['now'] = 'workspace'
    assert workspace.route() is True and shown == [1]
    routing[1]['now'] = 'normal'
    assert workspace.route() is False and shown == [1]


def test_leaving_brings_kakaotalk_back_and_closes_the_button(world, monkeypatch):
    from kakao_mcp import tray
    stopped = []
    monkeypatch.setattr(tray, 'stop', lambda: stopped.append(1))
    workspace.hide()
    world.drafts = {'open': 1, 'rooms': ['어느 방'], 'unknown': []}      # the uninstaller cannot ask: it moves anyway
    answer = workspace.leave()
    assert answer['screen'] == 'normal' and world.here and not world.there and stopped == [1]
    assert workspace.leave()['screen'] == 'normal' and stopped == [1, 1] and len(world.did('exit')) == 2


def test_leaving_says_when_kakaotalk_stays_hidden(world, monkeypatch):
    from kakao_mcp import tray
    monkeypatch.setattr(tray, 'stop', lambda: None)
    workspace.hide()
    world.exits = False
    answer = workspace.leave()
    assert 'error' in answer and world.there


def test_the_command_line_of_the_shortcuts(tmp_path, monkeypatch, capsys):
    from kakao_mcp import tray
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    asked = []
    monkeypatch.setattr(workspace, 'button', lambda verb: asked.append(verb) or {'screen': 'normal'})
    monkeypatch.setattr(workspace, 'leave', lambda: asked.append('leave') or {'error': 'stays', 'code': 'operation_failed'})
    monkeypatch.setattr(tray, 'settings_window', lambda: asked.append('settings') or True)
    assert server.workspace_command(['toggle']) == 0 and server.workspace_command([]) == 0
    assert server.workspace_command(['settings']) == 0
    assert server.workspace_command(['leave']) == 1
    assert asked == ['toggle', 'status', 'settings', 'leave']
    assert server.workspace_command(['use', 'hidden']) == 0 and workspace.wanted({}) == 'hidden'
    assert server.workspace_command(['use', 'normal']) == 0 and workspace.wanted({}) == 'normal'
    assert server.workspace_command(['use', 'sideways']) == 2 and workspace.wanted({}) == 'normal'
    assert server.workspace_command(['use']) == 2


def test_after_an_update_hidden_kakaotalk_gets_its_button_back(monkeypatch):
    from kakao_mcp import tray
    shown = []
    monkeypatch.setattr(tray, 'ensure', lambda: shown.append(1))
    monkeypatch.setattr(workspace, 'place', lambda: 'normal')
    assert server.workspace_command(['resume']) == 0 and shown == []
    monkeypatch.setattr(workspace, 'place', lambda: 'workspace')
    assert server.workspace_command(['resume']) == 0 and shown == [1]


# ---------------------------------------------------------------- the user sees the work

def test_while_an_ai_tool_works_on_hidden_kakaotalk_the_user_sees_it(routing, monkeypatch):
    # Hidden KakaoTalk is out of sight. Unless the user turned it off, the view opens by itself for a tool call
    # that goes there: the user sees that an AI tool is at their KakaoTalk, and what it does.
    from kakao_mcp import view
    opened = []
    monkeypatch.setattr(view, 'ensure', lambda: opened.append(1))
    routing[1]['now'] = 'workspace'
    assert workspace.route() is True and opened == [1]
    routing[1]['now'] = 'normal'
    assert workspace.route() is False and opened == [1]         # KakaoTalk is on the user's screen: it is seen as it is
    monkeypatch.setenv('KAKAOTALKUI_SCREEN', 'hidden')
    assert workspace.route() is True and opened == [1, 1]       # the call that moves KakaoTalk there shows it too


def test_the_user_can_turn_the_watching_off(routing, monkeypatch):
    from kakao_mcp import view
    opened = []
    monkeypatch.setattr(view, 'ensure', lambda: opened.append(1))
    monkeypatch.delenv('KAKAOTALKUI_VIEW', raising=False)
    routing[1]['now'] = 'workspace'
    assert workspace.watching({}) is True                       # as installed
    workspace.save_settings(screen='hidden', lock_code='4071')
    assert workspace.watching({}) is True
    workspace.save_settings(watch=False)
    assert workspace.watching({}) is False and workspace.route() is True and opened == []
    assert workspace.wanted({}) == 'hidden' and workspace.lock_code({}) == '4071'       # the other settings are as they were
    monkeypatch.setenv('KAKAOTALKUI_VIEW', 'on')                # the MCP settings of one AI tool win
    assert workspace.route() is True and opened == [1]
    workspace.save_settings(watch=True)
    monkeypatch.setenv('KAKAOTALKUI_VIEW', 'off')
    assert workspace.route() is True and opened == [1]


def test_a_view_that_cannot_open_does_not_stop_the_tool_call(routing, monkeypatch):
    from kakao_mcp import view

    def broken():
        raise OSError('no')

    monkeypatch.setattr(view, 'ensure', broken)
    routing[1]['now'] = 'workspace'
    assert workspace.route() is True


def test_taking_kakaotalk_out_closes_the_view(world, monkeypatch):
    from kakao_mcp import view
    closed = []
    monkeypatch.setattr(view, 'close', lambda: closed.append(1))
    workspace.hide()
    assert closed == []
    assert workspace.show()['screen'] == 'normal' and closed == [1]         # nothing is left there to look at
    workspace.show()                                                         # it is out already
    assert closed == [1]


def test_leaving_closes_the_view_too(world, monkeypatch):
    # The uninstaller: the view is a program of the folder that is about to be removed.
    from kakao_mcp import tray, view
    closed = []
    monkeypatch.setattr(tray, 'stop', lambda: None)
    monkeypatch.setattr(view, 'close', lambda: closed.append(1))
    workspace.leave()
    assert closed == [1]


def test_a_windows_place_is_read_and_put_back_in_real_pixels(monkeypatch):
    # The server, the button and the view tell Windows different things about screen scaling, and Windows answers
    # each in its own units. The place the server read when it hid KakaoTalk is put back by the button or the view
    # when the user takes it out: on a scaled screen the window would come back smaller and somewhere else.
    from kakao_mcp import desktops
    modes, during = [], []
    monkeypatch.setattr(desktops, 'SetThreadDpiAwarenessContext', lambda mode: modes.append(mode) or 111, raising=False)
    monkeypatch.setattr(desktops, 'GetWindowPlacement', lambda hwnd, place: during.append(modes[-1] if modes else None) or True)
    monkeypatch.setattr(desktops, 'SetWindowPlacement', lambda hwnd, place: during.append(modes[-1] if modes else None) or True)
    assert desktops.placement(5) == {'show': 0, 'box': [0, 0, 0, 0]}
    assert desktops.place_window(5, {'show': 1, 'box': [1, 2, 3, 4]}) is True
    assert during == [desktops.REAL_PIXELS] * 3
    assert modes[-1] == 111                 # and the thread tells Windows what it told before


# ---------------------------------------------------------------- what the workspace cannot do

def _reads(monkeypatch, answer):
    """The room is "found" and "read" without KakaoTalk; what was asked of it is the list returned."""
    asked = []
    monkeypatch.setattr(server.delivery, 'resolve', lambda name: asked.append(('room', name)))
    monkeypatch.setattr(server.controller, 'read_chat_messages',
                        lambda room, mode, count, **more: asked.append(('read', mode)) or answer)
    return asked


def test_a_complete_read_on_the_workspace_says_how_to_get_it(monkeypatch):
    # 'complete' copies the conversation with the real keyboard and clipboard, which do not reach a desktop nobody
    # sees. The answer used to be "Could not activate KakaoTalk": nothing in it told the AI tool what to do.
    monkeypatch.setenv(workspace.BACKEND, '1')              # this process is the helper on the workspace
    monkeypatch.delenv('KAKAO_QT_READ_MODE', raising=False)
    asked = _reads(monkeypatch, {'success': False, 'error': 'Could not activate KakaoTalk', 'code': 'target_not_verified'})
    for read in (server.kakao_read_messages, server.kakao_extract_links):
        with pytest.raises(server.delivery.DeliveryError) as told:
            read('room', read_mode='complete')
        assert told.value.code == 'needs_users_screen'
        text = str(told.value)
        assert 'kakao_workspace' in text and '"show"' in text       # how to get it
        assert 'without read_mode' in text                          # and what works where it is
    monkeypatch.setenv('KAKAO_QT_READ_MODE', 'complete')            # the same when 'complete' is this PC's default
    with pytest.raises(server.delivery.DeliveryError) as told:
        server.kakao_read_messages('room')
    assert told.value.code == 'needs_users_screen'
    assert asked == []                                              # no room was opened, nothing was pressed


def test_the_other_reads_go_on_as_before(monkeypatch):
    monkeypatch.delenv('KAKAO_QT_READ_MODE', raising=False)
    asked = _reads(monkeypatch, {'success': True, 'parsed': {'messages': [], 'read_method': 'uia'}})
    monkeypatch.setenv(workspace.BACKEND, '1')
    assert 'error' not in server.kakao_read_messages('room')                            # in the background, on the workspace
    assert 'error' not in server.kakao_read_messages('room', read_mode='background')
    monkeypatch.delenv(workspace.BACKEND)
    assert 'error' not in server.kakao_read_messages('room', read_mode='complete')      # complete, on the user's screen
    assert [mode for what, mode in asked if what == 'read'] == [None, 'background', 'complete']


def test_the_descriptions_an_ai_tool_reads_say_it():
    assert 'needs_users_screen' in server.kakao_read_messages.__doc__ and 'workspace' in server.kakao_read_messages.__doc__
    assert "'complete'" in server.kakao_workspace.__doc__
