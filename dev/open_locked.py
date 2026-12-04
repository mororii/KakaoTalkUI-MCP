"""개발용: 사용자가 다른 프로그램을 쓰는 중인 상황을 흉내 낸다(마우스를 1픽셀 움직였다 되돌림).

그 뒤 방을 열어, 여는 동안 카카오톡이 앞에 나왔는지와 방 내용이 읽히는지를 본다. 개수와 참/거짓만 출력한다.
사용: python dev/open_locked.py [wake]
"""
import ctypes
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src'))
from kakao_mcp import qt_controller as qt  # noqa: E402
from kakao_mcp.qt_bridge import bridge  # noqa: E402

name = (ROOT / 'dev/private/self_room.txt').read_text(encoding='utf-8').strip()


def fg():
    return subprocess.run([sys.executable, str(ROOT / 'dev/fg2.py')], capture_output=True, text=True).stdout.strip()


def jiggle():
    ctypes.windll.user32.mouse_event(0x0001, 1, 0, 0, 0)
    ctypes.windll.user32.mouse_event(0x0001, -1, 0, 0, 0)


if qt.find_chat_window(name):
    qt.close_chat_window(name)
    time.sleep(0.5)
qt.call('health')
if 'away' in sys.argv:
    subprocess.run([sys.executable, str(ROOT / 'dev/fg2.py'), '--away'], capture_output=True, text=True)
print('before:', fg())
jiggle()
started = time.perf_counter()
data = qt.call('open', room=name)
print('open ms', round((time.perf_counter() - started) * 1000))
rows = data.get('trace', [])
for row in rows[:2] + rows[-2:]:
    print(' ', row)
print('trace rows', len(rows))
for wait in (0, 1.0):
    time.sleep(wait)
    print('read after', wait, ':', len(qt.call('read', room=name)['messages']))
print('after:', fg())
bridge.close()
