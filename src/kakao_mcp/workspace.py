"""KakaoTalk on a desktop of its own (the workspace), where none of its windows can come in front of the
program the user is in.

Settings, read from the MCP server's environment (the AI tool's MCP settings for this server) and, where that
says nothing, from the settings window:
  KAKAOTALKUI_SCREEN=hidden      the tools work on the workspace: a tool call that finds KakaoTalk on the user's
                                 screen moves it there first (also after the user took it out)
  KAKAOTALKUI_SCREEN=normal      the tools work on the user's screen; nothing is moved unless it is asked for
  KAKAOTALKUI_LOCK_PIN=<digits>  typed into KakaoTalk's lock screen when KakaoTalk is in lock mode

Windows cannot move the windows of a running program to another desktop, so a move asks KakaoTalk to exit
(the way Windows does at sign-out) and starts it again on the other desktop. While KakaoTalk is on the
workspace the tools run there too, in a helper process (workspace_backend); this server passes the calls on.
"""
import base64
import ctypes
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import Future, TimeoutError as FutureTimeout
from pathlib import Path

from . import desktops
from .ui_lock import operation

NAME = 'KakaoTalkUiMcpWorkspace'
BACKEND = 'KAKAO_MCP_BACKEND'          # set in the helper process: it runs the tools, it never passes them on
MAIN_TITLES = {'카카오톡', 'KakaoTalk'}
_HIDDEN = {'hidden', 'hide', 'workspace', '숨김'}
_OFF = {'off', '0', 'no', 'false', '끔'}
_NORMAL = {'normal', 'screen', '보통'} | _OFF


class Refused(RuntimeError):
    def __init__(self, message, code='operation_failed'):
        super().__init__(message)
        self.code = code
        self.candidates = None


# ---------------------------------------------------------------- settings and what is remembered

def wanted(environ=None):
    """'hidden': KakaoTalk is worked on the workspace. That is how this program works unless it is told otherwise.
    'normal': on the user's own screen. A tool's MCP settings are asked first, then the settings window; a word
    that means neither is passed over."""
    for value in ((os.environ if environ is None else environ).get('KAKAOTALKUI_SCREEN', ''), settings().get('screen', '')):
        value = str(value).strip().lower()
        if value in _HIDDEN:
            return 'hidden'
        if value in _NORMAL:
            return 'normal'
    return 'hidden'


def lock_code(environ=None):
    """The lock code of the settings, or '' when there is none or it is not 4 to 8 plain digits."""
    value = (os.environ if environ is None else environ).get('KAKAOTALKUI_LOCK_PIN', '').strip()
    value = value or _unsealed(settings().get('lock', ''))
    return value if re.fullmatch(r'[0-9]{4,8}', value) else ''


def watching(environ=None):
    """True when the view is to open by itself while an AI tool works on hidden KakaoTalk, so that the user sees
    the work. That is how it is installed; the settings can turn it off."""
    value = (os.environ if environ is None else environ).get('KAKAOTALKUI_VIEW', '').strip().lower()
    if value:
        return value not in _OFF
    return settings().get('watch', True) is not False


# What the settings window keeps, for every AI tool and for the button (which no AI tool starts, so it has
# no MCP settings to read). The MCP settings of a tool win over it. The lock code is kept the way Windows
# keeps passwords for one user (DPAPI): the file is of no use to another account or on another PC.

def settings_file():
    return state_file().with_name('settings.json')


def settings():
    try:
        data = json.loads(settings_file().read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(screen=None, lock_code=None, watch=None):
    """screen: 'hidden' or 'normal'. lock_code: digits, or '' to forget it. watch: whether the view opens by
    itself while an AI tool works on hidden KakaoTalk. None leaves a setting as it is."""
    data = settings()
    if watch is not None:
        data['watch'] = bool(watch)
    if lock_code is not None:
        if lock_code and not re.fullmatch(r'[0-9]{4,8}', lock_code):
            raise ValueError('The lock code is 4 to 8 digits.')
        data['lock'] = _sealed(lock_code) if lock_code else ''
    if screen is not None:
        data['screen'] = 'hidden' if screen in _HIDDEN else 'normal'
    path = settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding='utf-8')
    if state().get('held'):         # the user was at the settings: a move that a lock stopped may be tried again
        remember(held=None)


class _Blob(ctypes.Structure):
    _fields_ = [('size', ctypes.c_ulong), ('data', ctypes.POINTER(ctypes.c_char))]


def _dpapi(function, data):
    source, result = _Blob(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char))), _Blob()
    call = getattr(ctypes.WinDLL('crypt32', use_last_error=True), function)
    call.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                     ctypes.c_ulong, ctypes.POINTER(_Blob)]
    if not call(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):     # 1: never ask on screen
        raise OSError(ctypes.get_last_error(), function)
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        free = ctypes.WinDLL('kernel32').LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(result.data)


def _sealed(text):
    return base64.b64encode(_dpapi('CryptProtectData', text.encode('utf-8'))).decode('ascii')


def _unsealed(sealed):
    if not sealed:
        return ''
    try:
        return _dpapi('CryptUnprotectData', base64.b64decode(sealed, validate=True)).decode('utf-8')
    except (OSError, ValueError):
        return ''


def plan(place, want, held):
    """Where a tool call runs: 'there' (the workspace), 'here', or 'move' (take KakaoTalk there first).
    The setting decides: with 'hidden' the tools work on the workspace, also after KakaoTalk was taken out.
    held: why it is not moved by itself for now (see held()), or None."""
    if place == 'workspace':
        return 'there'
    if place == 'normal' and want == 'hidden' and not held:
        return 'move'
    return 'here'


def state_file():
    base = os.environ.get('LOCALAPPDATA') or str(Path.home() / 'AppData' / 'Local')
    return Path(base) / 'KakaoTalkUI-MCP' / 'workspace.json'


def state():
    try:
        data = json.loads(state_file().read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def remember(**changes):
    data = {**state(), **changes}
    path = state_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    return data


def held():
    """Why KakaoTalk is not moved to the workspace by itself for now (a code), or None.

    A move that ended at a lock screen nothing could open put KakaoTalk back on the user's screen. The next tool
    call would close and start it again and end the same way, so it works where KakaoTalk is until something
    changed: a hide that was asked for, the settings window saved, or a lock code where there was none."""
    kept = state().get('held')
    if not isinstance(kept, dict):
        return None
    if not kept.get('had_code') and lock_code():
        return None
    return kept.get('why') or 'kakaotalk_locked'


# ---------------------------------------------------------------- where KakaoTalk is

def _windows_here():
    from . import qt_controller
    return qt_controller._qt_windows()


def _windows_there():
    if not desktops.exists(NAME):
        return []
    try:
        return desktops.on(NAME, _windows_here)
    except LookupError:
        return []


def place():
    """'workspace', 'normal' (the user's screen) or 'off' (no KakaoTalk window anywhere)."""
    if _windows_there():
        return 'workspace'
    return 'normal' if _windows_here() else 'off'


def in_use():
    """Why KakaoTalk is not moved without being asked right now (None: nothing against it)."""
    if desktops.front_process() in {pid for pid, _, _ in _windows_here()}:
        return 'KakaoTalk is the window in front'
    return None


def at_it():
    """True when the user is at KakaoTalk on their own screen right now: its window in front, and a key or the mouse
    used in the last two seconds. In front alone is not that: KakaoTalk comes up in front when it is started."""
    return bool(in_use()) and desktops.idle_seconds() < 2.0


def route(move=True):
    """True when this tool call is to run on the workspace. Moves KakaoTalk there first when the settings ask.
    move=False: a call that only looks, or that only works on the user's screen, leaves KakaoTalk where it is."""
    if os.environ.get(BACKEND):
        return False
    step = plan(place(), wanted(), held())
    if step == 'move' and move and not in_use():
        try:
            hide()
            _show_view()
            return True
        except Refused as error:
            if error.code != 'draft_exists':
                raise
            # The user is in the middle of writing something: this call works on their screen, as before.
    if step == 'there':
        _show_button()      # after an update or a restart KakaoTalk may be hidden with nothing on the screen saying so
        _show_view()
        return True
    backend.close()
    return False


# ---------------------------------------------------------------- lock mode

NO_CODE = ('KakaoTalk is in lock mode and no lock code is kept. The user types the code in the KakaoTalk window '
           '(KakaoTalk on the workspace is taken out for that), or keeps it in "카카오톡 Workspace 설정" so that it is '
           'opened for them (KAKAOTALKUI_LOCK_PIN in the MCP settings does the same).')
OPEN_NOW = ('KakaoTalk was in lock mode and is open now. Nothing was sent by this call (a send is never repeated '
            'by itself): send again.')


def unlock():
    """Type the kept lock code into the lock screen of the KakaoTalk on this desktop, once. The code comes from
    this process's own settings; it is never part of a request or an answer. {'locked': False, ...} when the
    screen opened, {'error', 'code'} when nothing was typed; a code KakaoTalk refuses is an exception."""
    from . import qt_controller
    code = lock_code()
    if not code:
        return {'error': NO_CODE, 'code': 'kakaotalk_locked'}
    if not os.environ.get(BACKEND):
        # On the user's own screen the user may be typing the code themselves: they get a moment to finish or to
        # let go. (A lock screen they opened meanwhile takes no key: the worker types only into a lock screen.)
        deadline = time.monotonic() + 4
        while at_it() and time.monotonic() < deadline:
            time.sleep(0.25)
        if at_it():
            return {'error': 'KakaoTalk is in lock mode and the user is at the lock screen on their own screen right '
                             'now (its window in front, keyboard or mouse in use), so nothing was typed for them. '
                             'Call again in a few seconds.', 'code': 'kakaotalk_locked'}
    return qt_controller.call('unlock', code=code)


def _opened():
    """True when the kept lock code opened the lock screen just now."""
    try:
        return bool(lock_code()) and not unlock().get('error')
    except Exception:
        return False


def through_lock(name, run):
    """Run a tool on the KakaoTalk of this desktop (run() gives its answer). KakaoTalk locks itself after a
    while, and after every start when lock mode is on: a call that met the lock screen has it opened with the
    kept code. A read is then run once more. A send is not: the caller is told to send again."""
    sends = str(name).startswith('kakao_send_')
    try:
        result = run()
    except Exception as error:
        if getattr(error, 'code', None) != 'kakaotalk_locked' or not _opened():
            raise
        if sends:
            raise Refused(OPEN_NOW, 'kakaotalk_locked') from None
        return run()
    if isinstance(result, dict) and result.get('code') == 'kakaotalk_locked' and _opened():
        return {**result, 'error': OPEN_NOW} if sends else run()
    return result


# ---------------------------------------------------------------- the helper on the workspace

class Backend:
    """This server's line to its helper process on the workspace desktop."""

    def __init__(self):
        self.process, self.lock, self.waiting, self.count = None, threading.Lock(), {}, 0

    def start(self):
        desktops.make(NAME)
        # The same Python and the same copy of this package as the server, whatever else is installed.
        package_parent = str(Path(__file__).resolve().parent.parent)
        code = 'import sys; sys.path.insert(0, sys.argv[1]); from kakao_mcp import workspace_backend; workspace_backend.main()'
        mode = ['-X', 'utf8'] if sys.flags.utf8_mode else []
        return desktops.start([sys.executable, *mode, '-c', code, package_parent], desktop=NAME, pipes=True,
                              environment=dict(os.environ, **{BACKEND: '1'}))

    def _read(self, process):
        try:
            for line in process.stdout:
                try:
                    reply = json.loads(line)
                except ValueError:
                    continue
                waiting = self.waiting.pop(reply.get('id'), None)
                if waiting and not waiting[1].done():
                    waiting[1].set_result(reply)
        except (OSError, ValueError):
            pass
        self._fail(process, 'The KakaoTalk workspace helper stopped. Check the room before retrying.')

    def _fail(self, process, message):
        for ident, (owner, future) in list(self.waiting.items()):
            if owner is process and not future.done():
                self.waiting.pop(ident, None)
                future.set_exception(RuntimeError(message))

    def _drop(self):
        process, self.process = self.process, None
        if process is None:
            return
        try:
            process.stdin.close()       # the helper ends by itself when its input ends
        except (OSError, ValueError):
            pass
        if process.wait(2) is None:
            process.kill()
        process.close()
        self._fail(process, 'The KakaoTalk workspace helper was closed.')

    def close(self):
        with self.lock:
            self._drop()

    def call(self, tool, arguments, timeout=900):
        with self.lock:
            if self.process is None or self.process.poll() is not None:
                self._drop()
                self.process = self.start()
                threading.Thread(target=self._read, args=(self.process,), daemon=True).start()
            process = self.process
            self.count += 1
            ident, future = self.count, Future()
            self.waiting[ident] = (process, future)
            try:
                process.stdin.write(json.dumps({'id': ident, 'tool': tool, 'arguments': arguments},
                                               ensure_ascii=True).encode('ascii') + b'\n')
                process.stdin.flush()
            except (OSError, ValueError) as error:
                self.waiting.pop(ident, None)
                self._drop()
                raise RuntimeError('The KakaoTalk workspace helper could not be reached. Nothing was started.') from error
        try:
            reply = future.result(timeout)
        except FutureTimeout:
            self.waiting.pop(ident, None)
            self.close()
            raise RuntimeError(f'The KakaoTalk workspace helper did not answer in {timeout}s. '
                               'Check the room before retrying.') from None
        if 'result' in reply:
            return reply['result']
        return {key: reply[key] for key in ('error', 'code', 'candidates') if key in reply}


backend = Backend()


def forward(tool, arguments, timeout=900):
    return backend.call(tool, dict(arguments), timeout)


# ---------------------------------------------------------------- moving KakaoTalk

def _wait_for(windows, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = windows()
        if found:
            return found
        time.sleep(0.2)
    return []


def _main(windows):
    return next((hwnd for _, hwnd, title in windows if title in MAIN_TITLES), None)


def _ask_there(action):
    return backend.call('__unlock__' if action == 'unlock' else 'kakao_health_check', {}, 60)


def _ask_here(action):
    from . import qt_controller
    try:
        if action == 'unlock':
            return qt_controller.call('unlock', code=lock_code())
        return {'running': True, **qt_controller.call('health')}
    except Exception as error:
        return {'error': str(error), 'code': getattr(error, 'code', None) or 'operation_failed'}


def _open_lock(ask, unlock=True):
    """After a start: is KakaoTalk in lock mode, and did the code of the settings open it?

    ask('health') and ask('unlock') run where KakaoTalk is and give a dict ('error' when they failed).
    A KakaoTalk that is still starting fails or changes its answer, so nothing is typed before it has said
    the same thing twice. The code is typed by one request, once."""
    facts, seen, deadline = {}, None, time.monotonic() + 30
    while time.monotonic() < deadline:
        health = ask('health')
        now = bool(health['locked']) if health.get('running') and 'locked' in health else None
        if now is not None and now == seen:
            facts['locked'] = now
            break
        seen = now
        time.sleep(0.5)
    if facts.get('locked') and unlock:
        answer = ask('unlock')
        if answer.get('error'):
            facts['lock'] = {'error': answer['error'], 'code': answer.get('code')}
        else:
            facts['locked'] = bool(answer.get('locked'))
    return facts


def _put_back(windows, run):
    """Put the main window where the user keeps it (KakaoTalk starts at its own size after it was asked to
    exit). run(function, *arguments) calls on the desktop KakaoTalk is on. True when the window is there."""
    saved = state().get('placement')
    for _ in range(2):
        main = _main(windows())
        if not (saved and main):
            return False
        run(desktops.place_window, main, saved)
        time.sleep(0.5)
        now = run(desktops.placement, main)
        if now and now['box'] == saved['box']:
            return True
    return False


MOVE_COST = 'KakaoTalk restarts: about 15 seconds, and open chat rooms close'


def status():
    """Where KakaoTalk is and what the next tool call does about it, in words an AI tool can act on."""
    spot, want, why = place(), wanted(), held()
    answer = {'screen': spot, 'setting': want, 'lock_code_set': bool(lock_code())}
    if spot == 'workspace':
        answer['next_call'] = 'workspace'
        answer['message'] = ("KakaoTalk is on the workspace and the tools work there. Its own windows are not on the "
                             "user's screen; the user sees it in the \"카카오톡 Workspace\" window, which opens by itself "
                             "while a tool works (kakao_workspace \"view\" opens it when asked).")
    elif spot == 'off':
        answer['next_call'] = 'users_screen'
        answer['message'] = 'KakaoTalk is not running.'
    elif want == 'hidden' and why:
        answer.update(next_call='users_screen', not_moved_because=why)
        answer['message'] = ("KakaoTalk is on the user's screen and the tools work there for now: it was in lock "
                             f"mode and could not be opened on the workspace ({why}). It is moved again after the "
                             "user saves the lock code in \"카카오톡 Workspace 설정\", or when kakao_workspace \"hide\" is asked.")
    elif want == 'hidden':
        answer['next_call'] = 'moves_to_workspace'
        answer['message'] = ("KakaoTalk is on the user's screen. The setting is the workspace, so the next tool call "
                             f"that works on KakaoTalk moves it there first ({MOVE_COST}). It is left where it is "
                             "while the user is in it: its window in front, or text typed and not sent.")
    else:
        answer['next_call'] = 'users_screen'
        answer['message'] = ("KakaoTalk is on the user's screen and the tools work there: the workspace is turned off "
                             "in the settings (\"카카오톡 Workspace 설정\").")
    return answer


def _unsent(held):
    """The refusal for open rooms that hold typed text (or could not be checked), or None."""
    if held.get('error'):
        error = Refused('Could not check the open chat rooms for text that was typed and not sent '
                        f"({held['error']}). A move closes KakaoTalk and such text is lost. "
                        'Ask the user; to move anyway call again with discard_drafts=true.', 'draft_exists')
        error.candidates = []
        return error
    rooms = list(held.get('rooms') or []) + list(held.get('unknown') or [])
    if not rooms:
        return None
    error = Refused(f'{len(rooms)} open chat room(s) hold text that was typed and not sent, or could not be '
                    'checked. A move closes KakaoTalk and that text is lost. Ask the user; to move anyway '
                    'call again with discard_drafts=true.', 'draft_exists')
    error.candidates = rooms
    return error


def _start_here(exe):
    desktops.start([exe], environment='user', folder=str(Path(exe).parent), leave_job=True).close()


def _leave_workspace():
    """KakaoTalk exits on the workspace and starts on the user's screen. Gives its windows there."""
    backend.close()
    pids = {pid for pid, _, _ in _windows_there()}
    exe = next((path for path in map(desktops.image_path, pids) if path), None) or state().get('exe')
    if not exe:
        raise Refused('Could not find where KakaoTalk is installed. Nothing was moved.')
    left = desktops.on(NAME, desktops.ask_to_exit, pids)
    if not left['exited']:
        raise Refused('KakaoTalk did not exit when asked. It is still on the workspace.')
    _start_here(exe)
    return _wait_for(_windows_here, 60)


def _show_button():
    """KakaoTalk is out of sight now: have the button next to the clock on the user's screen, which says
    where KakaoTalk went and brings it back. A button that cannot start does not undo the move."""
    try:
        from . import tray
        tray.ensure()
    except Exception:
        pass


def _show_view():
    """An AI tool is about to work on KakaoTalk that is out of sight: the view opens on the user's screen (without
    taking the keyboard), so that the user sees that it is at work and what it does. Unless the settings say no.
    A view that cannot open does not stop the work."""
    try:
        if watching():
            from . import view
            view.ensure()
    except Exception:
        pass


def _close_view():
    try:
        from . import view
        view.close()
    except Exception:
        pass


def look():
    """The user asked to see KakaoTalk: where it is hidden, the view is opened (or brought up) on their screen.
    KakaoTalk stays where it is; nothing is closed or started again."""
    answer = status()
    if answer['screen'] != 'workspace':
        answer['view'] = 'not_needed'       # its own windows are on the user's screen, or it is not running
        return answer
    from . import view
    view.bring()
    answer['view'] = 'open'
    return answer


def hide(discard_drafts=False):
    """Move KakaoTalk to the workspace. It exits here and starts there; open rooms close."""
    from . import qt_bridge, qt_controller
    began = time.monotonic()
    with operation():       # no tool call is in the middle of a room while KakaoTalk is asked to exit
        spot = place()
        if spot == 'off':
            raise Refused('KakaoTalk is not running. Start KakaoTalk for PC and log in.', 'not_running')
        if spot == 'normal':
            windows = _windows_here()
            pids = {pid for pid, _, _ in windows}
            if len(pids) != 1:
                raise Refused(f'Expected one KakaoTalk on this screen, found {len(pids)}. Nothing was moved.')
            exe = desktops.image_path(next(iter(pids)))
            if not exe:
                raise Refused('Could not find where KakaoTalk is installed. Nothing was moved.')
            if not discard_drafts:
                unsent = _unsent(qt_controller.call('drafts'))
                if unsent:
                    raise unsent
            main = _main(windows)
            remember(exe=exe, placement=desktops.placement(main) if main else state().get('placement'))
            qt_bridge.bridge.close()        # the worker on this screen has nothing left to work on
            left = desktops.ask_to_exit(pids)
            if not left['exited']:
                raise Refused('KakaoTalk did not exit when asked (it may be showing a question). Nothing was moved.')
            desktops.make(NAME)
            desktops.start([exe], desktop=NAME, environment='user', folder=str(Path(exe).parent), leave_job=True).close()
            if not _wait_for(_windows_there, 60):
                _start_here(exe)
                raise Refused('KakaoTalk did not start on the workspace. It was started on your screen again.')
    facts = _open_lock(_ask_there)     # through the helper, which takes the same lock for each of its steps
    if facts.get('lock'):
        # Lock mode and no way in. Nobody can type the code into a KakaoTalk nobody sees, so it goes back,
        # and it is not moved again by itself: the next call would only restart it twice more.
        code = facts['lock'].get('code') or 'kakaotalk_locked'
        with operation():
            _leave_workspace()
        remember(held={'why': code, 'had_code': bool(lock_code())})
        raise Refused('KakaoTalk is in lock mode and could not be opened on the workspace, so it is back on your '
                      f"screen. {facts['lock']['error']}", code)
    remember(held=None)
    facts['window_restored'] = _put_back(_windows_there, lambda function, *arguments: desktops.on(NAME, function, *arguments))
    _show_button()
    return {**status(), **facts, 'seconds': round(time.monotonic() - began, 1)}


def show(discard_drafts=False):
    """Take KakaoTalk out of the workspace: it exits there and starts on the user's screen."""
    began = time.monotonic()
    if place() != 'workspace':
        return {**status(), 'seconds': 0.0}
    if not discard_drafts:
        held = backend.call('__drafts__', {}, 60)
        if held.get('code') == 'busy':      # a tool call is at work there: nothing was looked at, nothing is moved
            raise TimeoutError(held.get('error') or 'Another KakaoTalk operation is busy; no action started')
        unsent = _unsent(held)
        if unsent:
            raise unsent
    with operation():
        if not _leave_workspace():
            raise Refused('KakaoTalk was started on your screen but shows no window yet.')
        # Without a code the lock screen is left to the user, who is at the screen.
        facts = _open_lock(_ask_here, unlock=bool(lock_code()))
        facts['window_restored'] = _put_back(_windows_here, lambda function, *arguments: function(*arguments))
    _close_view()               # nothing is left there to look at
    return {**status(), **facts, 'seconds': round(time.monotonic() - began, 1)}


# ---------------------------------------------------------------- the button (a shortcut runs it; no AI tool needed)

def _korean():
    return ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x12


def _ask(text):
    """The question before typed text is lost. The buttons say what they do; Enter presses the one that keeps it."""
    from . import dialogs
    if _korean():
        return dialogs.ask('그래도 카카오톡을 옮길까요?', text, yes='글을 버리고 옮기기', no='그대로 두기')
    return dialogs.ask('Move KakaoTalk anyway?', text, yes='Lose the text and move', no='Leave it')


def _tell(text):
    from . import dialogs
    dialogs.tell(*dialogs.parts(text))


def _question(error):
    rooms = ', '.join(getattr(error, 'candidates', None) or [])
    if _korean():
        lead = f'보내지 않은 글이 있는 대화방: {rooms}' if rooms else '열린 대화방에 보내지 않은 글이 있는지 확인하지 못했습니다.'
        return f'{lead}\n\n카카오톡을 옮기면 껐다 켜지므로 그 글은 사라집니다.'
    lead = f'Chat rooms with text that was not sent: {rooms}' if rooms else 'The open chat rooms could not be checked for unsent text.'
    return f'{lead}\n\nMoving KakaoTalk closes it and starts it again, so that text is lost.'


def _when_free(action, **options):
    """A tool call that is at work on KakaoTalk is let finish first (the move waits up to two minutes)."""
    deadline = time.monotonic() + 120
    while True:
        try:
            return action(**options)
        except TimeoutError:        # ui_lock: another operation holds KakaoTalk; nothing was started
            if time.monotonic() >= deadline:
                raise
            time.sleep(1)


def leave():
    """For the uninstaller, which cannot ask: KakaoTalk is not left where nobody sees it (text typed there
    and not sent is lost), and the button goes away."""
    answer = status()
    if answer['screen'] == 'workspace':
        try:
            answer = _when_free(show, discard_drafts=True)
        except Exception as error:
            code = 'busy' if isinstance(error, TimeoutError) else getattr(error, 'code', None) or 'operation_failed'
            answer = {'error': str(error), 'code': code}
    try:
        from . import tray
        tray.stop()
    except Exception:
        pass
    _close_view()               # it is a program of this folder too
    return answer


def button(verb, ask=_ask, tell=_tell):
    """toggle, hide or show for a person: a question before typed text is lost, and a message when it fails.
    hide and show do that and no more: where KakaoTalk is there already, nothing is asked of it."""
    spot = place()
    if verb == 'toggle':
        verb = 'show' if spot == 'workspace' else 'hide'
    action = {'hide': hide, 'show': show}.get(verb)
    if action is None or (verb, spot) in (('hide', 'workspace'), ('show', 'normal')):
        return status()
    try:
        try:
            return _when_free(action)
        except Refused as error:
            if error.code != 'draft_exists' or not ask(_question(error)):
                raise
            return _when_free(action, discard_drafts=True)
    except Exception as error:
        code = 'busy' if isinstance(error, TimeoutError) else getattr(error, 'code', None) or 'operation_failed'
        answer = {'error': str(error), 'code': code}
        if answer['code'] != 'draft_exists':        # the user already answered that one
            tell(('카카오톡을 옮기지 못했습니다.\n\n' if _korean() else 'KakaoTalk could not be moved.\n\n') + str(error))
        return answer
