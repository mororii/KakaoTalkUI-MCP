"""개발용: 지금 앞에 있는 창을 그대로 두고 방을 열어, 여는 동안의 상태 기록을 본다. 개수와 참/거짓만 출력한다."""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src'))
from kakao_mcp import qt_controller as qt  # noqa: E402
from kakao_mcp.qt_bridge import bridge  # noqa: E402

name = (ROOT / 'dev/private/self_room.txt').read_text(encoding='utf-8').strip()
if qt.find_chat_window(name):
    qt.close_chat_window(name)
    time.sleep(0.5)
qt.call('health')
started = time.perf_counter()
data = qt.call('open', room=name)
print('open ms', round((time.perf_counter() - started) * 1000))
for row in data.get('trace', []):
    print(' ', row)
for wait in (0, 0.6, 1.2):
    time.sleep(wait)
    print('read after', wait, ':', len(qt.call('read', room=name)['messages']))
bridge.close()
