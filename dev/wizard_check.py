"""Run a TRIAL installer the way a person does - wizard pages, not /VERYSILENT - and check what it shows.

    python dev/wizard_check.py --setup build/trial/<name>/KakaoTalkUI-MCP-Trial-<name>.exe --root <new folder>

Everything runs on a private desktop, so no window appears on the screen in use. A helper process on that
desktop presses the wizard's buttons with window messages, records the text of every page and saves a picture
of each. Then the Start menu command "연결 상태 보기" is run there and its message box is read, and the trial is
uninstalled. The AI tool settings are the made-up files of dev/install_check.py; the real ones are only
fingerprinted. Results: <root>/wizard-check.json, pictures in <root>/wizard and <root>/box.
"""
import argparse
import ctypes
import json
import os
import struct
import subprocess
import sys
import time
import zlib
from ctypes import wintypes
from pathlib import Path

import win32api
import win32con
import win32event
import win32gui
import win32process
import win32service
import win32ui

ROOT = Path(__file__).resolve().parent.parent
FORWARD = ('다음', '설치', '마침')
PAGES = ['대상 위치 선택', '추가 작업 선택', '설치 준비 완료', 'AI 도구 연결 결과', '설치 마법사 완료']
TOOLS = ['Herdoca', 'Hermes', 'Claude Code', 'Claude Desktop', 'Codex']
user32 = ctypes.WinDLL('user32', use_last_error=True)
user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, ctypes.c_void_p, wintypes.UINT,
                                       wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]


# ---- the helper: runs on the private desktop ----

def ask(hwnd, message, wparam=0, lparam=None):
    answer = ctypes.c_size_t()
    done = user32.SendMessageTimeoutW(hwnd, message, wparam, lparam, 0x0002, 3000, ctypes.byref(answer))
    return answer.value if done else None


def text_of(hwnd):
    length = ask(hwnd, win32con.WM_GETTEXTLENGTH)
    if not length:
        return ''
    buffer = ctypes.create_unicode_buffer(length + 1)
    ask(hwnd, win32con.WM_GETTEXT, length + 1, ctypes.cast(buffer, ctypes.c_void_p))
    return buffer.value


def controls(hwnd):
    found = []

    def each(child, _):
        if win32gui.IsWindowVisible(child):
            found.append({'hwnd': child, 'class': win32gui.GetClassName(child), 'text': text_of(child),
                          'enabled': bool(win32gui.IsWindowEnabled(child))})
        return True

    try:
        win32gui.EnumChildWindows(hwnd, each, None)
    except win32gui.error:
        pass
    return found


def windows():
    found = []

    def each(hwnd, _):
        if win32gui.IsWindowVisible(hwnd):
            found.append((hwnd, win32gui.GetClassName(hwnd), win32gui.GetWindowText(hwnd)))
        return True

    try:
        win32gui.EnumWindows(each, None)
    except win32gui.error:  # a desktop with no window yet
        pass
    return found


def picture(hwnd, path):
    """Save what the window draws as a PNG (PrintWindow: the desktop it is on is never shown)."""
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    width, height = right - left, bottom - top
    if width <= 0 or height <= 0:
        return False
    window_dc = win32gui.GetWindowDC(hwnd)
    source = win32ui.CreateDCFromHandle(window_dc)
    memory = source.CreateCompatibleDC()
    bitmap = win32ui.CreateBitmap()
    bitmap.CreateCompatibleBitmap(source, width, height)
    memory.SelectObject(bitmap)
    drawn = user32.PrintWindow(hwnd, memory.GetSafeHdc(), 2)
    bits = bitmap.GetBitmapBits(True)
    win32gui.DeleteObject(bitmap.GetHandle())
    memory.DeleteDC()
    source.DeleteDC()
    win32gui.ReleaseDC(hwnd, window_dc)
    if len(bits) != width * height * 4:
        return False
    rgb = bytearray(width * height * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = bits[2::4], bits[1::4], bits[0::4]
    rows = b''.join(b'\x00' + bytes(rgb[y * width * 3:(y + 1) * width * 3]) for y in range(height))

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))

    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
                     + chunk(b'IDAT', zlib.compress(rows, 6)) + chunk(b'IEND', b''))
    return bool(drawn)


def box_facts(hwnd, title, parts):
    return {'title': title, 'text': [part['text'] for part in parts if part['class'] == 'Static' and part['text']],
            'buttons': [part['text'] for part in parts if part['class'] == 'Button']}


def press_first_button(dialog, parts):
    buttons = [part for part in parts if part['class'] == 'Button']
    if buttons:
        win32gui.PostMessage(dialog, win32con.WM_COMMAND, win32gui.GetDlgCtrlID(buttons[0]['hwnd']), buttons[0]['hwnd'])


SETTINGS = ('카카오톡 Workspace 설정', 'KakaoTalk Workspace settings')


def drive_wizard(out, record):
    record.update(pages=[], dialogs=[], closed=False, settings_window=None)
    started = time.monotonic()
    seen, last, pressed, tries = False, None, 0.0, 0
    while time.monotonic() - started < 360:
        tops = windows()
        for hwnd, kind, title in tops:
            if kind == '#32770' and title in SETTINGS:  # what [마침] opens when the Workspace is on: looked at below
                continue
            if kind == '#32770':  # a message box: the wizard should show none
                parts = controls(hwnd)
                record['dialogs'].append(box_facts(hwnd, title, parts))
                picture(hwnd, out / f"dialog-{len(record['dialogs'])}.png")
                press_first_button(hwnd, parts)
                time.sleep(1)
        wizard = [hwnd for hwnd, kind, _ in tops if kind == 'TWizardForm']
        if not wizard:
            if seen:
                record['closed'] = True
                break
            time.sleep(0.3)
            continue
        seen = True
        parts = controls(wizard[0])
        key = tuple(part['hwnd'] for part in parts if part['class'] == 'TNewNotebookPage')
        if key and key != last:
            time.sleep(0.5)  # let the page fill in
            parts = controls(wizard[0])
            if tuple(part['hwnd'] for part in parts if part['class'] == 'TNewNotebookPage') != key:
                continue
            name = f"page-{len(record['pages']) + 1}.png"
            forward = [part for part in parts if part['class'] == 'TNewButton' and part['text'].startswith(FORWARD)]
            record['pages'].append({
                'at': round(time.monotonic() - started, 1),
                'statics': [part['text'] for part in parts if part['class'] == 'TNewStaticText' and part['text'].strip()],
                'memos': [part['text'] for part in parts if part['class'] in ('TRichEditViewer', 'TNewMemo')],
                'memo_top_line': [ask(part['hwnd'], 0x00CE) for part in parts if part['class'] == 'TRichEditViewer'],
                'forward': forward[0]['text'] if forward else None,
                'picture': name if picture(wizard[0], out / name) else None})
            (out / 'wizard.json').write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding='utf-8')
            last, pressed, tries = key, 0.0, 0
        forward = [part for part in parts if part['class'] == 'TNewButton' and part['enabled'] and part['text'].startswith(FORWARD)]
        if forward and time.monotonic() - pressed > 4:
            button = forward[0]['hwnd']
            if tries % 2 == 0:
                win32gui.PostMessage(button, win32con.BM_CLICK, 0, 0)
            else:  # the same press as its parent hears it
                win32gui.PostMessage(win32gui.GetParent(button), win32con.WM_COMMAND, win32gui.GetDlgCtrlID(button), button)
            pressed, tries = time.monotonic(), tries + 1
        time.sleep(0.25)
    record['seconds'] = round(time.monotonic() - started, 1)
    # With the Workspace on, [마침] opens its settings window (for the lock code). It is noted and closed, unsaved.
    deadline = time.monotonic() + 12
    while record['closed'] and not record['settings_window'] and time.monotonic() < deadline:
        for hwnd, kind, title in windows():
            if kind == '#32770' and title in SETTINGS:
                record['settings_window'] = title
                picture(hwnd, out / 'settings.png')
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
        time.sleep(0.3)


def drive_box(out, record):
    record.update(title=None)
    started = time.monotonic()
    while time.monotonic() - started < 45:
        for hwnd, kind, title in windows():
            if kind == '#32770' and title.startswith('KakaoTalkUI MCP'):
                parts = controls(hwnd)
                record.update(box_facts(hwnd, title, parts), picture=picture(hwnd, out / 'box.png'))
                press_first_button(hwnd, parts)
                return
        time.sleep(0.3)


def drive(mode, out):
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        pass
    out.mkdir(parents=True, exist_ok=True)
    desktop = win32service.GetThreadDesktop(win32api.GetCurrentThreadId())
    record = {'desktop': win32service.GetUserObjectInformation(desktop, win32con.UOI_NAME)}
    try:
        (drive_wizard if mode == 'wizard' else drive_box)(out, record)
    finally:
        (out / f'{mode}.json').write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding='utf-8')
    return 0


# ---- the check: runs where it was started and puts everything else on the private desktop ----

def start(command, desktop, env, folder=None):
    startup = win32process.STARTUPINFO()
    startup.lpDesktop = 'winsta0\\' + desktop
    line = subprocess.list2cmdline([str(part) for part in command])
    process, thread, pid, _ = win32process.CreateProcess(None, line, None, None, False,
                                                         win32process.CREATE_UNICODE_ENVIRONMENT, env, folder, startup)
    thread.Close()
    return process, pid


def finished(process, seconds):
    if win32event.WaitForSingleObject(process, int(seconds * 1000)) != win32event.WAIT_OBJECT_0:
        return None
    return win32process.GetExitCodeProcess(process)


def lines_of(text):
    return [line.rstrip() for line in text.replace('\r\n', '\n').replace('\r', '\n').split('\n') if line.strip()]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--setup', type=Path)
    parser.add_argument('--root', type=Path)
    parser.add_argument('--drive', choices=['wizard', 'box'])
    parser.add_argument('--out', type=Path)
    options = parser.parse_args()
    if options.drive:
        return drive(options.drive, options.out)
    sys.path.insert(0, str(ROOT / 'dev'))
    import install_check as ic
    setup, root = options.setup.resolve(), options.root.resolve()
    if 'Trial' not in setup.name:
        raise SystemExit('only a trial installer is run here (tools/build_installer.py --trial NAME)')
    if root.exists():
        raise SystemExit(f'{root} already exists: choose a new folder')
    display = 'KakaoTalkUI MCP 시험 ' + setup.stem.split('Trial-', 1)[1]
    if ic.uninstall_entries(display):
        raise SystemExit('this trial is already installed: build a new one')
    app, iso = root / 'app', root / 'iso'
    for name, text in ic.SEEDS.items():
        (iso / name).parent.mkdir(parents=True, exist_ok=True)
        (iso / name).write_bytes(text.encode('utf-8'))
    (root / 'tmp').mkdir()
    env = dict(os.environ, HERMES_HOME=str(iso / 'hermes'), CLAUDE_CONFIG_DIR=str(iso / 'claude'),
               CODEX_HOME=str(iso / 'codex'), KAKAO_MCP_HERDOCA_HOME=str(iso / 'herdoca'),
               APPDATA=str(iso / 'roaming'), TEMP=str(root / 'tmp'), TMP=str(root / 'tmp'))
    env.pop('PYTHONPATH', None)
    report, failures = {'setup': setup.name, 'setup_sha256': ic.sha256(setup), 'checks': []}, 0

    def check(ok, text, **facts):
        nonlocal failures
        failures += not ok
        report['checks'].append({'ok': bool(ok), 'check': text, **facts})
        shown = json.dumps(facts, ensure_ascii=False, default=str)[:330] if facts else ''
        print(f"{'ok  ' if ok else 'FAIL'} {text} {shown}")

    def helper(mode):
        folder = root / mode
        driver, _ = start([sys.executable, '-X', 'utf8', Path(__file__).resolve(), '--drive', mode, '--out', folder], name, env)
        return driver, folder / f'{mode}.json'

    def read(path):
        return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}

    def screen_set():
        """What this PC's settings window says about the Workspace: 'hidden', 'normal' or None (never chosen)."""
        try:
            kept = json.loads((Path(os.environ['LOCALAPPDATA']) / 'KakaoTalkUI-MCP' / 'settings.json').read_text(encoding='utf-8'))
            return kept.get('screen') if kept.get('screen') in ('hidden', 'normal') else None
        except (OSError, ValueError):
            return None

    real_before = {tool: ic.fingerprint(path) for tool, path in ic.real_settings().items()}
    screen_before = screen_set()
    name = f'kui-wizard-{os.getpid()}'
    desktop = win32service.CreateDesktop(name, 0, win32con.MAXIMUM_ALLOWED, None)
    try:
        # 1. the wizard, pressed through from the first page to [마침]
        wizard, wizard_pid = start([setup, '/SP-', '/NORESTART', f'/DIR={app}', f"/LOG={root / 'wizard.log'}"], name, env)
        driver, result = helper('wizard')
        time.sleep(4)
        on_screen = [title for _, kind, title in windows() if kind == 'TWizardForm']
        finished(driver, 420)
        code = finished(wizard, 60)
        if code is None:  # stop this check's own setup: it is still waiting on a page
            subprocess.run(['taskkill', '/PID', str(wizard_pid), '/T', '/F'], capture_output=True)
        seen = read(result)
        pages = seen.get('pages', [])
        check(seen.get('desktop') == name and pages and not on_screen,
              'wizard: ran on its own desktop and showed nothing on the screen in use', pages=len(pages), on_screen=len(on_screen))
        order = [next((index for index, page in enumerate(pages) if any(title in text for text in page['statics'])), None)
                 for title in PAGES]
        check(None not in order and order == sorted(order), 'wizard: the pages came in order, with the connection result before the last',
              wanted=PAGES, found_at=order, forward=[page['forward'] for page in pages])
        result_page = pages[order[3]] if order[3] is not None else {}
        shown = lines_of(result_page['memos'][0]) if result_page.get('memos') else []
        written = lines_of((app / '연결결과.txt').read_text(encoding='utf-8-sig')) if (app / '연결결과.txt').is_file() else []
        check(shown and shown == written and all(any(line.startswith(f'[연결됨] {tool}') for line in shown) for tool in TOOLS)
              and result_page.get('memo_top_line') == [0],
              'wizard: the result page shows the connection report from its first line, all five tools connected',
              lines=len(shown), same_as_the_report_file=shown == written, top_line=result_page.get('memo_top_line'),
              marks=[line.split(' - ')[0] for line in shown if line.startswith('[')])
        check(not seen.get('dialogs'), 'wizard: no error or question box appeared', boxes=seen.get('dialogs'))
        log = (root / 'wizard.log').read_text(encoding='utf-8-sig', errors='replace') if (root / 'wizard.log').is_file() else ''
        # The tasks page shows what this PC's settings say (the Workspace on where nothing was chosen), and that
        # is what setup writes. With it on, [마침] also opens the settings window.
        wrote = 'hidden' if '--workspace use hidden' in log else 'normal' if '--workspace use normal' in log else None
        entries = log.count('-- Run entry --')
        check(seen.get('closed') and code == 0 and 'ShellExec' not in log and wrote == (screen_before or 'hidden')
              and entries == (4 if wrote == 'hidden' else 3) and bool(seen.get('settings_window')) == (wrote == 'hidden'),
              'wizard: [마침] closed it, setup ended with 0 and started the connecting step, the Workspace choice its page showed, '
              'the look for hidden KakaoTalk and, with the Workspace on, its settings window',
              exit=code, run_entries=entries, wrote=wrote, set_before=screen_before, settings_window=bool(seen.get('settings_window')),
              seconds=seen.get('seconds'))
        files = ic.compare_payload(app) if app.is_dir() else {'missing_count': -1, 'different_count': -1}
        # Windows puts the group in the real Start menu whatever APPDATA says; the trial has its own group name
        groups = [Path(os.environ['APPDATA']) / 'Microsoft/Windows/Start Menu/Programs' / display,
                  iso / 'roaming' / 'Microsoft/Windows/Start Menu/Programs' / display]
        group = next((folder for folder in groups if folder.is_dir()), None)
        links = ic.shortcuts(group) if group else {}
        guide = links.get('사용 안내') or {}
        check(not files['missing_count'] and not files['different_count'] and len(links) == 7
              and guide.get('target', '').lower().endswith('pythonw.exe') and '--guide' in guide.get('arguments', ''),
              'wizard: every file is installed and the Start menu guide entry starts the program', shortcuts=sorted(links),
              guide=guide.get('arguments'), missing=files['missing_count'], different=files['different_count'])

        # 2. the Start menu command "연결 상태 보기": its result is a message box, not a .txt file
        box, box_pid = start([app / 'python' / 'pythonw.exe', '-m', 'kakao_mcp', '--clients', '--report', app / '연결결과.txt',
                              '--show'], name, env, str(app))
        driver, result = helper('box')
        finished(driver, 90)
        code = finished(box, 30)
        if code is None:
            subprocess.run(['taskkill', '/PID', str(box_pid), '/T', '/F'], capture_output=True)
        seen = read(result)
        text = lines_of('\n'.join(seen.get('text', [])))
        check(seen.get('title') == 'KakaoTalkUI MCP - 연결 상태' and code == 0
              and all(any(line.startswith(f'[연결됨] {tool}') for line in text) for tool in TOOLS),
              '연결 상태 보기: the result came up in a message box and [확인] ended the program with 0',
              title=seen.get('title'), buttons=seen.get('buttons'), exit=code, marks=[line.split(' - ')[0] for line in text if line.startswith('[')])

        # 3. uninstall
        removers = sorted(app.glob('unins*.exe'))
        code = None
        if removers:
            remover, _ = start([removers[0], *ic.SILENT, f"/LOG={root / 'uninstall.log'}"], name, env)
            code = finished(remover, 300)
        deadline = time.time() + 40
        while time.time() < deadline and (app.exists() or ic.uninstall_entries(display)):
            time.sleep(1)
        same = {name_: (iso / name_).read_bytes() == text_.encode('utf-8') for name_, text_ in ic.SEEDS.items()}
        check(code == 0 and not app.exists() and not ic.uninstall_entries(display) and not any(folder.exists() for folder in groups)
              and all(same.values()),
              'uninstall: program, Start menu and list entry are gone and every settings file is as it was',
              exit=code, settings_same=list(same.values()))
    finally:
        desktop.CloseDesktop()
    real_after = {tool: ic.fingerprint(path) for tool, path in ic.real_settings().items()}
    check(all((real_before[tool] or {}).get('sha256') == (after or {}).get('sha256') for tool, after in real_after.items())
          and screen_set() == (screen_before or 'hidden'),
          "this PC's real settings files did not change, and its Workspace setting is what it was (on, where nothing was chosen)",
          workspace_setting=screen_set())
    report['failures'] = failures
    (root / 'wizard-check.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf-8')
    print(f"checks {len(report['checks'])}, failures {failures}")
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())
