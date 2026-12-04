"""Which chat rooms are open now, by alias (names are never printed).

    python dev/open_rooms.py                 list: one line per open room, "<ALIAS>" or "<no alias>"
    python dev/open_rooms.py --alias OPEN    when exactly one room is open, remember it as "@OPEN"
                                             in dev/private/rooms.json (an alias it already has is kept too)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'dev'))
from kakao_mcp import qt_controller  # noqa: E402
import rooms  # noqa: E402


def main():
    names = rooms.aliases()
    by_title = {}
    for alias, title in names.items():
        by_title.setdefault(title, []).append(alias)
    titles = [room['title'] for room in qt_controller.list_chat_windows()]
    print('open rooms', len(titles))
    for title in titles:
        known = by_title.get(title)
        print(' ', ' '.join(f'<{alias}>' for alias in known) if known else '<no alias>', '| title length', len(title))
    if '--alias' in sys.argv:
        alias = sys.argv[sys.argv.index('--alias') + 1]
        if len(titles) != 1:
            print(f'not saved: {len(titles)} rooms are open, expected one')
            return 1
        path = rooms.PRIVATE / 'rooms.json'
        saved = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
        saved[alias] = titles[0]
        path.write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding='utf-8')
        print(f'saved as @{alias}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
