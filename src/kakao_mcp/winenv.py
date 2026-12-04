"""MCP hosts start servers with a trimmed environment. Put back the Windows basics before anything else runs.

Without SystemRoot or a temp folder the PowerShell worker cannot start or compile its helpers,
and paths under the user's profile come out empty.
"""
import ctypes
import os
import tempfile
from ctypes import wintypes

_PROFILE, _DOCUMENTS, _APPDATA, _LOCAL_APPDATA = 0x28, 0x05, 0x1A, 0x1C


def known_folder(csidl: int) -> str:
    """A per-user folder straight from Windows (follows OneDrive and other redirections)."""
    buffer = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
    if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buffer) == 0:
        return buffer.value
    return ''


def documents_folder() -> str:
    return known_folder(_DOCUMENTS) or os.path.join(os.environ.get('USERPROFILE', ''), 'Documents')


def _windows_directory() -> str:
    buffer = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
    if ctypes.windll.kernel32.GetWindowsDirectoryW(buffer, len(buffer)):
        return buffer.value
    return r'C:\Windows'


def ensure() -> None:
    root = os.environ.get('SystemRoot') or os.environ.get('WINDIR') or _windows_directory()
    basics = {
        'SystemRoot': root,
        'WINDIR': root,
        'SystemDrive': root[:2],
        'ComSpec': os.path.join(root, 'System32', 'cmd.exe'),
        'USERPROFILE': known_folder(_PROFILE),
        'APPDATA': known_folder(_APPDATA),
        'LOCALAPPDATA': known_folder(_LOCAL_APPDATA),
    }
    for key, value in basics.items():
        if value and not os.environ.get(key):
            os.environ[key] = value
    temp = os.environ.get('TEMP') or os.environ.get('TMP')
    if not temp or not os.path.isdir(temp):
        temp = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Temp')
        if not os.path.isdir(temp):
            temp = tempfile.gettempdir()
    for key in ('TEMP', 'TMP'):
        if not os.environ.get(key) or not os.path.isdir(os.environ[key]):
            os.environ[key] = temp
