"""Close, search and open the self chat N times in one process and print only what fails (names masked)."""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from kakao_mcp import server  # noqa: E402

SELF = (ROOT / 'dev/private/self_room.txt').read_text(encoding='utf-8').strip()
rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 20
pause = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
failed = 0
times = []
for index in range(rounds):
    for name, call in (('close', lambda: server.kakao_close_room(SELF)), ('search', lambda: server.kakao_search(SELF)),
                       ('open', lambda: server.kakao_open_room(SELF))):
        started = time.perf_counter()
        try:
            result = call()
            problem = result.get('error') if isinstance(result, dict) else None
            if name == 'search' and not problem and not result.get('results'):
                problem = 'search found nothing'
        except Exception as error:  # the tool wrapper is bypassed here, so errors arrive as exceptions
            problem = f'{type(error).__name__}: {getattr(error, "code", "")} {error}'
        seconds = time.perf_counter() - started
        if name == 'open':
            times.append(seconds)
        if problem:
            failed += 1
            print(f'round {index + 1} {name} {seconds:.2f}s FAIL {str(problem).replace(SELF, "<SELF>")[:300]}')
        if pause:
            time.sleep(pause)
times.sort()
print(f'rounds {rounds}, failures {failed}, open median {times[len(times) // 2]:.2f}s max {times[-1]:.2f}s')
