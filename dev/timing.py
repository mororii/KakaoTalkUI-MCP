"""개발용: 작업기(PowerShell) 처음 켜지는 시간과 그 뒤 왕복 시간을 잰다. 이름·본문은 출력하지 않는다."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
from kakao_mcp import qt_controller as qt
from kakao_mcp.qt_bridge import bridge

t = time.perf_counter()
qt.call('health')
print('cold health ms', round((time.perf_counter() - t) * 1000))
for action in ('health', 'rooms', 'rooms'):
    t = time.perf_counter()
    qt.call(action)
    print('warm', action, 'ms', round((time.perf_counter() - t) * 1000))
t = time.perf_counter()
qt._qt_windows()
print('window scan ms', round((time.perf_counter() - t) * 1000))
bridge.close()
