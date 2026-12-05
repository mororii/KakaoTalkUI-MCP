"""The rules of 1.4.0 as a user's AI tool meets them, on the real KakaoTalk, through the INSTALLED server:

  1  the health check does not move KakaoTalk and says what the next call does
  2  a send to "나와의 채팅" (those words) moves KakaoTalk that is on the user's screen to the workspace first,
     also when it was taken out before, and sends there (one message, to the chat with oneself)
  3  "view" shows the workspace window and moves nothing
  4  the button's menu line "hide" does nothing while KakaoTalk is hidden already
  5  the main window closed (as its X closes it) is opened again by the next call
  6  KakaoTalk taken out by a server that has no lock code stands locked on the user's screen;
     the next health check of the ordinary server opens it with the kept code
  (whatever happens, at the end KakaoTalk is on the user's screen and open)

    python ws_default.py <install folder> <repo root> [dry]

dry: nothing is moved and nothing is sent: the tool texts, the health check, "status" and "view" as KakaoTalk stands.
Printed: one line per step with seconds, codes and counts. No names, no message text.
"""
import asyncio
import ctypes as C
import json
import sys
import threading
import time
from contextlib import asynccontextmanager
from ctypes import wintypes as W
from pathlib import Path

APP, ROOT = Path(sys.argv[1]), Path(sys.argv[2])
DRY = (sys.argv[3] if len(sys.argv) > 3 else '') == 'dry'
sys.path.insert(0, str(ROOT / 'dev' / 'focus'))
sys.path.insert(0, str(ROOT / 'dev'))
import ws_final as f  # noqa: E402,F401  (changes sys.argv)
from ws_final import ENV, b, find, installed  # noqa: E402
import rooms  # noqa: E402
from kakao_mcp import desktops, qt_controller, tray, view, workspace  # noqa: E402

u = C.WinDLL('user32')
u.IsWindowVisible.argtypes = u.IsIconic.argtypes = [W.HWND]
u.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
MAIN = {'카카오톡', 'KakaoTalk'}
BEGAN = time.monotonic()
stop, fronts, step_now = threading.Event(), {}, ['before']
NO_CODE = {**ENV, 'KAKAOTALKUI_LOCK_PIN': 'none'}       # not digits: this server has no lock code to type


def say(step, **facts):
    print(time.strftime('%H:%M:%S'), f'+{time.monotonic() - BEGAN:5.1f}s', step, json.dumps(facts, ensure_ascii=False), flush=True)


def census():
    """KakaoTalk's top-level windows on the desktop of this thread: a short text, the pids, the main window."""
    kinds, pids, main = {}, set(), None
    for pid, hwnd, title in qt_controller._qt_windows():
        state = 'min' if u.IsIconic(hwnd) else 'shown' if u.IsWindowVisible(hwnd) else 'hidden'
        key = f"{'MAIN' if title in MAIN else 'other'}:{state}"
        kinds[key] = kinds.get(key, 0) + 1
        pids.add(pid)
        main = hwnd if title in MAIN else main
    return ' '.join(f'{key}×{count}' if count > 1 else key for key, count in sorted(kinds.items())) or '-', sorted(pids), main


def there():
    if not desktops.exists(workspace.NAME):
        return '-', [], None
    try:
        return desktops.on(workspace.NAME, census)
    except Exception as error:
        return f'({type(error).__name__})', [], None


def watch_front():
    """How often a KakaoTalk window of the user's screen became the window in front, by step."""
    was = False
    while not stop.is_set():
        try:
            now = desktops.front_process() in set(census()[1])
        except Exception:
            now = was
        if now and not was:
            fronts[step_now[0]] = fronts.get(step_now[0], 0) + 1
        was = now
        stop.wait(0.05)


def told(data, *more):
    keys = ('_seconds', '_failed', 'code', 'status', 'screen', 'setting', 'next_call', 'not_moved_because', 'view', 'unlocked',
            'locked', 'window_restored', 'seconds', 'running', 'success', 'mcp_version', 'open_room_count', *more)
    facts = {key: data[key] for key in keys if key in data}
    for key in ('error', 'lock_check_error', 'unlock_error'):
        if data.get(key):
            facts[key] = rooms.mask(str(data[key]))[:170]
    for key in ('chats', 'messages', 'results'):
        if isinstance(data.get(key), list):
            facts[f'{key}_count'] = len(data[key])
    return facts


@asynccontextmanager
async def connected(env):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    command = installed(APP)
    async with stdio_client(StdioServerParameters(command=command[0], args=command[1:], env=env)) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            hello = await session.initialize()

            async def call(name, **arguments):
                began = time.perf_counter()
                result = await session.call_tool(name, arguments)
                try:
                    data = result.structuredContent or json.loads(result.content[0].text)
                except (ValueError, IndexError):
                    data = {'error': result.content[0].text if result.content else 'no content'}
                data['_failed'] = bool(result.isError) or 'error' in data or data.get('success') is False
                data['_seconds'] = round(time.perf_counter() - began, 1)
                return data
            call.session, call.hello = session, hello
            yield call


def at(step):
    step_now[0] = step


async def texts(call):
    """What an AI tool reads before it starts: the server's instructions and the tool descriptions."""
    said = call.hello.instructions or ''
    tools = {tool.name: tool.description or '' for tool in (await call.session.list_tools()).tools}
    space = tools.get('kakao_workspace', '')
    say('0 what the AI tool is told', tools=len(tools),
        instructions={word: word in said for word in ('나와의 채팅', '카카오톡 Workspace', 'kakao_workspace', 'Never end')},
        kakao_workspace={word: word in space for word in ('"view"', '"status"', 'restart', 'Stop-Process', 'needs_users_screen')},
        kakao_search_names_the_self_chat='나와의 채팅' in tools.get('kakao_search', ''),
        health_says_it_never_moves='never moves' in tools.get('kakao_health_check', ''))


async def main():
    before = b.facts()
    say('before', **{key: before.get(key) for key in ('screen', 'next_call', 'held', 'locked', 'button_running', 'window_where_the_user_keeps_it')},
        users_screen=census()[0], workspace=there()[0], kakaotalk_in_front=bool(workspace.in_use()))
    threading.Thread(target=watch_front, daemon=True).start()
    try:
        async with connected(ENV) as call:
            await texts(call)
            at('1 health')
            answer = await call('kakao_health_check')
            say('1 health check', **told(answer), says_next=('moves it there first' in str(answer.get('workspace'))), still_on=workspace.place())
            say('  status', **told(await call('kakao_workspace', action='status')))
            say('  view while on the users screen', **told(await call('kakao_workspace', action='view')))
            if DRY or before.get('screen') != 'normal' or before.get('locked'):
                say('not moved (dry, or KakaoTalk is not on the users screen, or is locked)')
                return
            if workspace.in_use():
                say('KakaoTalk is the window in front: the next call would work on the users screen. Stopped; nothing was moved or sent.')
                return

            at('2 send')
            pid_before = census()[1]
            text = f'[KakaoTalkUI MCP 1.4.0 확인] Workspace {time.strftime("%H:%M:%S")}'
            sent = await call('kakao_send_message', room_name='나와의 채팅', message=text)
            say('2 send to the words for the self chat', **told(sent), now_on=workspace.place(), users_screen=census()[0], workspace=there()[0])
            if workspace.place() != 'workspace':
                say('KakaoTalk is not on the workspace: the rest is not run')
                return
            say('  status', **told(await call('kakao_workspace', action='status')))
            read = await call('kakao_read_messages', room_name='나와의 채팅', max_messages=5)
            seen = sum(1 for message in read.get('messages') or [] if text in json.dumps(message, ensure_ascii=False))
            say('  read there', **told(read), the_sent_text_seen=seen)
            found = await call('kakao_search', query='나와의 채팅')
            say('  search for the words', **told(found), kinds=[row.get('kind') for row in found.get('results') or []][:3])

            at('3 view')
            say('3 view', **told(await call('kakao_workspace', action='view')), still_on=workspace.place(), view_window=bool(find(view.CLASS)))

            at('4 menu line')
            button, pids = find(tray.WINDOW_CLASS), there()[1]
            if button:
                u.PostMessageW(button, 0x0111, tray.HIDE, 0)       # the menu's "hide", chosen after an AI tool hid it already
                await asyncio.sleep(4)
                say('4 the menu line "hide" while it is hidden', still_on=workspace.place(), the_same_program=there()[1] == pids)
            else:
                say('4 no button next to the clock: not tried')

            at('5 main closed')
            text_there, pids, main = there()
            closed = bool(main) and bool(desktops.on(workspace.NAME, u.PostMessageW, main, 0x0010, 0, 0))
            await asyncio.sleep(2)
            say('5 the main window is closed like its X does', posted=closed, workspace_before=text_there, workspace_after=there()[0])
            chats = await call('kakao_list_chats', max_chats=3)
            say('  list_chats after that', **told(chats), workspace=there()[0], the_same_program=there()[1] == pids)
            say('  health', **told(await call('kakao_health_check')))

        at('6 out without a code')
        async with connected(NO_CODE) as other:
            shown = await other('kakao_workspace', action='show')
            say('6 taken out by a server that has no lock code', **told(shown), users_screen=census()[0], the_program_was=pid_before != census()[1] and 'another (restarted)')
        await asyncio.sleep(3)      # the connection is closed: is KakaoTalk still there?
        say('  after that connection closed', users_screen=census()[0], kakaotalk_in_front=bool(workspace.in_use()))
        async with connected(ENV) as call:
            at('6 health opens the lock')
            answer = await call('kakao_health_check')
            say('  health check of the ordinary server', **told(answer), still_on=workspace.place())
            if answer.get('locked'):
                await asyncio.sleep(6)
                answer = await call('kakao_health_check')
                say('  once more six seconds later', **told(answer), kakaotalk_in_front=bool(workspace.in_use()))
            say('  status', **told(await call('kakao_workspace', action='status')))
    finally:
        at('end')
        try:
            if workspace.place() == 'workspace':
                say('END: still on the workspace, taken out with the product function', **told(workspace.show(discard_drafts=True)))
            health = workspace._ask_here('health')
            if health.get('locked'):
                facts = workspace._open_lock(workspace._ask_here)
                say('END: still locked on the users screen, opened the way "show" opens it', locked=facts.get('locked'), code=(facts.get('lock') or {}).get('code'))
        except Exception as error:
            say('END: could not put it right', error=rooms.mask(str(error))[:200], kind=type(error).__name__)
        stop.set()
        time.sleep(0.3)
        after = b.facts()
        say('after', **{key: after.get(key) for key in ('screen', 'next_call', 'held', 'locked', 'button_running', 'window_where_the_user_keeps_it')},
            users_screen=census()[0], workspace=there()[0])
        say('times a KakaoTalk window became the window in front on the users screen, by step', **fronts)


if __name__ == '__main__':
    asyncio.run(main())
