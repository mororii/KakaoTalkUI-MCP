"""Install, connect, upgrade and uninstall a TRIAL installer for real, away from this PC's own settings.

    python dev/install_check.py --setup build/trial/<name>/KakaoTalkUI-MCP-Trial-<name>.exe --root <new folder>

The AI tool settings the installer connects to are made-up files under --root (HERMES_HOME, CLAUDE_CONFIG_DIR,
CODEX_HOME, KAKAO_MCP_HERDOCA_HOME and APPDATA point there). The real settings files are only fingerprinted
before and after (size, time, SHA-256: never read out). Only a trial installer is accepted: it has its own
identity, folder and Start menu group, so a real install on this PC is not touched.
Writes <root>/install-check.json and prints one line per check.
"""
import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import sys
import time
import winreg
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
PAYLOAD = ROOT / 'dist' / 'KakaoTalkUI-MCP'
SILENT = ['/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/SP-']
SEEDS = {
    'hermes/config.yaml': '# 시험용 설정\nmodel: test-model\nmcp_servers:\n  other:\n    command: C:\\tools\\other.exe\n'
                          '    args:\n    - --flag\ntoolsets:\n- web\n',
    'herdoca/config.yaml': '# 시험용 Herdoca 설정\nmodel: test-model\ndisplay:\n  language: ko\n',
    'claude/.claude.json': '{\n  "numStartups": 3,\n  "mcpServers": {\n    "other": {\n      "command": "C:\\\\tools\\\\other.exe",\n'
                           '      "args": []\n    }\n  },\n  "theme": "dark"\n}\n',
    'roaming/Claude/claude_desktop_config.json': '{\n  "globalShortcut": ""\n}\n',
    'codex/config.toml': 'model = "test-model"\n\n[mcp_servers.other]\ncommand = "C:\\\\tools\\\\other.exe"\nargs = ["--flag"]\n',
}
TOOLS = ['herdoca', 'hermes', 'claude-code', 'claude-desktop', 'codex']


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fingerprint(path):
    path = Path(path)
    if not path.is_file():
        return None
    data = path.read_bytes()
    return {'bytes': len(data), 'mtime': path.stat().st_mtime_ns, 'sha256': hashlib.sha256(data).hexdigest(),
            'names_trial': b'KakaoTalkUI-MCP-trial' in data or b'kakao-inst' in data}


def real_settings():
    home, local, roaming = Path.home(), Path(os.environ['LOCALAPPDATA']), Path(os.environ['APPDATA'])
    return {'hermes': Path(os.environ.get('HERMES_HOME') or local / 'hermes') / 'config.yaml',
            'claude-code': home / '.claude.json', 'codex': home / '.codex' / 'config.toml',
            'claude-desktop': roaming / 'Claude' / 'claude_desktop_config.json',
            'herdoca': Path('D:/Herdoca/data/config.yaml'), 'herdoca-old': local / 'Herdoca' / 'home' / 'config.yaml'}


def uninstall_entries(display):
    found = []
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Uninstall') as root:
        for index in range(winreg.QueryInfoKey(root)[0]):
            name = winreg.EnumKey(root, index)
            try:
                with winreg.OpenKey(root, name) as key:
                    if str(winreg.QueryValueEx(key, 'DisplayName')[0]).startswith(display):
                        found.append(name)
            except OSError:
                pass
    return found


def shortcuts(folder):
    rows = {}
    if not folder.is_dir():
        return rows
    try:
        from win32com.client import Dispatch
        shell = Dispatch('WScript.Shell')
    except Exception:  # no pywin32 here: names only
        return {path.stem: None for path in folder.glob('*.lnk')}
    for path in sorted(folder.glob('*.lnk')):
        link = shell.CreateShortcut(str(path))
        rows[path.stem] = {'target': link.TargetPath, 'arguments': link.Arguments, 'folder': link.WorkingDirectory}
    return rows


def compare_payload(app):
    # Python writes compiled files next to the program as soon as it runs: they are not part of the package.
    def listing(folder):
        return {path.relative_to(folder).as_posix(): path for path in folder.rglob('*')
                if path.is_file() and '__pycache__' not in path.parts}
    wanted, have = listing(PAYLOAD), listing(app)
    missing = sorted(set(wanted) - set(have))
    different = sorted(name for name in set(wanted) & set(have) if sha256(wanted[name]) != sha256(have[name]))
    extra = sorted(set(have) - set(wanted))
    return {'payload_files': len(wanted), 'missing': missing[:5], 'missing_count': len(missing),
            'different': different[:5], 'different_count': len(different), 'extra': extra}


async def stdio(server):
    keep = ('PATH', 'SYSTEMROOT', 'TEMP', 'TMP', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA', 'COMSPEC')
    env = {key: os.environ[key] for key in keep if key in os.environ}
    env['KAKAOTALKUI_SCREEN'] = 'normal'       # this check never moves KakaoTalk, whatever this PC's settings say
    started = time.perf_counter()
    async with stdio_client(StdioServerParameters(command=str(server), args=['-m', 'kakao_mcp'], env=env)) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            connected = time.perf_counter() - started
            result = await session.call_tool('kakao_health_check', {})
            data = result.structuredContent or json.loads(result.content[0].text)
    return {'connect_sec': round(connected, 2), 'tools': len(tools), 'running': data.get('running'),
            'mcp_version': data.get('mcp_version'), 'backend': data.get('backend')}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--setup', required=True, type=Path)
    parser.add_argument('--root', required=True, type=Path)
    options = parser.parse_args()
    setup, root = options.setup.resolve(), options.root.resolve()
    if 'Trial' not in setup.name:
        raise SystemExit('only a trial installer is run here (tools/build_installer.py --trial NAME)')
    if root.exists():
        raise SystemExit(f'{root} already exists: choose a new folder')
    trial = setup.stem.split('Trial-', 1)[1]
    display = f'KakaoTalkUI MCP 시험 {trial}'
    if uninstall_entries(display):
        raise SystemExit('this trial is already installed: build a new one')
    app, iso = root / 'app', root / 'iso'
    for name, text in SEEDS.items():
        (iso / name).parent.mkdir(parents=True, exist_ok=True)
        (iso / name).write_bytes(text.encode('utf-8'))
    (root / 'tmp').mkdir()
    env = dict(os.environ, HERMES_HOME=str(iso / 'hermes'), CLAUDE_CONFIG_DIR=str(iso / 'claude'),
               CODEX_HOME=str(iso / 'codex'), KAKAO_MCP_HERDOCA_HOME=str(iso / 'herdoca'),
               APPDATA=str(iso / 'roaming'), TEMP=str(root / 'tmp'), TMP=str(root / 'tmp'))
    env.pop('PYTHONPATH', None)
    report, failures = {'setup': setup.name, 'setup_sha256': sha256(setup), 'checks': []}, 0

    def check(ok, text, **facts):
        nonlocal failures
        failures += not ok
        report['checks'].append({'ok': bool(ok), 'check': text, **facts})
        shown = json.dumps(facts, ensure_ascii=False, default=str)[:300] if facts else ''
        print(f"{'ok  ' if ok else 'FAIL'} {text} {shown}")

    def install(label):
        started = time.perf_counter()
        done = subprocess.run([str(setup), *SILENT, f'/DIR={app}', f'/LOG={root / (label + ".log")}'], env=env, timeout=900)
        return done.returncode, round(time.perf_counter() - started, 1)

    def clients():
        done = subprocess.run([str(app / 'python' / 'python.exe'), '-B', '-m', 'kakao_mcp', '--clients'], env=env,
                              capture_output=True, text=True, encoding='utf-8', timeout=120)
        return {row['id']: row for row in json.loads(done.stdout)['clients']}

    real_before = {name: fingerprint(path) for name, path in real_settings().items()}
    groups = [Path(os.environ['APPDATA']) / 'Microsoft/Windows/Start Menu/Programs' / display,
              iso / 'roaming' / 'Microsoft/Windows/Start Menu/Programs' / display]

    # 1. a new install, connecting every tool it finds
    code, seconds = install('install-1')
    check(code == 0 and (app / 'python' / 'pythonw.exe').is_file(), 'install: setup finished', exit=code, seconds=seconds)
    files = compare_payload(app)
    check(not files['missing_count'] and not files['different_count'], 'install: every packaged file is there, byte for byte', **files)
    wanted = [str(app / 'python' / 'pythonw.exe'), '-m', 'kakao_mcp']
    state = clients()
    check(all(state[tool]['registered'] and state[tool]['command'] == wanted for tool in TOOLS),
          'install: the five tools are connected to this install with pythonw.exe',
          registered={tool: state[tool]['registered'] for tool in TOOLS})
    kept = all(marker.encode() in (iso / name).read_bytes() for name, marker in
               [('hermes/config.yaml', 'other.exe'), ('hermes/config.yaml', '# 시험용 설정'), ('herdoca/config.yaml', 'language: ko'),
                ('claude/.claude.json', '"theme": "dark"'), ('claude/.claude.json', 'other.exe'),
                ('roaming/Claude/claude_desktop_config.json', 'globalShortcut'), ('codex/config.toml', '[mcp_servers.other]')])
    backups = {name: len(list((iso / name).parent.glob(Path(name).name + '.bak-kakaotalk-mcp-*'))) for name in SEEDS}
    check(kept and all(count == 1 for count in backups.values()), 'install: the other settings are kept and one backup is left per file',
          backups=list(backups.values()))
    check((app / '연결결과.txt').is_file(), 'install: the connection report was written')
    group = next((folder for folder in groups if folder.is_dir()), None)
    links = shortcuts(group) if group else {}
    good_links = all(row is None or (Path(row['target']).resolve().is_relative_to(app)) for row in links.values())
    check(len(links) == 7 and good_links, 'install: seven Start menu entries that start this install',
          names=sorted(links), in_real_start_menu=group == groups[0],
          arguments=[row['arguments'][:60] for row in links.values() if row and row['arguments']])
    check(len(uninstall_entries(display)) == 1, 'install: listed once under Windows installed apps')
    health = asyncio.run(stdio(app / 'python' / 'pythonw.exe'))
    check(health['tools'] == 23 and health['running'] is True, 'installed server: connects without a console, lists 23 tools, health check runs', **health)

    # 2. the same installer again while an AI tool has the server running
    server = subprocess.Popen([str(app / 'python' / 'pythonw.exe'), '-m', 'kakao_mcp'], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
    time.sleep(3)
    alive = server.poll() is None
    code, seconds = install('install-2')
    time.sleep(1)
    ended = server.poll() is not None
    if not ended:
        server.kill()
    server.wait(timeout=20)
    for pipe in (server.stdin, server.stdout):
        pipe.close()
    files = compare_payload(app)
    check(alive and code == 0 and not files['missing_count'] and not files['different_count'],
          'upgrade over a running server: setup finished and the files are complete',
          exit=code, seconds=seconds, running_server_was_closed_by_setup=ended)
    state = clients()
    check(all(state[tool]['registered'] and state[tool]['command'] == wanted for tool in TOOLS), 'upgrade: still connected')
    check(len(uninstall_entries(display)) == 1, 'upgrade: still listed once')

    # 3. uninstall
    started = time.perf_counter()
    removers = sorted(app.glob('unins*.exe'))
    done = subprocess.run([str(removers[0]), *SILENT, f'/LOG={root / "uninstall.log"}'], env=env, timeout=600)
    deadline = time.time() + 40
    while time.time() < deadline and (app.exists() or uninstall_entries(display)):
        time.sleep(1)
    left = sorted(path.relative_to(app).as_posix() for path in app.rglob('*') if path.is_file())[:8] if app.exists() else []
    check(done.returncode == 0 and not app.exists(), 'uninstall: the program folder is gone',
          exit=done.returncode, seconds=round(time.perf_counter() - started, 1), left=left)
    check(not uninstall_entries(display) and not any(folder.exists() for folder in groups),
          'uninstall: gone from installed apps and from the Start menu')
    same = {name: (iso / name).read_bytes() == text.encode('utf-8') for name, text in SEEDS.items()}
    check(all(same.values()), 'uninstall: every settings file is back to exactly what it was', same=list(same.values()))

    real_after = {name: fingerprint(path) for name, path in real_settings().items()}
    touched = {name: bool(after and after.get('names_trial')) for name, after in real_after.items()}
    unchanged = {name: (real_before[name] or {}).get('sha256') == (after or {}).get('sha256') for name, after in real_after.items()}
    check(not any(touched.values()), "this PC's real settings files do not name the trial install",
          unchanged_during_the_check=unchanged, exists={name: bool(after) for name, after in real_after.items()})
    report['failures'] = failures
    (root / 'install-check.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str) + '\n',
                                             encoding='utf-8', newline='\n')
    print(f'checks {len(report["checks"])}, failures {failures}')
    raise SystemExit(1 if failures else 0)


if __name__ == '__main__':
    main()
