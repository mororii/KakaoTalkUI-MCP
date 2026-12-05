"""Lock mode and a closed main window on the user's OWN screen, on the real KakaoTalk, through the INSTALLED server.
Nothing is restarted, moved or sent.

  1  a server whose settings turn the workspace off (KAKAOTALKUI_SCREEN=normal) works on the user's screen:
     the main window is closed as its X closes it, and the next call opens it again (KakaoTalk stays where it is)
  2  KakaoTalk is locked through its own menu; the health check of the ordinary server opens it with the kept code
  3  locked again; a read through the server of 1 meets the lock, has it opened and reads

    python ws_lock.py <install folder> <repo root>

Printed: one line per step with seconds, codes and counts.
"""
import asyncio
import json
import subprocess
import sys
import time

import ws_default as d      # reads the two arguments; its main() is not run on import
from ws_default import ENV, ROOT, census, connected, say, told, u, workspace
from kakao_mcp import desktops

NORMAL = {**ENV, 'KAKAOTALKUI_SCREEN': 'normal'}


def lock_it():
    """KakaoTalk's own menu: settings button, then the lock item (posted clicks)."""
    done = subprocess.run([sys.executable, '-X', 'utf8', '-B', str(ROOT / 'dev' / 'ps.py'), str(ROOT / 'dev' / 'focus' / 's_lockmenu.ps1'),
                           '{"lock": true}'], capture_output=True, text=True, encoding='utf-8', timeout=120, creationflags=0x08000000)
    try:
        out = json.loads(done.stdout.strip() or '{}')
    except ValueError:
        out = {'unreadable': len(done.stdout)}
    return {key: out.get(key) for key in ('locked_before', 'menu_opened', 'lock_item', 'lock_pressed', 'locked_after', 'popups_left', 'exit')}


def how_it_stands():
    return {'users_screen': census()[0], 'kakaotalk_in_front': bool(workspace.in_use()), 'idle_seconds': round(desktops.idle_seconds(), 1)}


async def main():
    text, pids, main_window = census()
    say('before', place=workspace.place(), programs=len(pids), **how_it_stands())
    if workspace.place() != 'normal' or len(pids) != 1 or workspace._ask_here('health').get('locked'):
        say('not started: KakaoTalk is to be on the users screen, one program, not locked')
        return
    try:
        async with connected(NORMAL) as off:
            say('1 the server with the workspace turned off', **told(await off('kakao_workspace', action='status')))
            posted = bool(u.PostMessageW(main_window, 0x0010, 0, 0))
            await asyncio.sleep(2)
            say('  the main window is closed like its X does', posted=posted, **how_it_stands())
            chats = await off('kakao_list_chats', max_chats=3)
            say('  list_chats after that', **told(chats), place=workspace.place(), the_same_program=census()[1] == pids, **how_it_stands())

            say('2 locked through its menu', **await asyncio.to_thread(lock_it), **how_it_stands())
            async with connected(ENV) as call:
                answer = await call('kakao_health_check')
                say('  health check of the ordinary server', **told(answer), place=workspace.place())

            say('3 locked again', **await asyncio.to_thread(lock_it), **how_it_stands())
            read = await off('kakao_read_messages', room_name='나와의 채팅', max_messages=3)
            say('  a read through the server with the workspace turned off', **told(read), place=workspace.place(),
                the_same_program=census()[1] == pids)
            say('  health', **told(await off('kakao_health_check')))
    finally:
        try:
            if workspace._ask_here('health').get('locked'):
                facts = workspace._open_lock(workspace._ask_here)
                say('END: still locked, opened the way "show" opens it', locked=facts.get('locked'), code=(facts.get('lock') or {}).get('code'))
        except Exception as error:
            say('END: could not look', kind=type(error).__name__)
        d.stop.set()
        time.sleep(0.3)
        say('after', place=workspace.place(), the_same_program=census()[1] == pids, locked=workspace._ask_here('health').get('locked'), **how_it_stands())


asyncio.run(main())
