"""Run tool calls (through watch.py) while typist.py keeps typing, and say how many key presses went astray.

    python.exe -B dev/focus/typed_run.py <result folder> [--old] '<calls json>'

Does nothing unless the PC has been left alone for a minute: the stand-in takes the keyboard for the run.
With '[]' as the calls only the typist runs for a few seconds (what a quiet PC looks like).
"""
import ctypes
import json
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

HERE = Path(__file__).resolve().parent


class LastInput(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.UINT), ('dwTime', wintypes.DWORD)]


MARK = HERE.parent / 'private' / 'typist-last-press.txt'   # tick of the stand-in's own last key press


def last_input_tick():
    info = LastInput(cbSize=ctypes.sizeof(LastInput))
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))
    return info.dwTime


def idle_seconds():
    """Seconds since a person last used the PC; the stand-in's own presses from an earlier run do not count."""
    tick = last_input_tick()
    if MARK.exists() and -1000 < tick - int(MARK.read_text()) <= 100:
        return 3600
    return ((ctypes.windll.kernel32.GetTickCount() - tick) & 0xFFFFFFFF) // 1000


def main():
    folder, rest = Path(sys.argv[1]), sys.argv[2:]
    folder.mkdir(parents=True, exist_ok=True)
    for name in ('stop', 'ready.json', 'typist.json'):
        (folder / name).unlink(missing_ok=True)
    idle = idle_seconds()
    if idle < 60:
        raise SystemExit(f'someone used this PC {idle}s ago; not taking the keyboard')
    typist = subprocess.Popen([sys.executable, '-X', 'utf8', '-B', str(HERE / 'typist.py'), str(folder), '180'])
    try:
        deadline = time.monotonic() + 10
        while not (folder / 'ready.json').exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        time.sleep(1.0)
        if json.loads(rest[-1]):
            subprocess.run([sys.executable, '-X', 'utf8', '-B', str(HERE / 'watch.py'), *rest], check=False)
        else:
            time.sleep(4)
        time.sleep(0.5)
    finally:
        (folder / 'stop').write_text('')
        typist.wait(timeout=20)
    result = json.loads((folder / 'typist.json').read_text(encoding='utf-8'))
    MARK.write_text(str(result.pop('last_press_tick')))
    astray = {}
    for press in result.pop('lost_presses'):
        key = ('typist in front: ' if press['front_was_typist'] else '') + press['front_class']
        astray[key] = astray.get(key, 0) + 1
    print('typing:', json.dumps(result, ensure_ascii=False), '| astray by window in front:', json.dumps(astray, ensure_ascii=False))


if __name__ == '__main__':
    main()
