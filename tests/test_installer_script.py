"""What the setup script may start: nothing that depends on the PC's program for a file type.

Setup once opened the connection report as a .txt file when it finished. On a PC where Windows could not
start the program for .txt files it ended with "ShellExecuteEx failed; code 1753" although the install was fine.
"""
import re
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / 'installer' / 'KakaoTalkUI-MCP.iss'


def entries(text, section):
    body = re.search(rf'^\[{section}\]\s*$(.*?)(?=^\[|\Z)', text, re.S | re.M)
    assert body is not None, section
    return [line.strip() for line in body.group(1).splitlines() if line.strip() and not line.strip().startswith(';')]


def test_setup_and_the_shortcuts_start_only_this_program():
    text = SCRIPT.read_text(encoding='utf-8-sig')
    for section in ('Run', 'Icons', 'UninstallRun'):
        for line in entries(text, section):
            flags = re.search(r'Flags:\s*([^;]*)', line)
            assert 'shellexec' not in (flags.group(1) if flags else ''), line
            started = re.search(r'Filename:\s*"([^"]*)"', line)
            assert started is not None and started.group(1) in ('{#Python}', '{#Workspace}', '{uninstallexe}'), line
    assert r'#define Python "{app}\python\pythonw.exe"' in text
    assert r'#define Workspace "{app}\python\KakaoTalkWorkspace.exe"' in text


def test_what_shows_a_window_of_its_own_runs_under_the_programs_name():
    # Windows names notices and taskbar buttons after the program file: pythonw.exe would make them "Python".
    text = SCRIPT.read_text(encoding='utf-8-sig')
    shown = [line for section in ('Run', 'Icons') for line in entries(text, section)
             if re.search(r'--tray|--workspace (toggle|settings|resume)', line)]
    assert len(shown) >= 5
    for line in shown:
        assert 'Filename: "{#Workspace}"' in line, line


def test_the_workspace_is_on_unless_the_user_unticks_it():
    text = SCRIPT.read_text(encoding='utf-8-sig')
    task = [line for line in entries(text, 'Tasks') if line.startswith('Name: "workspace"')]
    assert len(task) == 1 and 'unchecked' not in task[0]
    # What the page says is written, both ways: unticked has to be written too, now that nothing written means on.
    said = {re.search(r'--workspace use (\w+)', line).group(1): line for line in entries(text, 'Run') if '--workspace use ' in line}
    assert sorted(said) == ['hidden', 'normal']
    assert re.search(r'Tasks:\s*workspace\b', said['hidden']) and re.search(r'Tasks:\s*not workspace\b', said['normal'])
    # An update nobody watches does not undo what the settings window says; a page somebody sees shows what is set.
    code = text.split('[Code]', 1)[1]
    for line in said.values():
        assert 'Check: ApplyScreen' in line, line
    assert 'function ApplyScreen' in code and 'WizardSilent' in code
    assert "WizardSelectTasks('!workspace')" in code and 'wpSelectTasks' in code
    # It looks where the program keeps the setting (workspace.state_file: LOCALAPPDATA of the process).
    assert "GetEnv('LOCALAPPDATA')" in code and r"'\KakaoTalkUI-MCP\settings.json'" in code


def test_the_connection_result_is_a_page_of_the_wizard():
    text = SCRIPT.read_text(encoding='utf-8-sig')
    assert '[Code]' in text, 'the script has no page for the connection result'
    code = text.split('[Code]', 1)[1]
    assert 'CreateOutputMsgMemoPage(wpInfoAfter' in code and "LoadStringsFromFile(ExpandConstant('{#Report}')" in code
    assert "WizardIsTaskSelected('connect')" in code
