"""The program's own copy of pythonw.exe (tools/brand_exe.py): another name, description and icon.

Windows names a program's notices and its taskbar button after the .exe they come from, so what this program
shows would be called "Python" and carry Python's icon.
"""
import sys
from pathlib import Path

import pytest
import win32api

from kakao_mcp import looks

TOOLS = Path(__file__).resolve().parent.parent / 'tools'
PYTHONW = Path(sys.base_prefix) / 'pythonw.exe'


@pytest.fixture
def brand_exe(monkeypatch):
    monkeypatch.syspath_prepend(str(TOOLS))
    import brand_exe
    return brand_exe


@pytest.fixture
def made(brand_exe, tmp_path):
    return brand_exe.brand(PYTHONW, tmp_path / 'KakaoTalkWorkspace.exe', looks.ico(), description='카카오톡 Workspace',
                           product='KakaoTalkUI MCP', version='1.4.0')


def said(path, name):
    language, page = win32api.GetFileVersionInfo(str(path), '\\VarFileInfo\\Translation')[0]
    return win32api.GetFileVersionInfo(str(path), f'\\StringFileInfo\\{language:04x}{page:04x}\\{name}')


def test_the_copy_says_its_own_name_and_where_it_came_from(made):
    assert said(made, 'FileDescription') == '카카오톡 Workspace'
    assert said(made, 'ProductName') == 'KakaoTalkUI MCP' and said(made, 'ProductVersion') == '1.4.0'
    assert said(made, 'OriginalFilename') == 'pythonw.exe'           # it is Python's program under another name, and says so
    assert 'Python' in said(made, 'Comments') and said(made, 'LegalCopyright') == said(PYTHONW, 'LegalCopyright')
    fixed = win32api.GetFileVersionInfo(str(made), '\\')
    assert (fixed['FileVersionMS'] >> 16, fixed['FileVersionMS'] & 0xFFFF, fixed['FileVersionLS'] >> 16) == (1, 4, 0)


def test_the_copy_shows_the_mark_and_none_of_pythons_icons(brand_exe, made):
    groups, pictures = brand_exe.icons_in(made)
    assert groups == [1] and pictures == list(range(1, len(looks.ICON_SIZES) + 1))
    before, _ = brand_exe.icons_in(PYTHONW)
    assert before                                                     # there was something to take out


def test_the_copy_is_the_same_program(brand_exe, made):
    # Only what Windows shows of it differs: the code is pythonw's, byte for byte.
    ours, theirs = brand_exe.sections(made), brand_exe.sections(PYTHONW)
    assert set(ours) == set(theirs) and '.text' in ours
    for name in ours:
        if name != '.rsrc':
            assert ours[name] == theirs[name], name


def test_the_copy_carries_no_signature_that_no_longer_fits(brand_exe, made):
    # Python's signature is for Python's file. A changed file with the old signature looks tampered with.
    assert not brand_exe.signatures(made)


def test_the_source_is_left_as_it_was(brand_exe, tmp_path):
    before = PYTHONW.read_bytes()
    brand_exe.brand(PYTHONW, tmp_path / 'x.exe', looks.ico(), description='x', product='x', version='1.0.0')
    assert PYTHONW.read_bytes() == before


def test_the_name_is_the_one_the_program_looks_for(brand_exe):
    from kakao_mcp import dialogs
    assert brand_exe.version_numbers('1.4.0') == (1, 4, 0, 0) and brand_exe.version_numbers('2.10') == (2, 10, 0, 0)
    assert dialogs.PROGRAM == 'KakaoTalkWorkspace.exe'
