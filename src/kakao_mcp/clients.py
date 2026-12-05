"""Connect this MCP server to the AI tools on this PC: Herdoca, Hermes, Claude Code, Claude Desktop, Codex.

Only the 'kakaotalkui' entry of a tool's settings file is written or removed. Everything else in the file is
kept byte for byte, the file is backed up first, and nothing from it is printed.

    python -m kakao_mcp --clients
    python -m kakao_mcp --connect all-detected
    python -m kakao_mcp --disconnect all
"""
import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import tomllib
from typing import Any

SERVER_NAME = 'kakaotalkui'
GUIDE_URL = 'https://github.com/mororii/KakaoTalkUI-MCP#readme'
_NAMES = {'herdoca': 'Herdoca', 'hermes': 'Hermes', 'claude-code': 'Claude Code',
          'claude-desktop': 'Claude Desktop', 'codex': 'Codex'}
_HERMES_LIKE = ('herdoca', 'hermes')
_APPLIES = {'herdoca': 'Herdoca를 다시 시작하면 적용됩니다', 'hermes': '새 대화부터 적용됩니다',
            'claude-code': '새로 연 Claude Code부터 적용됩니다',
            'claude-desktop': 'Claude Desktop을 다시 시작해야 적용됩니다', 'codex': '새로 연 Codex부터 적용됩니다'}


@dataclass
class ClientStatus:
    id: str
    name: str
    detected: bool
    registered: bool
    command: list[str] | None
    detail: str
    config: str | None = None


class ConfigError(ValueError):
    """A config cannot be safely changed by the bounded text editor."""


def install_folder() -> Path:
    """The folder that holds this copy of the server (the one with python and app in it)."""
    return Path(sys.executable).resolve().parent.parent


def server_command() -> list[str]:
    """How an AI tool starts this server. pythonw.exe shows no console window and still talks over the
    pipes the tool gives it."""
    folder = Path(sys.executable).resolve().parent
    windowless = folder / 'pythonw.exe'
    return [str(windowless if windowless.is_file() else Path(sys.executable).resolve()), '-m', 'kakao_mcp']


def _herdoca_installs() -> list[Path]:
    """Folders Herdoca is installed in, from the Windows uninstall entries."""
    folders = []
    try:
        import winreg
    except ImportError:
        return folders
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                root = winreg.OpenKey(hive, r'Software\Microsoft\Windows\CurrentVersion\Uninstall', 0,
                                      winreg.KEY_READ | view)
            except OSError:
                continue
            with root:
                for index in range(winreg.QueryInfoKey(root)[0]):
                    try:
                        with winreg.OpenKey(root, winreg.EnumKey(root, index)) as key:
                            if not str(winreg.QueryValueEx(key, 'DisplayName')[0]).startswith('Herdoca'):
                                continue
                            for value, pattern in (('InstallLocation', r'"?([^"]+)'), ('DisplayIcon', r'"?([^",]+)'),
                                                   ('UninstallString', r'"?([^"]+\.exe)')):
                                try:
                                    found = re.match(pattern, str(winreg.QueryValueEx(key, value)[0]).strip())
                                except OSError:
                                    continue
                                if found and found[1].strip():
                                    folder = Path(found[1].strip())
                                    folders.append(folder if value == 'InstallLocation' else folder.parent)
                    except OSError:
                        continue
    return list(dict.fromkeys(folders))


def herdoca_home() -> Path | None:
    """Where Herdoca keeps its settings: the data folder of its install folder, or
    %LOCALAPPDATA%/Herdoca/home in older builds. KAKAO_MCP_HERDOCA_HOME names another place."""
    given = os.environ.get('KAKAO_MCP_HERDOCA_HOME')
    if given:
        return Path(given)
    for folder in _herdoca_installs():
        if (folder / 'data').is_dir():
            return folder / 'data'
    local = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local')))
    legacy = local / 'Herdoca' / 'home'
    return legacy if (legacy / 'config.yaml').is_file() else None


def _path(client_id: str, home: Path | None = None) -> Path | None:
    """The settings file of a tool. home: an explicit Herdoca or Hermes settings folder."""
    user = Path.home()
    local = Path(os.environ.get('LOCALAPPDATA', str(user / 'AppData/Local')))
    roaming = Path(os.environ.get('APPDATA', str(user / 'AppData/Roaming')))
    if client_id == 'herdoca':
        root = home if home is not None else herdoca_home()
        return Path(root) / 'config.yaml' if root else None
    if client_id == 'hermes':
        root = home if home is not None else os.environ.get('HERMES_HOME')
        return (Path(root) if root else local / 'hermes') / 'config.yaml'
    if client_id == 'claude-code':
        root = os.environ.get('CLAUDE_CONFIG_DIR')
        return Path(root) / '.claude.json' if root else user / '.claude.json'
    if client_id == 'claude-desktop':
        return roaming / 'Claude/claude_desktop_config.json'
    if client_id == 'codex':
        return Path(os.environ.get('CODEX_HOME', str(user / '.codex'))) / 'config.toml'
    raise ValueError('지원하지 않는 AI 도구입니다')


def _find_cli(client_id: str) -> str | None:
    """The tool's own command, as a sign that the tool is installed."""
    if client_id in ('claude-desktop', 'herdoca'):
        return None
    name = {'hermes': 'hermes', 'claude-code': 'claude', 'codex': 'codex'}[client_id]
    found = shutil.which(name)
    if found:
        return found
    user = Path.home()
    local = Path(os.environ.get('LOCALAPPDATA', str(user / 'AppData/Local')))
    roaming = Path(os.environ.get('APPDATA', str(user / 'AppData/Roaming')))
    candidates = {
        'hermes': [local / 'hermes/bin/hermes.exe', local / 'hermes/hermes-agent/venv/Scripts/hermes.exe'],
        'claude-code': [user / '.local/bin/claude.exe', user / '.local/bin/claude'],
        'codex': [roaming / 'npm/codex.cmd', user / '.local/bin/codex.exe'],
    }
    return next((str(p) for p in candidates[client_id] if p.is_file()), None)


def _newline(text: str) -> str:
    return '\r\n' if '\r\n' in text else '\n'


def _indent(text: str) -> str:
    return text[:len(text) - len(text.lstrip(' \t'))]


def _entry(client_id: str, command: list[str]) -> dict:
    entry = {'command': command[0], 'args': command[1:]}
    if client_id in _HERMES_LIKE:
        entry.update(connect_timeout=60.0, enabled=True, timeout=600)
    elif client_id == 'codex':
        entry.update(startup_timeout_sec=60, tool_timeout_sec=600)
    elif client_id == 'claude-code':
        # Claude Code supports a per-server timeout in milliseconds.
        entry.update(type='stdio', timeout=600000)
    return entry


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ConfigError('중복된 설정 항목')
        result[key] = value
    return result


def _json_load(text: str):
    return json.loads(text, object_pairs_hook=_unique)


def _members(text: str, start: int = 0):
    decoder = json.JSONDecoder()
    pos = start
    while text[pos].isspace():
        pos += 1
    if text[pos] != '{':
        raise ConfigError('설정은 개체여야 합니다')
    pos += 1
    members = []
    while True:
        while text[pos].isspace():
            pos += 1
        if text[pos] == '}':
            return members
        key_start = pos
        key, pos = decoder.raw_decode(text, pos)
        while text[pos].isspace():
            pos += 1
        if text[pos] != ':':
            raise ConfigError('설정 구분자 오류')
        pos += 1
        while text[pos].isspace():
            pos += 1
        value_start = pos
        _, pos = decoder.raw_decode(text, pos)
        members.append((key, key_start, value_start, pos))
        while text[pos].isspace():
            pos += 1
        if text[pos] == ',':
            pos += 1
        elif text[pos] != '}':
            raise ConfigError('설정 구분자 오류')


def _json_set(text: str, start: int, key: str, value: dict | None) -> str:
    members = _members(text, start)
    item = next((m for m in members if m[0] == key), None)
    newline = _newline(text)
    match = re.search(r'(?m)^( +|\t+)"', text)
    unit = match[1] if match else '  '
    parent_indent = _indent(text[text.rfind('\n', 0, start) + 1:start])
    if item:
        _, key_start, a, b = item
        if value is None:
            i = members.index(item)
            if i:
                a = members[i - 1][3]
            else:
                a = key_start
                if len(members) > 1:
                    b = members[1][1]
            return text[:a] + text[b:]
        indent = _indent(text[text.rfind('\n', 0, key_start) + 1:key_start])
        encoded = json.dumps(value, ensure_ascii=False, indent=unit)
        return text[:a] + encoded.replace('\n', newline + indent) + text[b:]
    if value is None:
        return text
    encoded = json.dumps(value, ensure_ascii=False, indent=unit)
    if members:
        last = members[-1]
        indent = _indent(text[text.rfind('\n', 0, last[1]) + 1:last[1]])
        indent = indent or parent_indent + unit
        encoded = encoded.replace('\n', newline + indent)
        insert = ',' + newline + indent + json.dumps(key) + ': ' + encoded
        return text[:last[3]] + insert + text[last[3]:]
    pos = text.index('{', start) + 1
    encoded = encoded.replace('\n', newline + parent_indent + unit)
    return text[:pos] + json.dumps(key) + ': ' + encoded + text[pos:]


def _json_config(text: str, entry: Any = ...) -> Any:
    if not text.strip():
        text = '{}\n'
    root = _json_load(text)
    if not isinstance(root, dict):
        raise ConfigError('설정은 개체여야 합니다')
    servers = root.get('mcpServers', {})
    if not isinstance(servers, dict):
        raise ConfigError('서버 설정은 개체여야 합니다')
    current = servers.get(SERVER_NAME)
    if entry is ...:
        return current
    member = next((m for m in _members(text) if m[0] == 'mcpServers'), None)
    if member:
        result = _json_set(text, member[2], SERVER_NAME, entry)
        if entry is None and current is not None and len(servers) == 1:
            # Ours was the only server. An object this editor made itself is spread over lines: take the
            # whole "mcpServers" back out, so the file is as it was. A "{}" that was already there stays.
            emptied = next(m for m in _members(result) if m[0] == 'mcpServers')
            if result[emptied[2]:emptied[3]] != '{}':
                result = _json_set(result, 0, 'mcpServers', None)
    elif entry is not None:
        result = _json_set(text, 0, 'mcpServers', {SERVER_NAME: entry})
    else:
        result = text
    _json_load(result)
    return result


_KEY = re.compile(r'''^( *)([A-Za-z_][\w-]*|"[^"\r\n]+"|'[^'\r\n]+')\s*:(.*)$''')


def _yaml_scalar(raw: str):
    raw = raw.strip()
    if not raw:
        return None
    try:
        value, end = json.JSONDecoder().raw_decode(raw)
        if not raw[end:].strip() or raw[end:].lstrip().startswith('#'):
            return value
    except ValueError:
        pass
    quoted = re.fullmatch(r"'((?:''|[^'])*)'\s*(?:#.*)?", raw)
    if quoted:
        return quoted[1].replace("''", "'")
    if raw.startswith('['):
        values = []
        quote = None
        start = 1
        i = 1
        while i < len(raw):
            char = raw[i]
            if quote:
                if char == '\\' and quote == '"':
                    i += 2
                    continue
                if char == quote:
                    if quote == "'" and raw[i:i + 2] == "''":
                        i += 2
                        continue
                    quote = None
            elif char in ('"', "'"):
                quote = char
            elif char in ',]':
                token = raw[start:i].strip()
                if token:
                    values.append(_yaml_scalar(token))
                if char == ']':
                    if raw[i + 1:].strip() and not raw[i + 1:].lstrip().startswith('#'):
                        raise ConfigError('YAML 목록 뒤에 잘못된 값')
                    return values
                start = i + 1
            elif char in '[{':
                raise ConfigError('중첩 YAML 목록은 지원하지 않습니다')
            i += 1
        raise ConfigError('끝나지 않은 YAML 목록')
    if raw[0] in '\"[{&*!>|' or raw.startswith("'"):
        raise ConfigError('지원하지 않는 YAML 값')
    plain = raw.split(' #', 1)[0].strip()
    return {'true': True, 'false': False, 'null': None, '~': None}.get(plain.lower(), plain)


def _yaml_key(raw: str) -> str:
    return raw[1:-1] if raw.startswith(('"', "'")) else raw


def _yaml_outline(text: str) -> None:
    """Reject ambiguous layouts without decoding unrelated credential values."""
    stack = []
    quote = None
    scalar_indent = None
    documents = 0
    flush_list = False  # the last top-level key has no value on its line: "- item" lines may follow it
    for line in text.splitlines():
        depth = len(line) - len(line.lstrip(' '))
        if scalar_indent is not None:
            if not line.strip() or depth > scalar_indent:
                continue
            scalar_indent = None
        if '\t' in line[:len(line) - len(line.lstrip())]:
            raise ConfigError('YAML 탭 들여쓰기는 지원하지 않습니다')
        if line == '---':
            documents += 1
            if documents > 1:
                raise ConfigError('여러 YAML 문서는 지원하지 않습니다')
            continue
        if line == '...':
            raise ConfigError('명시적으로 닫힌 YAML 문서는 지원하지 않습니다')
        m = _KEY.match(line)
        if m and re.match(r'\s*[|>][-+0-9]*\s*(#.*)?$', m[3]):
            scalar_indent = depth
            flush_list = False
            continue
        if m and not depth:
            flush_list = not m[3].strip() or m[3].lstrip().startswith('#')
        item = not depth and (line.startswith('- ') or line.rstrip() == '-')
        if (not depth and line.strip() and not line.startswith('#') and not m and line.strip() != '{}'
                and not (item and flush_list)):
            raise ConfigError('블록형 YAML 개체가 필요합니다')
        i = 0
        while i < len(line):
            char = line[i]
            if quote:
                if char == '\\' and quote == '"':
                    i += 2
                    continue
                if char == quote:
                    if quote == "'" and line[i:i + 2] == "''":
                        i += 2
                        continue
                    quote = None
            elif char == '#' and (i == 0 or line[i - 1].isspace()):
                break
            elif char in ('"', "'") and (i == 0 or line[i - 1] in ' \t:[{,-'):
                quote = char
            elif char in '[{':
                stack.append(char)
            elif char in ']}':
                if not stack or stack.pop() != {']': '[', '}': '{'}[char]:
                    raise ConfigError('YAML 괄호 오류')
            i += 1
    if quote or stack:
        raise ConfigError('끝나지 않은 YAML 값')


def _yaml_parts(text: str):
    _yaml_outline(text)
    lines = text.splitlines(keepends=True)
    roots = []
    for i, line in enumerate(lines):
        m = _KEY.match(line.rstrip('\r\n'))
        if m and not m[1] and _yaml_key(m[2]) == 'mcp_servers':
            roots.append((i, m))
    if len(roots) > 1:
        raise ConfigError('중복된 서버 설정')
    if not roots:
        return lines, None, len(lines), [], 2
    start, root = roots[0]
    tail = root[3].strip()
    if tail and not tail.startswith('#') and tail.split('#', 1)[0].strip() not in ('{}', 'null', '~'):
        raise ConfigError('블록형 YAML 서버 설정이 필요합니다')
    end = len(lines)
    for i in range(start + 1, len(lines)):
        line = lines[i]
        if line.strip() and not line.lstrip().startswith('#') and not line.startswith(' '):
            end = i
            break
    if end < len(lines) and lines[end].startswith('-'):
        raise ConfigError('서버 설정은 YAML 개체여야 합니다')
    keys = []
    for i in range(start + 1, end):
        line = lines[i].rstrip('\r\n')
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        m = _KEY.match(line)
        if m:
            keys.append((i, len(m[1]), _yaml_key(m[2]), m[3]))
    body = [(i, line) for i, line in enumerate(lines[start + 1:end], start + 1)
            if line.strip() and not line.lstrip().startswith('#')]
    if tail and not tail.startswith('#') and body:
        raise ConfigError('YAML 서버 값과 하위 항목을 함께 쓸 수 없습니다')
    indent = min((len(_indent(line)) for _, line in body), default=2)
    if any(len(_indent(line)) == indent and not _KEY.match(line.rstrip('\r\n')) for _, line in body):
        raise ConfigError('서버 설정은 YAML 개체여야 합니다')
    children = [k for k in keys if k[1] == indent]
    names = [k[2] for k in children]
    if len(names) != len(set(names)):
        raise ConfigError('중복된 서버 설정')
    if any(line.lstrip().startswith('<<:') for line in lines[start + 1:end]):
        raise ConfigError('병합된 서버 설정은 지원하지 않습니다')
    while end > start + 1 and (not lines[end - 1].strip() or lines[end - 1].lstrip().startswith('#')):
        end -= 1
    return lines, start, end, children, indent


def _yaml_config(text: str, entry: Any = ...) -> Any:
    if text.strip() == '{}':
        text = text.replace('{}', '', 1)
    lines, root, end, children, indent = _yaml_parts(text)
    child = next((c for c in children if c[2] == SERVER_NAME), None)
    a = child[0] if child else end
    b = next((c[0] for c in children if c[0] > a), end)
    while b > a + 1 and (not lines[b - 1].strip() or lines[b - 1].lstrip().startswith('#')):
        b -= 1
    if entry is ...:
        if not child:
            return None
        if child[3].strip() and not child[3].lstrip().startswith('#'):
            value = _yaml_scalar(child[3])
            if not isinstance(value, dict):
                raise ConfigError('잘못된 서버 설정')
            return value
        values = {}
        fields = []
        for i in range(a + 1, b):
            m = _KEY.match(lines[i].rstrip('\r\n'))
            if m:
                fields.append((i, len(m[1]), _yaml_key(m[2]), m[3]))
        field_indent = min((f[1] for f in fields), default=indent + 2)
        for i, depth, key, raw in fields:
            if depth != field_indent or key not in ('command', 'args', 'enabled', 'timeout', 'connect_timeout'):
                continue
            if key in values:
                raise ConfigError('중복된 서버 속성')
            if key == 'args' and not raw.strip():
                args = []
                for line in lines[i + 1:b]:
                    stripped = line.strip()
                    if not stripped or stripped.startswith('#'):
                        continue
                    if not stripped.startswith('- '):
                        break
                    args.append(_yaml_scalar(stripped[2:]))
                values[key] = args
            else:
                values[key] = _yaml_scalar(raw)
        return values
    if entry is None and not child:
        return text
    newline = _newline(text)
    block = []
    if entry is not None:
        block = [' ' * indent + SERVER_NAME + ':' + newline]
        for key, value in entry.items():
            block.append(' ' * (indent + 2) + key + ': ' + json.dumps(value, ensure_ascii=False) + newline)
    if root is None:
        if entry is None:
            return text
        prefix = '' if not text or text.endswith(('\n', '\r')) else newline
        return text + prefix + 'mcp_servers:' + newline + ''.join(block)
    if entry is not None and not child:
        # Only expand the named root value; preserve its existing inline comment.
        m = _KEY.match(lines[root].rstrip('\r\n'))
        assert m is not None
        tail = m[3]
        if tail.strip() and not tail.lstrip().startswith('#'):
            token = tail.split('#', 1)[0].strip()
            lines[root] = lines[root].replace(token, '', 1)
        if not lines[root].endswith(('\r', '\n')):
            lines[root] += newline
    if block and a > 0 and not lines[a - 1].endswith(('\r', '\n')):
        lines[a - 1] += newline
    lines[a:b] = block
    if entry is None and len(children) == 1:
        # Ours was the only server. A bare "mcp_servers:" would read as null, so none is left behind:
        # the line goes when nothing else is in the section, otherwise it gets its "{}" back.
        line = lines[root].rstrip('\r\n')
        header = _KEY.match(line)
        assert header is not None
        tail = header[3]
        if not tail.strip() and not any(rest.strip() for rest in lines[root + 1:end - (b - a)]):
            del lines[root]
        else:
            comment = tail[1:] if tail.startswith('  ') else (' ' + tail.lstrip() if tail.strip() else '')
            lines[root] = line[:len(line) - len(tail)] + ' {}' + comment + lines[root][len(line):]
    return ''.join(lines)


def _toml_headers(text: str):
    """Find real table headers, ignoring header-like multiline string content."""
    headers = []
    pos = 0
    multiline = None
    for line in text.splitlines(keepends=True):
        if multiline is None and line.lstrip().startswith('['):
            candidate = line.strip()
            try:
                tree = tomllib.loads(candidate + '\n__kakao_header_probe = true')
                path = []
                while isinstance(tree, dict) and '__kakao_header_probe' not in tree:
                    if len(tree) != 1:
                        raise ConfigError('모호한 TOML 표')
                    key, tree = next(iter(tree.items()))
                    path.append(key)
                if isinstance(tree, list):
                    # Arrays of tables are unrelated; their path cannot own our server.
                    path.append('[]')
                headers.append((pos, tuple(path)))
            except tomllib.TOMLDecodeError as exc:
                raise ConfigError('지원하지 않는 TOML 표') from exc
        i = 0
        quote = None
        while i < len(line):
            if multiline:
                if line.startswith(multiline, i) and (multiline == "'''" or i == 0 or line[i - 1] != '\\'):
                    i += 3
                    multiline = None
                else:
                    i += 1
            elif quote:
                if line[i] == '\\' and quote == '"':
                    i += 2
                elif line[i] == quote:
                    quote = None
                    i += 1
                else:
                    i += 1
            elif line[i] == '#':
                break
            elif line.startswith(('"""', "'''"), i):
                multiline = line[i:i + 3]
                i += 3
            elif line[i] in ('"', "'"):
                quote = line[i]
                i += 1
            else:
                i += 1
        pos += len(line)
    return headers


def _toml_config(text: str, entry: Any = ...) -> Any:
    root = tomllib.loads(text)
    servers = root.get('mcp_servers', {})
    if not isinstance(servers, dict):
        raise ConfigError('서버 설정은 표여야 합니다')
    current = servers.get(SERVER_NAME)
    if entry is ...:
        return current
    headers = _toml_headers(text)
    spans = []
    for i, (start, path) in enumerate(headers):
        if path[:2] == ('mcp_servers', SERVER_NAME):
            end = headers[i + 1][0] if i + 1 < len(headers) else len(text)
            lines = text[start:end].splitlines(keepends=True)
            while len(lines) > 1 and (not lines[-1].strip() or lines[-1].lstrip().startswith('#')):
                end -= len(lines.pop())
            spans.append((start, end))
    if current is not None and not spans:
        raise ConfigError('블록형 TOML 서버 설정이 필요합니다')
    for start, end in reversed(spans):
        text = text[:start] + text[end:]
    if entry is not None:
        newline = _newline(text)
        block = '[mcp_servers.' + SERVER_NAME + ']' + newline
        for key, value in entry.items():
            block += key + ' = ' + json.dumps(value, ensure_ascii=False) + newline
        insert = spans[0][0] if spans else len(text)
        prefix = newline if insert and text[insert - 1] not in '\r\n' else ''
        text = text[:insert] + prefix + block + text[insert:]
    tomllib.loads(text)
    return text


def _config(client_id: str, text: str, entry: Any = ...) -> Any:
    if client_id in _HERMES_LIKE:
        return _yaml_config(text, entry)
    if client_id == 'codex':
        return _toml_config(text, entry)
    return _json_config(text, entry)


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _decode(data: bytes | None) -> str:
    return data.decode('utf-8-sig') if data is not None else ''


def _write(path: Path, before: bytes | None, text: str) -> bool:
    data = text.encode('utf-8')
    if before is not None and before.startswith(b'\xef\xbb\xbf'):
        data = b'\xef\xbb\xbf' + data
    if data == before:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    if _read(path) != before:
        raise ConfigError('설정이 다른 프로그램에서 변경되었습니다')
    if before is not None:
        backups = sorted(path.parent.glob(path.name + '.bak-kakaotalk-mcp-*'), key=lambda p: p.name, reverse=True)
        stamp = datetime.now()
        if backups:
            try:
                latest = datetime.strptime(backups[0].name[-15:], '%Y%m%d-%H%M%S')
                stamp = max(stamp, latest + timedelta(seconds=1))
            except ValueError:
                pass
        while True:
            backup = path.with_name(path.name + '.bak-kakaotalk-mcp-' + stamp.strftime('%Y%m%d-%H%M%S'))
            try:
                with backup.open('xb') as handle:
                    handle.write(before)
                break
            except FileExistsError:
                stamp += timedelta(seconds=1)
        backups = sorted(path.parent.glob(path.name + '.bak-kakaotalk-mcp-*'), key=lambda p: p.name, reverse=True)
        for old in backups[3:]:
            old.unlink()
    fd, name = tempfile.mkstemp(prefix=path.name + '.kakaotalk-mcp-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if _read(path) != before:
            raise ConfigError('설정이 다른 프로그램에서 변경되었습니다')
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)
    return True


def _command(entry) -> list[str] | None:
    if not isinstance(entry, dict):
        return None
    cmd, args = entry.get('command'), entry.get('args', [])
    if not isinstance(cmd, str) or not cmd or not isinstance(args, list) or not all(isinstance(v, str) for v in args):
        return None
    return [cmd, *args]


def _status(client_id: str, home: Path | None = None) -> ClientStatus:
    path = _path(client_id, home)
    if path is None:
        return ClientStatus(client_id, _NAMES[client_id], False, False, None, '설치된 도구를 찾지 못했습니다')
    detected = path.exists() or _find_cli(client_id) is not None
    if client_id == 'claude-desktop':
        local = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local')))
        detected = detected or path.parent.is_dir() or any(
            p.exists() for p in (local / 'AnthropicClaude', local / 'Programs/Claude'))
    if client_id in _HERMES_LIKE:
        detected = detected or path.parent.is_dir()
    try:
        data = _read(path)
        entry = _config(client_id, _decode(data)) if data is not None else None
        command = _command(entry)
        registered = entry is not None
        detail = '연결됨' if registered else ('아직 연결되지 않음' if detected else '설치된 도구를 찾지 못했습니다')
        if registered and isinstance(entry, dict) and entry.get('enabled') is False:
            detail += ' (사용 중지됨)'
        if registered and command is None:
            detail += ' (실행 명령 확인 필요)'
        return ClientStatus(client_id, _NAMES[client_id], detected, registered, command, detail, str(path))
    except (OSError, ValueError, TypeError, IndexError):
        return ClientStatus(client_id, _NAMES[client_id], detected, False, None,
                            '설정 파일을 읽을 수 없습니다. 형식과 접근 권한을 확인하세요', str(path))


def detect_all(homes: dict | None = None) -> list[ClientStatus]:
    """The state of every supported tool. homes: explicit settings folders, by tool id."""
    return [_status(client_id, (homes or {}).get(client_id)) for client_id in _NAMES]


def register(client_id: str, command: list[str], home: Path | None = None) -> ClientStatus:
    """Write this server into the tool's settings (replacing an older 'kakaotalkui' entry)."""
    if client_id not in _NAMES:
        raise ValueError('지원하지 않는 AI 도구입니다')
    if (not isinstance(command, list) or not command or not command[0]
            or not all(isinstance(arg, str) and '\x00' not in arg for arg in command)):
        raise ValueError('올바른 실행 명령이 필요합니다')
    path = _path(client_id, home)
    if path is None:
        return _status(client_id, home)
    try:
        before = _read(path)
        text = _decode(before)
        entry = _entry(client_id, command)
        if _config(client_id, text) != entry:
            result = _config(client_id, text, entry)
            if _command(_config(client_id, result)) != command:
                raise ConfigError('실행 명령 검증 실패')
            _write(path, before, result)
        status = _status(client_id, home)
        if status.registered:
            status.detail += ' · ' + _APPLIES[client_id]
        return status
    except (OSError, ValueError, TypeError, IndexError):
        status = _status(client_id, home)
        status.registered = False
        status.detail = '연결하지 못했습니다. 설정 형식과 접근 권한을 확인하세요'
        return status


def _ours(command: list[str] | None) -> bool:
    """Whether a registered command starts the copy of the server in this install folder."""
    try:
        return bool(command) and Path(command[0]).resolve().is_relative_to(install_folder())
    except (OSError, ValueError, IndexError):
        return False


def unregister(client_id: str, home: Path | None = None, *, only_ours: bool = False) -> ClientStatus:
    """Take this server out of the tool's settings. only_ours leaves an entry that starts another copy."""
    if client_id not in _NAMES:
        raise ValueError('지원하지 않는 AI 도구입니다')
    path = _path(client_id, home)
    if path is None:
        return _status(client_id, home)
    try:
        before = _read(path)
        if before is not None:
            text = _decode(before)
            entry = _config(client_id, text)
            if entry is not None:
                if only_ours and not _ours(_command(entry)):
                    status = _status(client_id, home)
                    status.detail = '다른 설치본의 연결이라 그대로 두었습니다'
                    return status
                _write(path, before, _config(client_id, text, None))
        status = _status(client_id, home)
        status.detail = '연결 해제됨'
        return status
    except (OSError, ValueError, TypeError, IndexError):
        status = _status(client_id, home)
        status.detail = '연결을 해제하지 못했습니다. 설정 형식과 접근 권한을 확인하세요'
        return status


def _report(title: str, command: list[str], statuses: list[ClientStatus]) -> str:
    lines = [f'KakaoTalkUI MCP {title} ({datetime.now():%Y-%m-%d %H:%M})', '실행 명령: ' + ' '.join(command), '']
    for status in statuses:
        mark = '연결됨' if status.registered else ('연결 안 됨' if status.detected else '없음')
        lines.append(f'[{mark}] {status.name} - {status.detail}')
        if status.config and status.detected:
            lines.append(f'        설정 파일: {status.config}')
    lines += ['', '연결된 도구에서 "카카오톡 상태 확인해줘"라고 하면 kakao_health_check 가 실행됩니다.',
              '카카오톡 PC 앱이 켜져 있고 로그인되어 있어야 합니다.']
    return '\n'.join(lines) + '\n'


def _show(title: str, text: str) -> None:
    """Show text in a plain message box. Opening a .txt file instead depends on the PC's program for .txt
    files, and where Windows cannot start that program nothing appears (or setup reports error 1753)."""
    import ctypes
    from . import dialogs
    dialogs.crisp()         # sharp text on a scaled screen
    ctypes.windll.user32.MessageBoxW(None, text, f'KakaoTalkUI MCP - {title}', 0x40 | 0x10000)  # information, in front


def _open_guide() -> int:
    guide = install_folder() / '사용안내.txt'
    try:
        os.startfile(guide)
    except OSError as error:
        _show('사용 안내', f'사용 안내 파일을 여는 프로그램을 Windows가 실행하지 못했습니다 (오류 {error.winerror}).\n\n'
                           f'파일: {guide}\n\n이 파일을 다른 프로그램으로 열거나 아래 주소의 안내를 보십시오.\n{GUIDE_URL}')
        return 1
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog='python -m kakao_mcp', description='AI 도구에 KakaoTalkUI MCP를 연결합니다.')
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--clients', action='store_true', help='도구별 연결 상태만 보여 줍니다')
    action.add_argument('--connect', nargs='+', metavar='TOOL',
                        help='연결할 도구: ' + ', '.join(_NAMES) + ' 또는 all-detected')
    action.add_argument('--disconnect', nargs='+', metavar='TOOL', help='연결을 지울 도구 또는 all')
    action.add_argument('--guide', action='store_true', help='사용 안내를 엽니다')
    parser.add_argument('--herdoca-home', type=Path, help='Herdoca 설정 폴더(config.yaml 이 있는 곳)')
    parser.add_argument('--hermes-home', type=Path, help='Hermes 설정 폴더')
    parser.add_argument('--only-ours', action='store_true', help='이 설치본을 가리키는 연결만 지웁니다')
    parser.add_argument('--report', type=Path, help='결과를 한국어 글 파일로도 씁니다')
    parser.add_argument('--show', action='store_true', help='결과를 창으로 보여 줍니다')
    options = parser.parse_args(argv)
    if options.guide:
        return _open_guide()
    homes = {'herdoca': options.herdoca_home, 'hermes': options.hermes_home}
    command = server_command()
    chosen = options.connect or options.disconnect or []
    unknown = [name for name in chosen if name not in _NAMES and name not in ('all-detected', 'all')]
    if unknown:
        parser.error('모르는 도구: ' + ', '.join(unknown))
    everything = 'all' in chosen or 'all-detected' in chosen
    failed = False
    if options.clients:
        title, statuses = '연결 상태', detect_all(homes)
    elif options.connect:
        title, statuses = '연결 결과', []
        for status in detect_all(homes):
            if status.id in chosen or (status.detected and everything):
                status = register(status.id, command, homes.get(status.id))
                failed = failed or not status.registered
            statuses.append(status)
    else:
        title, statuses = '연결 해제 결과', []
        for status in detect_all(homes):
            if status.registered and (status.id in chosen or everything):
                status = unregister(status.id, homes.get(status.id), only_ours=options.only_ours)
                failed = failed or (status.registered and '그대로' not in status.detail)
            statuses.append(status)
    text = _report(title, command, statuses)
    if options.report:
        options.report.parent.mkdir(parents=True, exist_ok=True)
        options.report.write_text(text, encoding='utf-8-sig')
    if options.show:
        _show(title, text)  # the Start menu shortcuts run without a console: show the result
    if sys.stdout is not None:
        print(json.dumps({'command': command, 'clients': [asdict(status) for status in statuses]},
                         ensure_ascii=False, indent=2))
    return 1 if failed else 0
