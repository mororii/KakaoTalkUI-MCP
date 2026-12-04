"""dev: save one day's photos in several short calls (skip_posts) and check nothing is lost or doubled."""
import sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src')); sys.path.insert(0, str(ROOT / 'dev'))
import rooms
from kakao_mcp import server
from kakao_mcp.qt_bridge import bridge
room = rooms.substitute(sys.argv[1]); day = sys.argv[2]; out = sys.argv[3]; limit = int(sys.argv[4])
skip, total, posts, calls = 0, 0, 0, 0
while True:
    started = time.perf_counter()
    try:
        result = server.kakao_download_images(room, out, date=day, skip_posts=skip, time_limit_sec=limit)
    except Exception as error:
        print('error', rooms.mask(str(error))); break
    calls += 1; total += len(result.get('images', [])); posts += len(result.get('posts', []))
    print(f"call {calls}: skip {skip} -> saved {len(result.get('images', []))} photos / {len(result.get('posts', []))} messages, "
          f"complete {result.get('complete')}, next {result.get('next_skip_posts')}, stopped {result.get('stopped')}, {time.perf_counter() - started:.1f}s")
    if result.get('complete') or calls >= 12 or 'next_skip_posts' not in result:
        break
    skip = result['next_skip_posts']
bridge.close()
files = [p for p in Path(out).rglob('*') if p.is_file()]
print('total photos', total, 'messages', posts, 'files on disk', len(files), 'leftover incoming', len(list(Path(out).glob('.incoming-*'))))
