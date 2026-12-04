"""개발용: 다른 프로그램이 앞에 있을 때 방을 열고, 방 내용이 읽히는지와 맨 앞 창을 확인한다. 이름·본문은 출력하지 않는다.

사용: python dev/open_bg.py [giveback|keep]
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src'))
from kakao_mcp import qt_controller as qt  # noqa: E402
from kakao_mcp.qt_bridge import bridge  # noqa: E402

mode = sys.argv[1] if len(sys.argv) > 1 else 'giveback'
name = (ROOT / 'dev/private/self_room.txt').read_text(encoding='utf-8').strip()


def fg():
    return subprocess.run([sys.executable, str(ROOT / 'dev/fg2.py')], capture_output=True, text=True).stdout.strip()


if qt.find_chat_window(name):
    qt.close_chat_window(name)
    time.sleep(0.5)
print(subprocess.run([sys.executable, str(ROOT / 'dev/fg2.py'), '--away'], capture_output=True, text=True).stdout.strip())
started = time.perf_counter()
qt.call('open', room=name, **({'focus': True} if mode == 'keep' else {}))
print('open ms', round((time.perf_counter() - started) * 1000), '|', fg())
for wait in (0, 0.5, 1.5):
    time.sleep(wait)
    data = qt.call('read', room=name)
    print('after', wait, 's: messages', len(data['messages']), '|', fg())
if mode == 'keep':
    print(subprocess.run([sys.executable, str(ROOT / 'dev/fg2.py'), '--away'], capture_output=True, text=True).stdout.strip())
    for wait in (0, 1.0):
        time.sleep(wait)
        data = qt.call('read', room=name)
        print('moved away, after', wait, 's: messages', len(data['messages']), '|', fg())
bridge.close()
