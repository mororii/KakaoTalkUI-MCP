"""Connecting to AI tools: every test works on throw-away settings folders, never the real ones."""
from pathlib import Path
import json
import tomllib

import pytest

from kakao_mcp import clients, server


@pytest.fixture
def homes(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, 'home', lambda: tmp_path)
    for key, folder in {'HOME': '', 'USERPROFILE': '', 'HERMES_HOME': 'hermes', 'CLAUDE_CONFIG_DIR': 'claude',
                        'CODEX_HOME': 'codex', 'APPDATA': 'roaming', 'LOCALAPPDATA': 'local'}.items():
        path = tmp_path / folder
        path.mkdir(exist_ok=True)
        monkeypatch.setenv(key, str(path))
    (tmp_path / 'Herdoca/data').mkdir(parents=True)
    monkeypatch.setattr(clients, '_find_cli', lambda client_id: None)
    monkeypatch.setattr(clients, '_herdoca_installs', lambda: [tmp_path / 'Herdoca'])
    return {
        'herdoca': tmp_path / 'Herdoca/data/config.yaml',
        'hermes': tmp_path / 'hermes/config.yaml',
        'claude-code': tmp_path / 'claude/.claude.json',
        'claude-desktop': tmp_path / 'roaming/Claude/claude_desktop_config.json',
        'codex': tmp_path / 'codex/config.toml',
    }


COMMAND = ['C:/한글 폴더/KakaoTalk MCP/python/pythonw.exe', '-m', 'kakao_mcp']
EVERY = list(clients._NAMES)
YAML = b'# keep me\r\nmodel: "unchanged"\r\nmcp_servers:\r\n  other:\r\n    command: other\r\n    env: {TOKEN: "do not print"}\r\nfooter: true\r\n'
ORIGINALS = {
    'herdoca': YAML, 'hermes': YAML,
    'claude-code': b'{\r\n  "account": {"token":"do not print"},\r\n  "mcpServers": {"other": {"command":"other", "env":{"KEY":"unchanged"}}},\r\n  "tail": 123\r\n}\r\n',
    'claude-desktop': b'{\r\n    "mcpServers": {"doc-bridge":{"command":"doc"},"inline_docs":{"command":"inline"}},\r\n    "preferences": {"keep": true}\r\n}\r\n',
    'codex': b'# keep me\r\nmodel = "unchanged"\r\n[mcp_servers.other]\r\ncommand = "other" # keep\r\n[mcp_servers.other.env]\r\nTOKEN = "do not print"\r\n[features]\r\nfoo = true\r\n',
}


def backups(path):
    return sorted(path.parent.glob(path.name + '.bak-kakaotalk-mcp-*'))


@pytest.mark.parametrize('client_id', EVERY)
def test_connect_then_disconnect_leaves_the_file_exactly_as_it_was(homes, client_id):
    path = homes[client_id]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(ORIGINALS[client_id])
    result = clients.register(client_id, COMMAND)
    assert result.detected and result.registered and result.command == COMMAND
    assert '연결됨' in result.detail and '적용' in result.detail and result.config == str(path)
    assert {s.id: s for s in clients.detect_all()}[client_id].command == COMMAND
    assert len(backups(path)) == 1 and backups(path)[0].read_bytes() == ORIGINALS[client_id]
    once = path.read_bytes()
    assert clients.register(client_id, COMMAND).registered and path.read_bytes() == once
    assert len(backups(path)) == 1
    result = clients.unregister(client_id)
    assert not result.registered and result.command is None
    assert path.read_bytes() == ORIGINALS[client_id]
    assert not clients.unregister(client_id).registered and path.read_bytes() == ORIGINALS[client_id]


def test_what_each_tool_gets(homes):
    for client_id in EVERY:
        assert clients.register(client_id, COMMAND).registered
    entry = tomllib.loads(homes['codex'].read_text(encoding='utf-8'))['mcp_servers']['kakaotalkui']
    assert entry == {'command': COMMAND[0], 'args': COMMAND[1:], 'startup_timeout_sec': 60, 'tool_timeout_sec': 600}
    assert json.loads(homes['claude-code'].read_bytes())['mcpServers']['kakaotalkui'] == {
        'command': COMMAND[0], 'args': COMMAND[1:], 'type': 'stdio', 'timeout': 600000}
    assert json.loads(homes['claude-desktop'].read_bytes())['mcpServers']['kakaotalkui'] == {
        'command': COMMAND[0], 'args': COMMAND[1:]}
    for client_id in ('herdoca', 'hermes'):
        loaded = clients._config(client_id, homes[client_id].read_text(encoding='utf-8'))
        assert loaded == {'command': COMMAND[0], 'args': COMMAND[1:], 'connect_timeout': 60.0, 'enabled': True,
                          'timeout': 600}


@pytest.mark.parametrize('client_id', EVERY)
def test_a_tool_with_no_settings_file_yet(homes, client_id):
    path = homes[client_id]
    assert not clients.unregister(client_id).registered and not path.exists()
    status = clients.register(client_id, COMMAND)
    assert status.registered and status.command == COMMAND and not backups(path)
    assert not clients.unregister(client_id).registered


def test_the_server_is_started_without_a_console_window(monkeypatch, tmp_path):
    folder = tmp_path / '카카오톡 MCP/python'
    folder.mkdir(parents=True)
    (folder / 'python.exe').touch()
    monkeypatch.setattr(clients.sys, 'executable', str(folder / 'python.exe'))
    assert clients.server_command() == [str(folder / 'python.exe'), '-m', 'kakao_mcp']
    (folder / 'pythonw.exe').touch()
    assert clients.server_command() == [str(folder / 'pythonw.exe'), '-m', 'kakao_mcp']
    assert clients.install_folder() == tmp_path / '카카오톡 MCP'


def test_herdoca_is_found_in_its_install_folder_or_the_older_place(homes, tmp_path, monkeypatch):
    assert clients.herdoca_home() == tmp_path / 'Herdoca/data'
    monkeypatch.setattr(clients, '_herdoca_installs', lambda: [tmp_path / 'gone'])
    assert clients.herdoca_home() is None
    status = clients.register('herdoca', COMMAND)
    assert not status.detected and not status.registered and '찾지 못했습니다' in status.detail
    assert not clients.unregister('herdoca').registered
    legacy = tmp_path / 'local/Herdoca/home'
    legacy.mkdir(parents=True)
    (legacy / 'config.yaml').write_bytes(b'model: keep\n')
    assert clients.herdoca_home() == legacy
    assert clients.register('herdoca', COMMAND).config == str(legacy / 'config.yaml')


def test_a_given_settings_folder_wins_and_the_usual_one_is_left_alone(homes, tmp_path):
    homes['hermes'].write_bytes(b'model: keep\n')
    custom = tmp_path / '다른 홈'
    for client_id in ('hermes', 'herdoca'):
        status = clients.register(client_id, COMMAND, custom)
        assert status.registered and status.config == str(custom / 'config.yaml')
        assert not {s.id: s for s in clients.detect_all()}[client_id].registered
        assert {s.id: s for s in clients.detect_all({client_id: custom})}[client_id].registered
        assert not clients.unregister(client_id, custom).registered
    assert homes['hermes'].read_bytes() == b'model: keep\n' and not homes['herdoca'].exists()


@pytest.mark.parametrize('client_id', EVERY)
def test_only_three_backups_are_kept_and_the_entry_is_never_doubled(homes, client_id):
    for index in range(6):
        command = [*COMMAND, str(index)]
        assert clients.register(client_id, command).command == command
    path = homes[client_id]
    assert len(backups(path)) == 3
    assert clients._command(clients._config(client_id, backups(path)[-1].read_text(encoding='utf-8'))) == [*COMMAND, '4']
    assert path.read_text(encoding='utf-8').count('kakaotalkui') == 1


@pytest.mark.parametrize('client_id', EVERY)
def test_backslashes_quotes_and_korean_survive(homes, client_id):
    command = [r'C:\한글 경로\pythonw.exe', r'C:\새 폴더\run.py', 'a"b', "single'quote", '', 'line\nbreak', '😀']
    assert clients.register(client_id, command).command == command
    assert {s.id: s for s in clients.detect_all()}[client_id].command == command


@pytest.mark.parametrize('client_id', EVERY)
def test_bom_and_missing_final_newline_are_kept(homes, client_id):
    initial = {'herdoca': 'mcp_servers:\n  other:\n    command: other', 'hermes': 'mcp_servers:\n  other:\n    command: other',
               'codex': '[mcp_servers.other]\ncommand = "other"',
               'claude-code': '{"mcpServers":{"other":{"command":"other"}}}',
               'claude-desktop': '{"mcpServers":{"other":{"command":"other"}}}'}[client_id]
    path = homes[client_id]
    path.parent.mkdir(exist_ok=True, parents=True)
    data = b'\xef\xbb\xbf' + initial.encode()
    path.write_bytes(data)
    assert clients.register(client_id, COMMAND).command == COMMAND
    assert path.read_bytes().startswith(b'\xef\xbb\xbf')
    assert not clients.unregister(client_id).registered


@pytest.mark.parametrize('position', [0, 1, 2])
def test_json_entry_is_removed_from_any_position(homes, position):
    pairs = [('first', {'command': 'first'}), ('second', {'command': 'second'})]
    pairs.insert(position, ('kakaotalkui', {'command': 'old'}))
    path = homes['claude-code']
    path.write_text(json.dumps({'mcpServers': dict(pairs), 'keep': 'yes'}), encoding='utf-8')
    assert clients.register('claude-code', COMMAND).command == COMMAND
    assert not clients.unregister('claude-code').registered
    data = json.loads(path.read_bytes())
    assert list(data['mcpServers']) == ['first', 'second'] and data['keep'] == 'yes'


def test_yaml_written_by_the_tool_itself_is_read(homes):
    path = homes['herdoca']
    original = 'mcp_servers:    # keep spacing\n  other:\n    command: other\n'
    path.write_bytes(original.encode())
    assert clients.register('herdoca', COMMAND).registered
    assert path.read_bytes().startswith(b'mcp_servers:    # keep spacing\n')
    clients.unregister('herdoca')
    assert path.read_bytes() == original.encode()
    path.write_bytes(b'mcp_servers:\n  kakaotalkui:\n    args:\n    - -m\n    - kakao_mcp\n    command: C:/python.exe\n    enabled: false\n')
    status = clients.detect_all()[0]
    assert status.command == ['C:/python.exe', '-m', 'kakao_mcp'] and '사용 중지' in status.detail
    path.write_bytes(b"mcp_servers:\n  kakaotalkui:\n    command: 'C:/old python.exe' # keep\n    args: ['-m', kakao_mcp] # old\n")
    assert clients.detect_all()[0].command == ['C:/old python.exe', '-m', 'kakao_mcp']
    assert clients.register('herdoca', COMMAND).command == COMMAND


@pytest.mark.parametrize('initial', ['', '{}\n', 'mcp_servers: {} # keep\n', 'mcp_servers: null\n', '# comment\nmodel: other'])
def test_yaml_with_no_servers_yet(homes, initial):
    homes['hermes'].write_bytes(initial.encode())
    assert clients.register('hermes', COMMAND).command == COMMAND
    assert not clients.unregister('hermes').registered
    # A bare "mcp_servers:" reads as null, which the tool cannot loop over.
    left = homes['hermes'].read_text(encoding='utf-8')
    assert not any(line.split('#')[0].rstrip() == 'mcp_servers:' for line in left.splitlines())


@pytest.mark.parametrize(('client_id', 'original'), [
    ('herdoca', b'# keep\nmodel: other\ndisplay:\n  language: ko\n'),
    ('hermes', b'model: other\r\n'),
    ('hermes', b'mcp_servers: {} # keep\n'),
    ('claude-desktop', b'{\n  "globalShortcut": ""\n}\n'),
    ('claude-code', b'{}\n'),
    ('claude-code', b'{\r\n  "mcpServers": {},\r\n  "tail": 1\r\n}\r\n'),
    ('codex', b'model = "other"\n'),
])
def test_disconnecting_the_only_server_puts_the_file_back(homes, client_id, original):
    path = homes[client_id]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(original)
    assert clients.register(client_id, COMMAND).command == COMMAND
    assert not clients.unregister(client_id).registered
    assert path.read_bytes() == original


@pytest.mark.parametrize('client_id', ['herdoca', 'hermes'])
def test_yaml_lists_written_flush_with_their_key_are_accepted(homes, client_id):
    original = (b'model: other\ntoolsets:\n- web\n- files\nmcp_servers:\n  other:\n    command: other\n    args:\n    - --flag\n'
                b'plugins:\n- name: first\n  enabled: true\n')
    path = homes[client_id]
    path.write_bytes(original)
    assert clients.register(client_id, COMMAND).command == COMMAND
    assert path.read_bytes().endswith(b'plugins:\n- name: first\n  enabled: true\n')
    assert not clients.unregister(client_id).registered
    assert path.read_bytes() == original


def test_toml_quoted_header_and_its_sub_tables_are_replaced(homes):
    path = homes['codex']
    prefix = 'description = """\n[mcp_servers.kakaotalkui]\nnot a header\n"""\n'
    target = '[mcp_servers."kakaotalkui"] # old\ncommand = "old"\n[mcp_servers."kakaotalkui".env]\nOLD = "discard"\n'
    suffix = '# sibling comment\n[mcp_servers.other.env]\nTOKEN = "keep"\n[[profiles.list]]\nname="unchanged"\n'
    path.write_bytes((prefix + target + suffix).encode())
    assert clients.register('codex', COMMAND).command == COMMAND
    assert 'env' not in tomllib.loads(path.read_text(encoding='utf-8'))['mcp_servers']['kakaotalkui']
    clients.unregister('codex')
    assert path.read_bytes() == (prefix + suffix).encode()


@pytest.mark.parametrize(('client_id', 'data'), [
    ('claude-code', '{"mcpServers":[] , "token":"PRIVATE"}'),
    ('claude-desktop', '{"mcpServers":{}, "mcpServers":{}}'),
    ('codex', '[mcp_servers.kakaotalkui\ncommand="PRIVATE"'),
    ('hermes', 'mcp_servers: {other: {command: PRIVATE}}\n'),
    ('herdoca', 'mcp_servers:\n  <<: *PRIVATE\n'),
    ('hermes', 'mcp_servers: {}\nmcp_servers: {}\n'),
    ('herdoca', 'not: [valid yaml\n'),
    ('hermes', 'mcp_servers:\n  - command: other\n'),
    ('hermes', 'mcp_servers:\n- command: other\n'),
    ('herdoca', '- top level list\n- of things\n'),
    ('hermes', 'mcp_servers: {}\n  other:\n    command: other\n'),
])
def test_a_file_that_cannot_be_edited_safely_is_left_untouched(homes, client_id, data, capsys):
    path = homes[client_id]
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(data.encode())
    status = clients.register(client_id, COMMAND)
    assert not status.registered and '못했습니다' in status.detail and 'PRIVATE' not in status.detail
    assert path.read_bytes() == data.encode() and not backups(path)
    out = capsys.readouterr()
    assert not out.out and not out.err


@pytest.mark.parametrize('command', [[], [''], 'not-a-list', [1], ['server', None], ['ser\x00ver']])
def test_a_wrong_command_is_refused_before_writing(homes, command):
    with pytest.raises(ValueError):
        clients.register('hermes', command)
    assert not homes['hermes'].exists()


def test_unknown_tools_are_refused(homes):
    with pytest.raises(ValueError):
        clients.register('unknown', COMMAND)
    with pytest.raises(ValueError):
        clients.unregister('unknown')


def test_a_failed_write_keeps_the_original(homes, monkeypatch):
    path = homes['hermes']
    path.write_bytes(b'model: unchanged\n')
    monkeypatch.setattr(clients.os, 'replace', lambda *_: (_ for _ in ()).throw(PermissionError('PRIVATE')))
    status = clients.register('hermes', COMMAND)
    assert not status.registered and '못했습니다' in status.detail
    assert path.read_bytes() == b'model: unchanged\n'
    assert not [p for p in path.parent.iterdir() if '.kakaotalk-mcp-' in p.name and '.bak-' not in p.name]


def test_a_change_made_by_the_tool_meanwhile_is_not_overwritten(homes, monkeypatch):
    path = homes['hermes']
    path.write_bytes(b'model: initial\n')
    entry = clients._entry

    def race(*args):
        path.write_bytes(b'model: external\n')
        return entry(*args)

    monkeypatch.setattr(clients, '_entry', race)
    status = clients.register('hermes', COMMAND)
    assert not status.registered and '못했습니다' in status.detail
    assert path.read_bytes() == b'model: external\n'


def test_looking_creates_nothing(homes, tmp_path):
    statuses = clients.detect_all()
    assert [s.id for s in statuses] == EVERY and not any(s.registered for s in statuses)
    assert not any(p.exists() for p in homes.values())
    assert {s.id: s.detected for s in statuses} == {'herdoca': True, 'hermes': True, 'claude-code': False,
                                                    'claude-desktop': False, 'codex': False}
    (tmp_path / 'local/AnthropicClaude').mkdir()
    assert {s.id: s for s in clients.detect_all()}['claude-desktop'].detected


def test_removing_only_our_own_connection(homes, monkeypatch, tmp_path):
    here = tmp_path / '설치/python'
    here.mkdir(parents=True)
    monkeypatch.setattr(clients.sys, 'executable', str(here / 'python.exe'))
    clients.register('hermes', ['D:/other copy/python/pythonw.exe', '-m', 'kakao_mcp'])
    status = clients.unregister('hermes', only_ours=True)
    assert status.registered and '그대로' in status.detail
    clients.register('hermes', [str(here / 'pythonw.exe'), '-m', 'kakao_mcp'])
    assert not clients.unregister('hermes', only_ours=True).registered


def test_command_line_connects_what_is_installed_and_writes_a_report(homes, monkeypatch, tmp_path, capsys):
    folder = tmp_path / '설치/python'
    folder.mkdir(parents=True)
    (folder / 'pythonw.exe').touch()
    monkeypatch.setattr(clients.sys, 'executable', str(folder / 'python.exe'))
    homes['codex'].write_bytes(b'model = "x"\n')
    report = tmp_path / '결과/연결결과.txt'
    assert clients.main(['--connect', 'all-detected', '--report', str(report)]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown['command'] == [str(folder / 'pythonw.exe'), '-m', 'kakao_mcp']
    assert {row['id']: row['registered'] for row in shown['clients']} == {
        'herdoca': True, 'hermes': True, 'claude-code': False, 'claude-desktop': False, 'codex': True}
    text = report.read_text(encoding='utf-8-sig')
    assert '[연결됨] Herdoca' in text and '[없음] Claude Desktop' in text and 'do not print' not in text
    assert clients.main(['--clients']) == 0
    assert clients.main(['--connect', 'claude-desktop']) == 0
    assert json.loads(homes['claude-desktop'].read_bytes())['mcpServers']['kakaotalkui']['args'] == ['-m', 'kakao_mcp']
    capsys.readouterr()
    assert clients.main(['--disconnect', 'all', '--only-ours']) == 0
    assert not any(row['registered'] for row in json.loads(capsys.readouterr().out)['clients'])
    with pytest.raises(SystemExit):
        clients.main(['--connect', 'notepad'])


def no_txt_program(path):
    """What os.startfile does on a PC where Windows cannot start the program for .txt files."""
    raise OSError(0, 'There are no more endpoints available from the endpoint mapper', None, 1753)


def test_show_puts_the_result_in_a_window_and_never_opens_the_file(homes, monkeypatch, tmp_path, capsys):
    shown = []
    monkeypatch.setattr(clients, '_show', lambda title, text: shown.append((title, text)), raising=False)
    monkeypatch.setattr(clients.os, 'startfile', no_txt_program)
    report = tmp_path / '결과/연결결과.txt'
    assert clients.main(['--clients', '--report', str(report), '--show']) == 0
    assert len(shown) == 1 and '연결 상태' in shown[0][0]
    assert shown[0][1] == report.read_text(encoding='utf-8-sig') and 'Herdoca' in shown[0][1]
    assert clients.main(['--clients', '--show']) == 0
    assert len(shown) == 2 and 'Herdoca' in shown[1][1]
    assert clients.main(['--clients', '--report', str(report)]) == 0
    assert len(shown) == 2


def test_guide_opens_the_file_and_says_where_it_is_when_windows_cannot(monkeypatch, tmp_path):
    folder = tmp_path / '설치/python'
    folder.mkdir(parents=True)
    monkeypatch.setattr(clients.sys, 'executable', str(folder / 'python.exe'))
    guide = tmp_path / '설치/사용안내.txt'
    opened, shown = [], []
    monkeypatch.setattr(clients, '_show', lambda title, text: shown.append((title, text)), raising=False)
    monkeypatch.setattr(clients.os, 'startfile', opened.append)
    assert clients.main(['--guide']) == 0
    assert opened == [guide] and not shown
    monkeypatch.setattr(clients.os, 'startfile', no_txt_program)
    assert clients.main(['--guide']) == 1
    assert len(shown) == 1 and str(guide) in shown[0][1] and '1753' in shown[0][1]


def test_the_server_entry_point_hands_the_guide_request_over(monkeypatch):
    def started(**_):
        raise AssertionError('the MCP server was started instead')

    seen = []
    monkeypatch.setattr(server.app, 'run', started)
    monkeypatch.setattr(clients, 'main', lambda argv: seen.append(argv) or 0)
    monkeypatch.setattr(server.sys, 'argv', ['kakao_mcp', '--guide'])
    with pytest.raises(SystemExit) as stopped:
        server.main()
    assert stopped.value.code == 0 and seen == [['--guide']]


def test_the_server_entry_point_hands_connection_requests_over(monkeypatch):
    seen = []
    monkeypatch.setattr(clients, 'main', lambda argv: seen.append(argv) or 0)
    monkeypatch.setattr(server.sys, 'argv', ['kakao_mcp', '--connect', 'herdoca'])
    with pytest.raises(SystemExit) as stopped:
        server.main()
    assert stopped.value.code == 0 and seen == [['--connect', 'herdoca']]
