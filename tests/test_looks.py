"""The pictures the program draws itself: the mark (a chat bubble) in its states, and the files made of it."""
import struct
import zlib
from pathlib import Path

import pytest

from kakao_mcp import looks


def at(pixels, size, x, y):
    """(red, green, blue, alpha) of one pixel; rows come top first."""
    blue, green, red, alpha = pixels[(y * size + x) * 4:(y * size + x) * 4 + 4]
    return red, green, blue, alpha


@pytest.mark.parametrize('size', [16, 20, 24, 32, 48, 64])
def test_the_mark_is_a_square_picture_with_see_through_corners(size):
    pixels = looks.mark('normal', size)
    assert len(pixels) == size * size * 4
    for x, y in ((0, 0), (size - 1, 0), (size - 1, size - 1)):
        assert at(pixels, size, x, y)[3] == 0
    red, green, blue, alpha = at(pixels, size, size // 2, size // 5)       # the body, above the dots
    assert alpha == 255 and red > 240 and green > 200 and blue < 90         # yellow


@pytest.mark.parametrize('size', [16, 20, 24, 32])
def test_small_marks_have_sharp_sides(size):
    # In the notification area a soft edge looks out of focus: the body's sides end on whole pixels.
    pixels = looks.mark('normal', size, backdrop='dark')
    middle = size * 2 // 5
    margin = next(x for x in range(size) if at(pixels, size, x, middle)[3])
    assert at(pixels, size, margin, middle)[3] == 255
    assert at(pixels, size, size - 1 - margin, middle)[3] == 255
    assert at(pixels, size, size - margin, middle)[3] == 0


def test_the_dots_are_dark_and_in_the_middle_of_the_body():
    size = 32
    pixels = looks.mark('normal', size)
    rows = [y for y in range(size) for x in range(size) if at(pixels, size, x, y)[3] == 255 and sum(at(pixels, size, x, y)[:3]) < 150]
    columns = [x for y in range(size) for x in range(size) if at(pixels, size, x, y)[3] == 255 and sum(at(pixels, size, x, y)[:3]) < 150]
    assert rows and min(rows) > size // 4 and max(rows) < size * 2 // 3
    assert min(columns) + max(columns) == size - 1                          # the three dots sit evenly left and right


def test_hidden_kakaotalk_is_a_ghost_of_the_same_shape():
    # Windows shows hidden things faded. The line around it stays, so that the shape is still seen.
    size = 32
    here, ghost = looks.mark('normal', size, backdrop='dark'), looks.mark('workspace', size, backdrop='dark')

    def box(pixels):
        solid = [(x, y) for y in range(size) for x in range(size) if at(pixels, size, x, y)[3] >= 128]
        return min(x for x, _ in solid), min(y for _, y in solid), max(x for x, _ in solid), max(y for _, y in solid)

    assert box(here) == box(ghost)
    assert 20 < at(ghost, size, size // 2, size * 9 // 32)[3] < 110          # inside, between the line and the dots: faded
    edge = next(x for x in range(size) if at(ghost, size, x, size * 2 // 5)[3])
    assert at(ghost, size, edge, size * 2 // 5)[3] == 255                    # the line: not faded


def test_kakaotalk_that_is_not_running_is_grey():
    red, green, blue, alpha = at(looks.mark('off', 32), 32, 16, 6)
    assert alpha == 255 and abs(red - green) < 6 and abs(green - blue) < 6


def test_the_line_of_the_ghost_is_seen_on_a_light_and_on_a_dark_taskbar():
    size = 32
    edge = lambda pixels: next(at(pixels, size, x, 12) for x in range(size) if at(pixels, size, x, 12)[3])
    dark, light = edge(looks.mark('workspace', size, backdrop='dark')), edge(looks.mark('workspace', size, backdrop='light'))
    assert sum(dark[:3]) > 430                                               # bright on a dark taskbar
    assert sum(light[:3]) < 330                                              # dark on a light one


def test_unread_messages_put_a_red_dot_in_the_corner():
    size = 32
    plain, dotted = looks.mark('workspace', size), looks.mark('workspace', size, badge=True)
    red, green, blue, alpha = at(dotted, size, size - 5, 4)
    assert alpha == 255 and red > 200 and green < 110 and blue < 110
    assert at(plain, size, size - 5, 4) != at(dotted, size, size - 5, 4)
    assert at(plain, size, 4, size // 2) == at(dotted, size, 4, size // 2)   # the rest is the same picture


def test_an_unknown_state_is_refused():
    with pytest.raises(KeyError):
        looks.mark('sideways', 16)


def test_icon_bits_are_what_windows_makes_an_icon_from():
    size = 20
    pixels = looks.mark('normal', size)
    data = looks.icon_bits(pixels, size)
    header = struct.unpack('<IiiHH', data[:16])
    assert header == (40, size, size * 2, 1, 32)
    assert len(data) == 40 + size * size * 4 + ((size + 31) // 32) * 4 * size
    assert data[40:40 + size * 4] == pixels[(size - 1) * size * 4:]          # the bottom row comes first


def test_a_png_holds_the_same_pixels():
    size = 16
    pixels = looks.mark('normal', size)
    data = looks.png(pixels, size, size)
    assert data[:8] == b'\x89PNG\r\n\x1a\n'
    assert struct.unpack('>II', data[16:24]) == (size, size) and data[24:26] == b'\x08\x06'
    length = struct.unpack('>I', data[33:37])[0]
    rows = zlib.decompress(data[41:41 + length])
    first = rows[1:1 + size * 4]
    assert first == b''.join(bytes((pixels[i + 2], pixels[i + 1], pixels[i], pixels[i + 3])) for i in range(0, size * 4, 4))


def test_the_icon_file_holds_every_size_windows_asks_for():
    data = looks.ico()
    assert data[:4] == b'\x00\x00\x01\x00' and int.from_bytes(data[4:6], 'little') == len(looks.ICON_SIZES)
    assert set(looks.ICON_SIZES) >= {16, 20, 24, 32, 48, 256}
    for index, size in enumerate(looks.ICON_SIZES):
        entry = data[6 + index * 16:22 + index * 16]
        length, offset = int.from_bytes(entry[8:12], 'little'), int.from_bytes(entry[12:16], 'little')
        assert entry[0] == size % 256 and entry[1] == size % 256
        picture = data[offset:offset + length]
        if size >= 256:
            assert picture[:8] == b'\x89PNG\r\n\x1a\n'                      # the way Windows wants the big one
        else:
            assert picture == looks.icon_bits(looks.mark('normal', size), size)


def test_the_files_kept_next_to_the_program_are_the_drawn_ones():
    # tools/make_art.py writes them; the installer's shortcuts and wizard point to these files.
    root = Path(looks.__file__).resolve().parents[2]
    assert Path(looks.__file__).with_name('button.ico').read_bytes() == looks.ico()

    # The picture Windows shows on notices (a .png: it does not take an .ico there).
    assert Path(looks.__file__).with_name('button.png').read_bytes() == looks.png(looks.mark('normal', 256), 256, 256)
    for size in looks.WIZARD_SMALL:
        small = root / 'installer' / f'wizard-small-{size}.bmp'
        assert small.read_bytes() == looks.bmp(looks.tile(size), size, size)
    for width, height in looks.WIZARD_PANEL:
        assert (root / 'installer' / f'wizard-panel-{width}.bmp').stat().st_size == 54 + (width * 3 + (-width * 3 % 4)) * height


def test_a_bmp_is_flat_on_its_background():
    size = 8
    pixels = bytes((0, 0, 255, 255)) * (size * size // 2) + bytes(4) * (size * size // 2)      # red above, nothing below
    data = looks.bmp(pixels, size, size, background=(255, 255, 255))
    assert data[:2] == b'BM' and struct.unpack('<iiHH', data[18:30]) == (size, size, 1, 24)
    offset = struct.unpack('<I', data[10:14])[0]
    assert data[offset:offset + 3] == b'\xff\xff\xff'                        # bottom row first: the background
    assert data[-size * 3:][:3] == b'\x00\x00\xff'                           # top row last: red
