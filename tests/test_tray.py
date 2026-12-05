"""The button in the notification area: what counts as a new message, and what it says."""
from pathlib import Path

from kakao_mcp import dialogs, tray


def rows(**counts):
    return [{'title': title, 'unread': count} for title, count in counts.items()]


def test_the_first_look_is_only_remembered():
    news, known = tray.news(None, rows(가=2, 나=0))
    assert news is None and known == {'가': 2, '나': 0}


def test_a_room_whose_count_went_up_is_news():
    news, known = tray.news({'가': 2, '나': 1}, rows(가=3, 나=1))
    assert news == {'rooms': ['가'], 'messages': 1} and known == {'가': 3, '나': 1}
    news, _ = tray.news({}, rows(가=1, 나=4))
    assert news == {'rooms': ['가', '나'], 'messages': 5}


def test_messages_that_were_read_are_not_news():
    news, known = tray.news({'가': 3}, rows(가=0))
    assert news is None and known == {'가': 0}


def test_a_room_that_left_the_part_in_view_keeps_its_count():
    # The list shows only its top rows. A room pushed below them still has its unread messages; when it
    # comes back with the same count nothing new has arrived.
    _, known = tray.news({'가': 2, '나': 0}, rows(나=0, 다=0))
    assert known == {'가': 2, '나': 0, '다': 0}
    news, _ = tray.news(known, rows(가=2, 나=0))
    assert news is None


def test_the_notice_names_the_first_room_and_counts_the_others():
    assert tray.notice({'rooms': ['가'], 'messages': 1}, True) == ('카카오톡 새 메시지 1개', '가')
    assert tray.notice({'rooms': ['가', '나', '다'], 'messages': 7}, True) == ('카카오톡 새 메시지 7개', '가 외 2곳')
    assert tray.notice({'rooms': ['A'], 'messages': 1}, False) == ('KakaoTalk: 1 new message', 'A')
    assert tray.notice({'rooms': ['A', 'B'], 'messages': 3}, False) == ('KakaoTalk: 3 new messages', 'A and 1 more')


def test_the_tip_says_where_kakaotalk_is():
    assert '숨김' in tray.tip('workspace', None, True) and '내 화면' in tray.tip('normal', None, True)
    assert '꺼져' in tray.tip('off', None, True) and '옮기는 중' in tray.tip('normal', 'hide', True)
    assert 'hidden' in tray.tip('workspace', None, False)


def test_the_tip_says_when_there_are_unread_messages():
    assert '새 메시지' in tray.tip('workspace', None, True, unread=True)
    assert '새 메시지' not in tray.tip('workspace', None, True, unread=False)
    assert 'unread' in tray.tip('workspace', None, False, unread=True)


def test_the_picture_follows_where_kakaotalk_is():
    assert tray.picture('normal', None, False) == ('normal', False)
    assert tray.picture('workspace', None, False) == ('workspace', False)
    assert tray.picture('off', None, False) == ('off', False)
    assert tray.picture('somewhere', None, False) == ('off', False)


def test_the_red_dot_is_only_for_hidden_kakaotalk():
    # On the user's screen KakaoTalk shows its own count.
    assert tray.picture('workspace', None, True) == ('workspace', True)
    assert tray.picture('normal', None, True) == ('normal', False)
    assert tray.unread_in([{'title': '가', 'unread': 0}, {'title': '나', 'unread': 2}]) is True
    assert tray.unread_in([{'title': '가', 'unread': 0}, {'title': '나'}]) is False
    assert tray.unread_in([]) is False


def test_while_kakaotalk_is_moved_the_picture_goes_back_and_forth():
    # A move takes 7 to 15 seconds: the icon shows that something is going on.
    assert tray.picture('normal', 'hide', False, beat=0) != tray.picture('normal', 'hide', False, beat=1)
    assert {tray.picture('workspace', 'show', True, beat=beat) for beat in range(4)} == {('normal', False), ('workspace', False)}


def test_a_lock_code_is_4_to_8_digits_or_nothing():
    for good in ('', '4071', '12345678'):
        assert tray.code_fits(good)
    for bad in ('12', '123456789', '40a1', ' 4071', '４０７１'):
        assert not tray.code_fits(bad)


def test_notes_are_broken_between_words():
    # Windows breaks a Korean line in the middle of a word. The notes are broken by the program, at spaces.
    assert tray.keep_words('가나 다라 마바 사아', 5, len) == '가나 다라\n마바 사아'
    assert tray.keep_words('가 나', 10, len) == '가 나'
    assert tray.keep_words('가나다라마바사 아', 3, len) == '가나다라마바사\n아'       # a word that is too long is not cut


def boxes(form):
    return [(row[2], row[3]) for row in form[1:]]


def test_the_settings_window_has_its_controls_inside_and_apart():
    for korean in (True, False):
        for kept in (True, False):
            form = tray.settings_form(tray.TEXT[korean], kept)
            width, height = form[0][1][2], form[0][1][3]
            idents = [ident for ident, _ in boxes(form)]
            for needed in (tray.NORMAL, tray.HIDDEN, tray.CODE, tray.STATE, 1, 2):
                assert idents.count(needed) == 1
            assert (tray.FORGET in idents) == kept             # nothing to forget: no dead checkbox
            placed = boxes(form)
            for ident, (x, y, w, h) in placed:
                assert x >= 0 and y >= 0 and x + w <= width and y + h <= height, ident
            for index, (one, (x, y, w, h)) in enumerate(placed):
                for other, (x2, y2, w2, h2) in placed[index + 1:]:
                    apart = x + w <= x2 or x2 + w2 <= x or y + h <= y2 or y2 + h2 <= y
                    assert apart, (one, other)


def test_the_two_places_are_one_choice():
    # Radio buttons that follow each other with one WS_GROUP at the first: Windows keeps one of them checked.
    form = tray.settings_form(tray.TEXT[True], False)
    rows = {row[2]: (index, row[4]) for index, row in enumerate(form[1:])}
    assert rows[tray.HIDDEN][0] > rows[tray.NORMAL][0]
    assert rows[tray.NORMAL][1] & 0x00020000 and not rows[tray.HIDDEN][1] & 0x00020000      # WS_GROUP


def test_the_button_is_started_when_it_is_not_there(monkeypatch):
    from kakao_mcp import tray as real
    started = []
    monkeypatch.undo()                  # conftest keeps ensure() from starting anything; this test is about it
    monkeypatch.setattr(real.desktops, 'start', lambda command, **options: started.append((command, options)) or type('P', (), {'close': lambda self: None})())
    monkeypatch.setattr(real, 'running', lambda: True)
    assert real.ensure() is False and started == []
    monkeypatch.setattr(real, 'running', lambda: False)
    assert real.ensure() is True and len(started) == 1
    command, options = started[0]
    assert 'tray.main()' in command[-2] and options == {'leave_job': True}      # it outlives the AI tool that started it


def test_hiding_shows_the_button(monkeypatch):
    from kakao_mcp import workspace
    shown = []
    monkeypatch.setattr(tray, 'ensure', lambda: shown.append(1))
    workspace._show_button()
    assert shown == [1]
    monkeypatch.setattr(tray, 'ensure', lambda: 1 / 0)
    workspace._show_button()            # a button that cannot start does not fail the move


def test_what_the_user_sees_is_named_kakaotalk_workspace():
    assert tray.TEXT[True]['title'] == '카카오톡 Workspace 설정' and tray.TEXT[False]['title'] == 'KakaoTalk Workspace settings'
    assert tray.TEXT[True]['heading'] == '카카오톡 Workspace'
    assert 'Workspace' in tray.TEXT[True]['hidden'] and 'Workspace' in tray.TEXT[True]['view']
    for place in ('workspace', 'normal', 'off'):
        assert tray.tip(place, None, True).startswith('카카오톡 Workspace')
        assert tray.tip(place, None, False).startswith('KakaoTalk Workspace')
    assert tray.tip('normal', 'hide', True).startswith('카카오톡 Workspace')


def test_this_programs_windows_run_in_its_own_copy_of_python(tmp_path, monkeypatch):
    folder = tmp_path / 'python'
    folder.mkdir()
    for name in ('python.exe', 'pythonw.exe'):
        (folder / name).touch()
    monkeypatch.setattr(tray.sys, 'executable', str(folder / 'python.exe'))
    assert Path(tray._part('view')[0]).name == 'pythonw.exe'            # run from source: without a console window at least
    (folder / dialogs.PROGRAM).touch()
    # The installed program: or Windows calls its notices and its taskbar button "Python".
    assert Path(tray._part('view')[0]).name == 'KakaoTalkWorkspace.exe'
    monkeypatch.setattr(tray.sys, 'executable', str(folder / dialogs.PROGRAM))
    assert Path(tray._part('tray')[0]).name == 'KakaoTalkWorkspace.exe'


def test_the_settings_window_lets_the_user_turn_the_watching_off():
    import win32con
    for korean in (True, False):
        form = tray.settings_form(tray.TEXT[korean], False)
        row = next(row for row in form[1:] if row[2] == tray.WATCH)
        assert row[0] == 'BUTTON' and row[4] & win32con.BS_AUTOCHECKBOX and 'Workspace' in row[1]
        order = [row[2] for row in form[1:]]
        assert order.index(tray.NOTE_HIDDEN) < order.index(tray.WATCH) < order.index(tray.LOCK)


def test_the_settings_window_says_what_happens_to_kakaotalk_that_was_taken_out():
    for korean, gone, said in ((True, '다시 숨길 때까지', '다음에 일할 때'), (False, 'until you hide', 'the next time')):
        note = tray.TEXT[korean]['hidden_note']
        assert gone not in note and said in note


def test_a_menu_line_does_what_it_says_whatever_happened_since():
    # The first line was one command that looked where KakaoTalk was when it was pressed. An AI tool moved
    # KakaoTalk while the menu was open, and "hide" took it out again.
    here, there = tray.menu_lines('normal', None), tray.menu_lines('workspace', None)
    assert here[0][1] == 'hide' and tray.VERBS[here[0][0]] == 'hide'
    assert there[0][1] == 'show' and tray.VERBS[there[0][0]] == 'show'
    assert [line[1] for line in here if line] == ['hide', 'settings', 'quit']
    assert [line[1] for line in there if line] == ['show', 'view', 'settings', 'quit']
    assert tray.menu_lines('normal', 'hide')[0][3] and tray.menu_lines('off', None)[0][3]      # greyed: nothing to move now
    assert not here[0][3] and not there[0][3]


def test_the_command_of_a_line_moves_that_way():
    moved = []
    button = type('Button', (), {'move': lambda self, verb: moved.append(verb)})()
    tray.Tray.command(button, tray.HIDE)
    tray.Tray.command(button, tray.SHOW)
    assert moved == ['hide', 'show']
