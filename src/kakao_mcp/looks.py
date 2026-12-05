"""The pictures the program draws itself: the mark in its states, and the files made of it.

The mark is a chat bubble. On the user's screen it is solid yellow; on the hidden screen it is a ghost of itself
(Windows shows hidden things faded); when KakaoTalk is not running it is grey. A red dot in the corner says
that there are unread messages.

Everything is computed here, pixel by pixel, from the distance to the shape's edge: no picture library is
shipped. The files (button.ico, button.png, the installer's pictures) are written by tools/make_art.py.
"""
import math
import struct
import zlib

YELLOW, YELLOW_TOP, YELLOW_LOW = (254, 229, 0), (255, 236, 61), (252, 210, 0)
AMBER, DEEP = (204, 153, 0), (150, 106, 0)
INK = (43, 29, 24)
GREY, GREY_LINE, GREY_DOT = (146, 146, 150), (104, 104, 108), (92, 92, 96)
RED = (236, 64, 52)

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 256)
WIZARD_SMALL = (55, 69, 83, 110, 138)               # the installer's corner picture at 100, 125, 150, 200, 250 %
WIZARD_PANEL = ((164, 314), (246, 471), (328, 628))  # its side picture at 100, 150, 200 %

# state -> what is painted. Where a value depends on what is behind the picture it is {backdrop: value}.
STATES = {
    'normal': {'fill': None, 'fill_alpha': 1.0,
               'line': AMBER, 'line_alpha': {'dark': 0.0, 'light': 0.9, 'any': 0.55}, 'line_width': (1.0, 40),
               'dots': INK},
    'workspace': {'fill': YELLOW, 'fill_alpha': {'dark': 0.22, 'light': 0.30, 'any': 0.24},
                  'line': {'dark': YELLOW, 'light': DEEP, 'any': AMBER}, 'line_alpha': 1.0, 'line_width': (1.25, 14),
                  'dots': {'dark': YELLOW, 'light': DEEP, 'any': AMBER}},
    'off': {'fill': GREY, 'fill_alpha': 1.0,
            'line': GREY_LINE, 'line_alpha': {'dark': 0.0, 'light': 0.6, 'any': 0.4}, 'line_width': (1.0, 40),
            'dots': GREY_DOT},
}


def _cover(distance):
    """How much of a pixel is inside, from the distance of its middle to the edge (negative inside)."""
    return 0.0 if distance >= 0.5 else 1.0 if distance <= -0.5 else 0.5 - distance


def _round_box(x, y, middle_x, middle_y, half_width, half_height, radius):
    off_x, off_y = abs(x - middle_x) - half_width + radius, abs(y - middle_y) - half_height + radius
    return math.hypot(max(off_x, 0.0), max(off_y, 0.0)) + min(max(off_x, off_y), 0.0) - radius


def _triangle(x, y, corners):
    nearest, sides = float('inf'), []
    for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
        edge_x, edge_y, to_x, to_y = bx - ax, by - ay, x - ax, y - ay
        along = max(0.0, min(1.0, (to_x * edge_x + to_y * edge_y) / (edge_x * edge_x + edge_y * edge_y)))
        nearest = min(nearest, math.hypot(to_x - edge_x * along, to_y - edge_y * along))
        sides.append(edge_x * to_y - edge_y * to_x)
    inside = all(side <= 0 for side in sides) or all(side >= 0 for side in sides)
    return -nearest if inside else nearest


def _over(below, above):
    """One (red, green, blue, alpha 0..1) painted over another."""
    alpha = above[3] + below[3] * (1.0 - above[3])
    if alpha <= 0.0:
        return (0.0, 0.0, 0.0, 0.0)
    keep = below[3] * (1.0 - above[3])
    return tuple((above[i] * above[3] + below[i] * keep) / alpha for i in range(3)) + (alpha,)


class Mark:
    """The bubble at one size: where its parts are, and what colour a point of it has."""

    def __init__(self, state, size, backdrop='any', badge=False):
        look = STATES[state]
        pick = lambda value: value[backdrop] if isinstance(value, dict) else value
        self.size = size
        self.fill, self.fill_alpha = look['fill'], pick(look['fill_alpha'])
        self.line, self.line_alpha = pick(look['line']), pick(look['line_alpha'])
        self.line_width = max(look['line_width'][0], size / look['line_width'][1])
        self.dot_colour, self.dot_alpha = pick(look['dots']), 1.0
        # The body's sides lie on whole pixels, so that a small mark is sharp.
        margin = max(1, round(size / 16))
        self.left, self.right = margin, size - margin
        self.top, self.bottom = max(1, round(size * 0.11)), round(size * 0.79)
        width, height = self.right - self.left, self.bottom - self.top
        self.radius = height * 0.38
        self.blend = size * 0.05
        # The tail's upper side lies well inside the body: the line around the bubble must not follow it.
        inside = max(self.line_width * 2 + 1.5, self.radius * 0.6)
        self.tip = size * 0.015         # how round the tail's point is
        self.tail = [(self.left + width * 0.73, self.bottom - inside),
                     (self.left + width * 0.14, self.bottom - inside),
                     (self.left + width * 0.17 + self.tip * 0.6,
                      min(size - margin * 0.5, self.bottom + height * 0.25) - self.tip * 1.6)]
        dot = max(2, round(size * 0.118))
        gap = dot
        start = (size - 3 * dot - 2 * gap) / 2
        if size <= 20:
            start = round(start)
        dot_top = round((self.top + self.bottom) / 2 - dot / 2)
        self.dots = [(start + index * (dot + gap) + dot / 2, dot_top + dot / 2) for index in range(3)]
        self.dot_radius = dot / 2
        self.badge = None
        if badge:
            radius = max(3.0, size * 0.16)
            self.badge = (size - radius, radius, radius, max(1.0, size / 20))

    def distance(self, x, y):
        """To the bubble's edge, negative inside."""
        body = _round_box(x, y, (self.left + self.right) / 2, (self.top + self.bottom) / 2,
                          (self.right - self.left) / 2, (self.bottom - self.top) / 2, self.radius)
        if body > self.size:
            return body
        tail = _triangle(x, y, self.tail) - self.tip
        near = max(self.blend - abs(body - tail), 0.0) / self.blend       # the two run into each other softly
        return min(body, tail) - near * near * self.blend * 0.25

    def colour(self, x, y):
        """(red, green, blue, alpha 0..1) at a point; x and y in pixels of this size."""
        distance = self.distance(x, y)
        shape = _cover(distance)
        result = (0.0, 0.0, 0.0, 0.0)
        if shape > 0.0:
            if self.fill is None:
                down = min(1.0, max(0.0, (y - self.top) / (self.bottom - self.top)))
                fill = tuple(a + (b - a) * down for a, b in zip(YELLOW_TOP, YELLOW_LOW))
            else:
                fill = self.fill
            result = fill + (self.fill_alpha * shape,)
            line = self.line_alpha * (shape - _cover(distance + self.line_width))
            if line > 0.0:
                result = _over(result, self.line + (line,))
            for dot_x, dot_y in self.dots:
                dot = _cover(math.hypot(x - dot_x, y - dot_y) - self.dot_radius) * shape * self.dot_alpha
                if dot > 0.0:
                    result = _over(result, self.dot_colour + (dot,))
        if self.badge:
            badge_x, badge_y, radius, gap = self.badge
            far = math.hypot(x - badge_x, y - badge_y)
            cut = _cover(far - radius - gap)
            if cut > 0.0:
                result = result[:3] + (result[3] * (1.0 - cut),)
                result = _over(result, RED + (_cover(far - radius),))
        return result


def _bytes(colour):
    red, green, blue, alpha = colour
    return bytes((int(blue + 0.5), int(green + 0.5), int(red + 0.5), int(alpha * 255 + 0.5)))


def mark(state, size, backdrop='any', badge=False):
    """The mark as size x size pixels: blue, green, red, alpha (not multiplied in); the top row first.
    backdrop: 'dark' or 'light' for what is behind it (the taskbar), 'any' when that is not known (a file)."""
    drawn = Mark(state, size, backdrop, badge)
    return b''.join(_bytes(drawn.colour(x + 0.5, y + 0.5)) for y in range(size) for x in range(size))


def tile(size, background=(255, 255, 255)):
    """The mark on a square of one colour (the installer's corner picture)."""
    inner = round(size * 0.74)
    drawn, offset = Mark('normal', inner, 'light'), (size - inner) / 2
    paper = tuple(float(part) for part in background) + (1.0,)
    return b''.join(_bytes(_over(paper, drawn.colour(x + 0.5 - offset, y + 0.5 - offset)))
                    for y in range(size) for x in range(size))


def panel(width, height):
    """The installer's side picture: the ghost of the bubble behind, the bubble itself in front."""
    ghost_size, front_size = round(width * 1.12), round(width * 0.64)
    ghost, front = Mark('workspace', ghost_size, 'dark'), Mark('normal', front_size, 'dark')
    ghost.line_alpha, ghost.fill_alpha, ghost.dot_alpha = 0.42, 0.07, 0.42
    ghost_at = (-width * 0.30, height * 0.17)
    front_at = (width * 0.25, height * 0.50)
    shadow_shift, shadow_soft = width * 0.03, width * 0.09
    top, low = (54, 37, 31), (29, 20, 17)
    rows = []
    for y in range(height):
        down = y / (height - 1)
        paper = tuple(a + (b - a) * down for a, b in zip(top, low)) + (1.0,)
        for x in range(width):
            point_x, point_y = x + 0.5, y + 0.5
            colour = _over(paper, ghost.colour(point_x - ghost_at[0], point_y - ghost_at[1]))
            shade = front.distance(point_x - front_at[0], point_y - front_at[1] - shadow_shift)
            if shade < shadow_soft:
                depth = min(1.0, (shadow_soft - shade) / (2 * shadow_soft))
                colour = _over(colour, (0.0, 0.0, 0.0, 0.42 * depth * depth))
            rows.append(_bytes(_over(colour, front.colour(point_x - front_at[0], point_y - front_at[1]))))
    return b''.join(rows)


# ---------------------------------------------------------------- the files

def icon_bits(pixels, size):
    """What Windows makes an icon from: a header, the rows bottom first, and an (empty) mask."""
    rows = [pixels[at:at + size * 4] for at in range(0, len(pixels), size * 4)]
    header = struct.pack('<IiiHHIIiiII', 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    return header + b''.join(reversed(rows)) + bytes(((size + 31) // 32) * 4 * size)


def png(pixels, width, height):
    rows = bytearray()
    for y in range(height):
        row = bytearray(pixels[y * width * 4:(y + 1) * width * 4])
        row[0::4], row[2::4] = row[2::4], row[0::4]
        rows += b'\x00' + row

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))

    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(bytes(rows), 9)) + chunk(b'IEND', b''))


def bmp(pixels, width, height, background=(255, 255, 255)):
    """A 24-bit .bmp; what is see-through shows the background."""
    pad = bytes(-width * 3 % 4)
    rows = []
    for y in range(height - 1, -1, -1):
        row = bytearray()
        for at in range(y * width * 4, (y + 1) * width * 4, 4):
            blue, green, red, alpha = pixels[at:at + 4]
            row += bytes((part * alpha + back * (255 - alpha) + 127) // 255
                         for part, back in zip((blue, green, red), reversed(background)))
        rows.append(bytes(row) + pad)
    data = b''.join(rows)
    return (b'BM' + struct.pack('<IHHI', 54 + len(data), 0, 0, 54)
            + struct.pack('<IiiHHIIiiII', 40, width, height, 1, 24, 0, len(data), 2835, 2835, 0, 0) + data)


def ico(sizes=ICON_SIZES):
    """The .ico the shortcuts and the installer show: the bubble as it is on the user's screen."""
    pictures = []
    for size in sizes:
        pixels = mark('normal', size)
        pictures.append(png(pixels, size, size) if size >= 256 else icon_bits(pixels, size))
    offset, entries = 6 + 16 * len(pictures), b''
    for size, picture in zip(sizes, pictures):
        entries += struct.pack('<BBBBHHII', size % 256, size % 256, 0, 0, 1, 32, len(picture), offset)
        offset += len(picture)
    return struct.pack('<HHH', 0, 1, len(pictures)) + entries + b''.join(pictures)
