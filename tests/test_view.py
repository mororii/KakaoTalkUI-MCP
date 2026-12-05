"""The view: where the strip's tabs and button are, and the window's size and place."""
import types

import pytest
import win32con

from kakao_mcp import view

ENSURE, CLOSE = view.ensure, view.close      # the real ones: for every test they are put out of action (conftest)


def test_the_tabs_lie_side_by_side_left_of_the_button():
    strip, tabs, out = view.layout(900, 3)
    assert strip > 0 and len(tabs) == 3
    for left, top, right, bottom in tabs + [out]:
        assert 0 <= left < right <= 900 and 0 <= top < bottom <= strip
    for one, other in zip(tabs, tabs[1:]):
        assert one[2] <= other[0]
    assert tabs[-1][2] <= out[0]


def test_many_windows_share_the_room_and_stay_wide_enough_to_read():
    _, tabs, out = view.layout(600, 12)
    assert all(right - left >= 40 for left, _, right, _ in tabs)
    assert len(tabs) < 12 and tabs[-1][2] <= out[0]         # the ones that do not fit are left out, not squeezed to nothing


def test_a_trial_on_another_desktop_has_no_take_out_button():
    _, tabs, out = view.layout(900, 2, out=False)
    assert out is None and len(tabs) == 2


def test_the_strip_grows_with_the_screens_scaling():
    small, _, out_small = view.layout(900, 1, dpi=96)
    large, _, out_large = view.layout(1800, 1, dpi=192)
    assert large == small * 2
    assert out_large[2] - out_large[0] == (out_small[2] - out_small[0]) * 2


def test_a_press_is_found_by_where_it_is():
    _, tabs, out = view.layout(900, 3)
    middle = lambda box: ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)
    assert view.hit(900, 3, *middle(tabs[1])) == 1
    assert view.hit(900, 3, *middle(out)) == 'out'
    assert view.hit(900, 3, out[0] - 3, 2) is None            # between the last tab and the button: nothing
    assert view.hit(900, 3, *middle(out), out=False) is None


def test_the_window_is_called_kakaotalk_workspace():
    assert view.title(True) == '카카오톡 Workspace' and view.title(False) == 'KakaoTalk Workspace'


# ---------------------------------------------------------------- its size and its place

def test_the_window_can_be_sized():
    assert view.STYLE & win32con.WS_THICKFRAME


def test_where_the_window_was_is_kept_for_the_next_time(tmp_path, monkeypatch):
    monkeypatch.setattr(view, 'memory_file', lambda: tmp_path / 'not there yet' / 'view.json')
    assert view.remembered() == {}
    view.keep(-1800, 40, (430, 900))
    assert view.remembered() == {'x': -1800, 'y': 40, 'w': 430, 'h': 900}
    view.keep(10, 20, None)                                   # KakaoTalk's window was never shown: only the place
    assert view.remembered() == {'x': 10, 'y': 20}


@pytest.mark.parametrize('text, kept', [
    ('', {}), ('not json', {}), ('[1, 2]', {}), ('{"x": "left", "y": 3}', {}), ('{"x": 1}', {}),
    ('{"x": 1e9, "y": 0}', {}), ('{"x": true, "y": 0}', {}),
    ('{"x": 1, "y": 2, "w": 5, "h": 900}', {'x': 1, 'y': 2}),             # a size no window has: the place is still good
    ('{"x": 1, "y": 2, "w": 400, "h": 99999}', {'x': 1, 'y': 2}),
    ('{"x": 1, "y": 2, "w": 400}', {'x': 1, 'y': 2}),
])
def test_a_file_that_makes_no_sense_is_not_followed(tmp_path, monkeypatch, text, kept):
    monkeypatch.setattr(view, 'memory_file', lambda: tmp_path / 'view.json')
    (tmp_path / 'view.json').write_text(text, encoding='utf-8')
    assert view.remembered() == kept


def test_the_window_comes_back_where_it_was_if_a_screen_is_still_there():
    assert view.start_at({'x': -1800, 'y': 40}, on_screen=lambda x, y: True) == (-1800, 40)
    assert view.start_at({'x': -1800, 'y': 40}, on_screen=lambda x, y: False) is None      # that screen was taken away
    assert view.start_at({}, on_screen=lambda x, y: True) is None


def test_the_window_keeps_the_size_the_user_gave_it_until_kakaotalk_has_answered():
    wish = view.Wish()
    assert not wish.waiting((400, 700), now=0)                # nothing asked: the window is as big as the picture
    wish.ask((600, 900), shown=(400, 700), now=10)
    assert wish.waiting((400, 700), now=10.2)                 # still the old picture: no jumping back and forth
    assert not wish.waiting((600, 900), now=10.3)             # it took the size
    assert not wish.waiting((600, 900), now=10.4)


def test_a_window_that_takes_another_size_or_none_is_shown_as_it_is():
    wish = view.Wish()
    wish.ask((200, 150), shown=(400, 700), now=10)
    assert wish.waiting((380, 500), now=10.2)                 # as small as it goes; it may still be on its way
    assert not wish.waiting((380, 500), now=10.2 + view.Wish.QUIET)
    wish.ask((900, 900), shown=(380, 500), now=20)            # a window of one size does not answer at all
    assert wish.waiting((380, 500), now=20.5)
    assert not wish.waiting((380, 500), now=20 + view.Wish.PATIENCE)
    wish.ask((900, 900), shown=(380, 500), now=30)
    assert not wish.waiting(None, now=30.1)                   # the window is gone: nothing to wait for


def test_what_hangs_over_the_windows_edge_is_not_part_of_its_size():
    assert view.wanted((600, 900), picture=(400, 700), window=(400, 700)) == (600, 900)
    assert view.wanted((600, 900), picture=(460, 700), window=(400, 700)) == (540, 900)     # a menu, 60 over the edge


def test_the_window_that_is_shown_is_asked_to_take_the_size_and_no_other(monkeypatch):
    asked = []
    monkeypatch.setattr(view, 'IsWindow', lambda hwnd: True)
    monkeypatch.setattr(view, 'SetWindowPos', lambda *arguments: asked.append(arguments) or True)
    there = view.Workspace(types.SimpleNamespace(image='KakaoTalkUI.exe'), view.Shared())
    there.selected = 77
    there.resize({'hwnd': 55, 'w': 600, 'h': 900})            # the user went on to another window meanwhile
    assert not asked
    there.resize({'hwnd': 77, 'w': 600, 'h': 900})
    assert [(hwnd, width, height) for hwnd, _, _, _, width, height, _ in asked] == [(77, 600, 900)]
    how = asked[0][6]
    assert how & 0x0002 and how & 0x0010 and how & 0x4000     # where it is, not made the front window, not waited for


# ---------------------------------------------------------------- which windows get a tab

def test_a_window_that_is_never_the_active_one_gets_no_tab():
    # KakaoTalk's banner at the foot of its main window and its notices are windows of their own that never
    # take the keyboard (WS_EX_NOACTIVATE). They are not windows to look into.
    there = view.Workspace(types.SimpleNamespace(image='KakaoTalkUI.exe'), view.Shared())
    there.frames_before = set()
    banner = view.Win(12, 'Qt6103QWindowIcon', 9, 1234, 625, 156, extended=0x08000000)
    main = view.Win(11, 'Qt6103QWindowIcon', 0, 0, 643, 1400, extended=0x00000100)
    frames, layers = there.choose([banner, main])
    assert [row.hwnd for row in frames] == [11]
    assert [row.hwnd for row in layers] == [11]


# ---------------------------------------------------------------- opened by the program, so that the user sees the work

def test_the_view_for_watching_is_started_unless_one_is_open(monkeypatch):
    started = []
    monkeypatch.setattr(view.desktops, 'start',
                        lambda command, **how: started.append((command, how)) or types.SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(view, 'find', lambda: 0)
    assert ENSURE() is True
    command, how = started[0]
    assert 'view.watch()' in command[-2] and how == {'leave_job': True}
    monkeypatch.setattr(view, 'find', lambda: 4242)
    assert ENSURE() is False and len(started) == 1


def test_a_view_opened_for_watching_takes_nothing_from_the_user(tmp_path, monkeypatch):
    # The program opens it while the user works on something else. A view that is open already is left as it is
    # (also when it was put away small), and nothing becomes the front window.
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    done = []
    monkeypatch.setattr(view, 'find', lambda: 4242)
    monkeypatch.setattr(view.win32gui, 'ShowWindow', lambda *arguments: done.append('show'))
    monkeypatch.setattr(view.win32gui, 'SetForegroundWindow', lambda *arguments: done.append('front'))
    view.main(['--watch'])
    assert done == []
    view.main([])                       # the user asked to look inside: the open one comes up
    assert done == ['show', 'front']


def test_how_the_window_comes_up():
    how = lambda **options: view.comes_up(types.SimpleNamespace(**{'quiet': False, 'watch': False, **options}))
    assert how() == (0, win32con.SW_SHOW)
    # For watching: shown, and the user's program stays the active one. A press on it gives it the keyboard as usual.
    assert how(watch=True) == (0, win32con.SW_SHOWNOACTIVATE)
    assert how(quiet=True) == (win32con.WS_EX_NOACTIVATE, win32con.SW_SHOWNOACTIVATE)


def test_closing_the_view_asks_its_window(monkeypatch):
    posted = []
    monkeypatch.setattr(view.win32gui, 'PostMessage', lambda *arguments: posted.append(arguments))
    monkeypatch.setattr(view, 'find', lambda: 0)
    assert CLOSE() is False and posted == []
    monkeypatch.setattr(view, 'find', lambda: 4242)
    assert CLOSE() is True and posted == [(4242, win32con.WM_CLOSE, 0, 0)]


def test_the_view_goes_to_the_window_an_ai_tool_opens_and_comes_back(monkeypatch):
    clock = {'now': 100.0}
    monkeypatch.setattr(view.time, 'monotonic', lambda: clock['now'])

    def name(hwnd, buffer, size):
        buffer.value = '카카오톡' if hwnd == 1 else '어느 방'
        return 1

    monkeypatch.setattr(view, 'GetWindowTextW', name)
    window = lambda hwnd: view.Win(hwnd, 'Qt6103QWindowIcon', 0, 0, 600, 900)
    there = view.Workspace(types.SimpleNamespace(image='KakaoTalkUI.exe'), view.Shared())
    there.choose([window(2), window(1)])
    assert there.selected == 1                  # the first look: the main window, whatever else is open
    clock['now'] += 60
    there.choose([window(3), window(2), window(1)])
    assert there.selected == 3                  # a room an AI tool opened: the user sees the work
    there.choose([window(2), window(1)])
    assert there.selected == 1                  # closed again: back to what was shown before
    there.at_hand()                             # the user is at the view: it stays where they are
    there.choose([window(4), window(2), window(1)])
    assert there.selected == 1
    clock['now'] += view.HOLD + 1
    there.selected = 2                          # (the user chose that tab a while ago)
    there.choose([window(5), window(4), window(2), window(1)])
    assert there.selected == 5
    there.choose([window(4), window(2), window(1)])
    assert there.selected == 2
