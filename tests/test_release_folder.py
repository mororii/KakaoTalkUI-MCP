"""The hand-over folder (tools/make_release_folder.py) takes the source git takes.

A note that is kept out of git on this PC (.git/info/exclude) must not go to the shared folder either.
"""
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / 'tools'


@pytest.fixture
def tool(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(TOOLS))
    import make_release_folder

    for name in ('README.md', 'dev/kept.py', 'dev/local-note.md', 'dev/private/names.json', 'build/out.txt',
                 'src/old.pyc'):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('x', encoding='utf-8')
    monkeypatch.setattr(make_release_folder, 'ROOT', tmp_path)
    return make_release_folder


def names(tool):
    return sorted(path.relative_to(tool.ROOT).as_posix() for path in tool.source_files())


def test_a_file_git_leaves_out_is_not_copied(tool, monkeypatch):
    monkeypatch.setattr(tool, 'git_takes', lambda: {'README.md', 'dev/kept.py', 'build/out.txt'})
    assert names(tool) == ['README.md', 'dev/kept.py']


def test_outside_a_git_checkout_only_build_output_and_private_files_are_left_out(tool, monkeypatch):
    monkeypatch.setattr(tool, 'git_takes', lambda: None)
    assert names(tool) == ['README.md', 'dev/kept.py', 'dev/local-note.md']
