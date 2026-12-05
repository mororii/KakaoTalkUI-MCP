"""A copy of Python's windowless program under this program's name: what Windows shows of it is ours.

Windows names a program's notices and its taskbar button after the .exe they come from, and gives them that
file's icon. The windows of this program (the button next to the clock, the view, the settings) would be called
"Python" and carry Python's icon. So the bundle gets a second pythonw.exe that differs in three things only: the
words Windows reads about it (name, description, version), its icon, and Python's signature, which is taken off
because it no longer fits a changed file. The program code is Python's, byte for byte, and the file says where it
came from (OriginalFilename, Comments, Python's copyright line).

    brand(source, target, icon, description=..., product=..., version=...)

tools/build_bundle.py calls it. Needs pywin32.
"""
import ctypes
import shutil
import struct
from ctypes import wintypes
from pathlib import Path

import pywintypes
import win32api

ICON, GROUP, VERSION = 3, 14, 16        # kinds of resources: one icon picture, a set of them, the words about the file
KOREAN, ENGLISH, UNICODE = 0x0412, 0x0409, 1200
SAID = ('ProductName', 'FileVersion', 'LegalCopyright')


def version_numbers(text):
    """'1.4.0' -> (1, 4, 0, 0)"""
    numbers = [int(part) for part in text.split('.')[:4]]
    return tuple(numbers + [0] * (4 - len(numbers)))


# ---------------------------------------------------------------- reading a program file

def _layout(data):
    start, = struct.unpack_from('<I', data, 0x3C)
    if data[start:start + 4] != b'PE\0\0':
        raise ValueError('not a Windows program file')
    count, = struct.unpack_from('<H', data, start + 6)
    optional_size, = struct.unpack_from('<H', data, start + 20)
    optional = start + 24
    wide = struct.unpack_from('<H', data, optional)[0] == 0x20B         # a 64-bit program
    return {'checksum': optional + 64, 'signature': optional + (112 if wide else 96) + 4 * 8,
            'sections': optional + optional_size, 'count': count}


def sections(path):
    """{name: bytes} of the parts of a program file as they are on disk ('.text' is its code)."""
    data = Path(path).read_bytes()
    at, found = _layout(data), {}
    for index in range(at['count']):
        row = at['sections'] + 40 * index
        size, start = struct.unpack_from('<II', data, row + 16)
        found[data[row:row + 8].rstrip(b'\0').decode('ascii')] = data[start:start + size]
    return found


def signatures(path):
    """(where, how long) the signature in a program file is; None when it carries none."""
    data = Path(path).read_bytes()
    where, size = struct.unpack_from('<II', data, _layout(data)['signature'])
    return (where, size) if size else None


def _resources(path, kinds):
    """[(kind, name, language)] of the resources of those kinds."""
    module = win32api.LoadLibraryEx(str(path), 0, 0x00000002)       # as data: nothing of it runs
    found = []
    try:
        for kind in kinds:
            try:
                names = win32api.EnumResourceNames(module, kind)
            except pywintypes.error:
                continue                                            # none of that kind
            for name in names:
                found += [(kind, name, language) for language in win32api.EnumResourceLanguages(module, kind, name)]
    finally:
        win32api.FreeLibrary(module)
    return found


def icons_in(path):
    """(the names of the icon sets, the names of the icon pictures) in a program file."""
    found = _resources(path, (GROUP, ICON))
    return (sorted({name for kind, name, _ in found if kind == GROUP}, key=str),
            sorted({name for kind, name, _ in found if kind == ICON}, key=str))


def _said(path):
    """What a program file says about itself, in its first language."""
    try:
        language, page = win32api.GetFileVersionInfo(str(path), '\\VarFileInfo\\Translation')[0]
        return {name: win32api.GetFileVersionInfo(str(path), f'\\StringFileInfo\\{language:04x}{page:04x}\\{name}') or ''
                for name in SAID}
    except (pywintypes.error, IndexError, TypeError):
        return dict.fromkeys(SAID, '')


# ---------------------------------------------------------------- writing one

def _unsign(path):
    """Take the signature off: it was made for the file as Python shipped it."""
    data = bytearray(path.read_bytes())
    entry = _layout(data)['signature']
    where, size = struct.unpack_from('<II', data, entry)
    if size:
        struct.pack_into('<II', data, entry, 0, 0)
        if where and where + size >= len(data) - 8:     # it is the end of the file, where signing puts it
            del data[where:]
        path.write_bytes(data)


def _sum(path):
    """The check number in the file's head, for the file as it is now."""
    in_head, real = wintypes.DWORD(), wintypes.DWORD()
    if ctypes.WinDLL('imagehlp').MapFileAndCheckSumW(str(path), ctypes.byref(in_head), ctypes.byref(real)) == 0:
        data = bytearray(path.read_bytes())
        struct.pack_into('<I', data, _layout(data)['checksum'], real.value)
        path.write_bytes(data)


def _icon_parts(icon):
    """An .ico file as resources: (its pictures, the list of them that goes with them)."""
    _, kind, count = struct.unpack_from('<HHH', icon, 0)
    if kind != 1 or not count:
        raise ValueError('not an .ico file')
    pictures, group = [], struct.pack('<HHH', 0, 1, count)
    for index in range(count):
        row = 6 + 16 * index
        size, start = struct.unpack_from('<II', icon, row + 8)
        pictures.append(icon[start:start + size])
        group += icon[row:row + 12] + struct.pack('<H', index + 1)      # the same line, with the picture's name for its place
    return pictures, group


def _pad(data):
    return data + b'\0' * (-len(data) % 4)


def _node(key, value=b'', children=(), letters=None):
    """One piece of a version resource: its lengths, its name, its value, the pieces inside it. letters: for a
    value that is text, how many letters with the closing zero (0 for a piece that only holds others)."""
    data = _pad(b'\0' * 6 + (key + '\0').encode('utf-16-le')) + value
    for child in children:
        data = _pad(data) + child
    return struct.pack('<HHH', len(data), len(value) if letters is None else letters, 0 if letters is None else 1) + data[6:]


def _text(key, text):
    return _node(key, (text + '\0').encode('utf-16-le'), letters=len(text) + 1)


def version_block(numbers, tables):
    """The words about a file as Windows wants them. tables: [(language, {name: text})]."""
    high, low = (numbers[0] << 16) | numbers[1], (numbers[2] << 16) | numbers[3]
    fixed = struct.pack('<13I', 0xFEEF04BD, 0x00010000, high, low, high, low, 0x3F, 0, 0x00040004, 1, 0, 0, 0)
    strings = _node('StringFileInfo', letters=0, children=[
        _node(f'{language:04x}{UNICODE:04x}', letters=0, children=[_text(name, text) for name, text in words.items()])
        for language, words in tables])
    languages = _node('VarFileInfo', letters=0, children=[
        _node('Translation', b''.join(struct.pack('<HH', language, UNICODE) for language, _ in tables))])
    return _node('VS_VERSION_INFO', fixed, children=[strings, languages])


def brand(source, target, icon, *, description, product, version, english=None):
    """Write target: source under another name, with these words about it and this icon (the bytes of an .ico
    file). english: the description for a Windows that is not Korean. Returns target."""
    source, target = Path(source), Path(target)
    theirs = _said(source)
    shutil.copyfile(source, target)
    _unsign(target)
    words = {'CompanyName': product, 'FileDescription': description, 'FileVersion': version, 'InternalName': target.stem,
             'LegalCopyright': theirs['LegalCopyright'], 'OriginalFilename': source.name, 'ProductName': product,
             'ProductVersion': version,
             'Comments': f"{theirs['ProductName']} {theirs['FileVersion']}'s {source.name} under another name, with another "
                         'description and icon. Its program code is unchanged.'}
    tables = [(KOREAN, words)] + ([(ENGLISH, dict(words, FileDescription=english))] if english else [])
    old = _resources(target, (ICON, GROUP, VERSION))
    pictures, group = _icon_parts(icon)
    update = win32api.BeginUpdateResource(str(target), False)
    try:
        for kind, name, language in old:
            win32api.UpdateResource(update, kind, name, None, language)
        for name, picture in enumerate(pictures, 1):
            win32api.UpdateResource(update, ICON, name, picture, 0)
        win32api.UpdateResource(update, GROUP, 1, group, 0)
        win32api.UpdateResource(update, VERSION, 1, version_block(version_numbers(version), tables), 0)
    except BaseException:
        win32api.EndUpdateResource(update, True)
        raise
    win32api.EndUpdateResource(update, False)
    _sum(target)
    return target
