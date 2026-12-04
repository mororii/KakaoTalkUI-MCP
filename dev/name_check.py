"""Before publishing: do the files git would take hold a real room or person name, or the Windows user name?

    python dev/name_check.py            (changed and new files)
    python dev/name_check.py --all      (every tracked file as well)

The names come from dev/private (never printed); only file names and counts are shown.
"""
import getpass
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def names():
    found = set()

    def walk(value):
        if isinstance(value, str):
            if len(value.strip()) >= 2 and not value.startswith('@'):
                found.add(value.strip())
        elif isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    rooms = ROOT / 'dev/private/rooms.json'
    if rooms.is_file():
        walk(json.loads(rooms.read_text(encoding='utf-8')))
    own = ROOT / 'dev/private/self_room.txt'
    if own.is_file():
        found.add(own.read_text(encoding='utf-8').strip())
    found.add(getpass.getuser())
    return {name for name in found if name}


def files(everything):
    listing = ['git', '-c', 'core.quotepath=off', 'ls-files', '-z', '-m', '-o', '--exclude-standard']
    if everything:
        listing.append('-c')
    out = subprocess.run(listing, cwd=ROOT, capture_output=True, check=True).stdout.decode('utf-8')
    return sorted({name for name in out.split('\0') if name and not name.startswith(('dev/private/', 'dist/', 'build/'))})


def main():
    words, hits, checked = names(), 0, 0
    for name in files('--all' in sys.argv):
        path = ROOT / name
        if not path.is_file():
            continue
        checked += 1
        text = path.read_text(encoding='utf-8', errors='replace')
        count = sum(word in text for word in words)
        if count:
            hits += count
            print(f'HIT {name}: {count} name(s)')
    print(f'files checked {checked} | names known {len(words)} | hits {hits}')
    return 1 if hits else 0


if __name__ == '__main__':
    sys.exit(main())
