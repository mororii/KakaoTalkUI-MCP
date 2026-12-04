"""Walk the whole chat (or friend) list several times and compare the runs. Prints counts only."""
import collections
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from kakao_mcp import qt_controller as qt, server  # noqa: E402

kind = sys.argv[1] if len(sys.argv) > 1 else 'chats'
runs = int(sys.argv[2]) if len(sys.argv) > 2 else 2


def keys(data):
    if kind == 'chats':
        labels = server._with_moved_rooms(data.get('chats', []), data.get('head', []))
        rows = [server._chat_row(label) for label in labels]
        return [(row.get('kind'), row['title'], row.get('member_count')) for row in rows]
    return [(entry.get('kind'), entry.get('section'), entry.get('name')) for entry in data.get('friends', [])]


seen = []
for index in range(runs):
    started = time.time()
    with qt.operation():
        data = qt.list_chats(True) if kind == 'chats' else qt.list_friends()
    rows = keys(data)
    seen.append(collections.Counter(rows))
    walked = len(data.get('chats', data.get('friends', [])))
    print(f'run{index + 1}: rows {len(rows)} (walked {walked}) unique {len(set(rows))} complete {data.get("complete")} '
          f'pages {data.get("pages")} returns {data.get("returns")} walk {data.get("elapsed_ms")}ms total {time.time() - started:.1f}s')
    (ROOT / 'dev/private' / f'walk-{kind}-{index + 1}.json').write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
for index in range(1, runs):
    a, b = seen[index - 1], seen[index]
    print(f'run{index} vs run{index + 1}: only in first {sum((a - b).values())}, only in second {sum((b - a).values())}')
