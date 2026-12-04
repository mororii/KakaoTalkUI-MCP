"""dev: run the worker's save walk on a room and print a summary with names hidden.

    python dev/save_check.py @WORK <output folder> photo,bundle [date] [limit] [skip] [budget_sec]
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'dev'))
import rooms  # noqa: E402
from kakao_mcp import delivery, qt_controller  # noqa: E402
from kakao_mcp.qt_bridge import bridge  # noqa: E402

room = rooms.substitute(sys.argv[1])
output = sys.argv[2]
kinds = sys.argv[3].split(',')
date = sys.argv[4] if len(sys.argv) > 4 and sys.argv[4] != '-' else None
limit = int(sys.argv[5]) if len(sys.argv) > 5 else 0
skip = int(sys.argv[6]) if len(sys.argv) > 6 else 0
budget = int(sys.argv[7]) if len(sys.argv) > 7 else 90
started = time.perf_counter()
try:
    delivery.resolve(room)
    data = qt_controller.save_media(room, output, kinds, limit=limit, date=date, skip=skip, budget_sec=budget)
except Exception as error:
    data = {'error': rooms.mask(str(error)), 'code': getattr(error, 'code', None)}
finally:
    bridge.close()
(ROOT / 'dev/private/save-check.json').write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
senders = {}
for post in data.get('posts', []):
    who = senders.setdefault(post.get('sender'), f's{len(senders)}')
    files = post.get('files') or []
    sizes = sum(Path(f).stat().st_size for f in files if Path(f).is_file())
    names = sorted({Path(f).suffix.lower() for f in files})
    print(post.get('status'), post.get('kind'), post.get('date'), post.get('time'), who, 'count', post.get('count'),
          'files', len(files), f'{sizes / 1e6:.1f}MB', names, rooms.mask(post.get('error') or ''), post.get('where') or '')
print({k: v for k, v in data.items() if k != 'posts'}, f'wall {time.perf_counter() - started:.1f}s')
