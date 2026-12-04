"""개발용: 다른 프로그램이 앞에 있을 때 방을 연 뒤, 방 내용이 언제부터 읽히는지 시간표로 본다. 개수만 출력한다."""
import subprocess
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
print(subprocess.run([sys.executable, str(ROOT / 'dev/fg2.py'), '--away'], capture_output=True, text=True).stdout.strip())
started = time.perf_counter()
qt.call('open', room=name)
opened = time.perf_counter()
print('open ms', round((opened - started) * 1000))
line = []
while time.perf_counter() - opened < 4:
    count = len(qt.call('read', room=name)['messages'])
    line.append(f"{round((time.perf_counter() - opened) * 1000)}:{count}")
    time.sleep(0.08)
print(' '.join(line))
print(subprocess.run([sys.executable, str(ROOT / 'dev/fg2.py')], capture_output=True, text=True).stdout.strip())
bridge.close()
