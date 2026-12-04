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
            assert started is not None and started.group(1) in ('{#Python}', '{uninstallexe}'), line


def test_the_connection_result_is_a_page_of_the_wizard():
    text = SCRIPT.read_text(encoding='utf-8-sig')
    assert '[Code]' in text, 'the script has no page for the connection result'
    code = text.split('[Code]', 1)[1]
    assert 'CreateOutputMsgMemoPage(wpInfoAfter' in code and "LoadStringsFromFile(ExpandConstant('{#Report}')" in code
    assert "WizardIsTaskSelected('connect')" in code
