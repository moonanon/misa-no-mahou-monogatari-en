"""Drawing on the pixel plane of a TIM: pixel-font and TrueType lettering, erasing and filling. Used by english_gfx.py and
signs.py."""

import struct
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from tim import rgba

FONTS = Path(__file__).resolve().parents[2] / 'src' / 'font'
# 3x5 capitals (M, W: 5 wide, N: 4 wide), 1 = ink
FONT = {
    'S': ['111', '100', '111', '001', '111'], 'U': ['101', '101', '101', '101', '111'],
    'N': ['1001', '1101', '1011', '1001', '1001'], 'M': ['10001', '11011', '10101', '10001', '10001'],
    'O': ['111', '101', '101', '101', '111'], 'T': ['111', '010', '010', '010', '010'],
    'E': ['111', '100', '110', '100', '111'], 'W': ['10001', '10001', '10101', '11011', '10001'],
    'D': ['110', '101', '101', '101', '110'], 'H': ['101', '101', '111', '101', '101'],
    'F': ['111', '100', '110', '100', '100'], 'R': ['110', '101', '110', '101', '101'],
    'I': ['111', '010', '010', '010', '111'], 'A': ['010', '101', '111', '101', '101'],
    '/': ['001', '001', '010', '100', '100'],
}


class Pixels:
    """The pixel plane of one 4-, 8- or 16-bit TIM: palette indices, or 15-bit colours for 16 bpp."""

    def __init__(self, t: dict):
        self.t, self.bpp = t, t['bpp']
        self.w, self.h, self.vw = t['w'], t['h'], t['vw']
        d = t['data']
        self.px = []
        for y in range(self.h):
            row = d[y * self.vw * 2:(y + 1) * self.vw * 2]
            if self.bpp == 16:
                self.px.append(list(struct.unpack(f'<{self.vw}H', row)))
            else:
                self.px.append(list(row) if self.bpp == 8 else [n for b in row for n in (b & 15, b >> 4)])
        self.pal = [rgba(v) for v in t['clut'][4]] if self.bpp < 16 else None

    def data(self) -> bytes:
        out = bytearray()
        for row in self.px:
            if self.bpp == 16:
                out += struct.pack(f'<{len(row)}H', *row)
            elif self.bpp == 8:
                out += bytes(row)
            else:
                out += bytes(row[i] | row[i + 1] << 4 for i in range(0, len(row), 2))
        return bytes(out)

    def rgb(self, x: int, y: int):
        """Colour at (x, y), or None where the pixel is transparent."""
        c = rgba(self.px[y][x]) if self.bpp == 16 else self.pal[self.px[y][x]]
        return None if c[3] == 0 else c[:3]

    def nearest(self, c, cands=None) -> int:
        """Pixel value for colour c: the nearest opaque palette entry (among cands), or the 15-bit colour."""
        if self.bpp == 16:
            r, g, b = (min(31, max(0, round(v * 31 / 255))) for v in c)
            return (r | g << 5 | b << 10) or 0x0421
        best, bi = None, 0
        for i in (cands if cands is not None else range(len(self.pal))):
            q = self.pal[i]
            if q[3] == 0:
                continue
            d = (q[0] - c[0]) ** 2 * 3 + (q[1] - c[1]) ** 2 * 4 + (q[2] - c[2]) ** 2 * 2
            if best is None or d < best:
                best, bi = d, i
        return bi

    def fill(self, x0: int, y0: int, x1: int, y1: int, v: int = 0) -> None:
        for y in range(y0, y1):
            for x in range(x0, x1):
                self.px[y][x] = v

    def stamp(self, cells: set, ink: int, edge: int) -> None:
        """Draw a set of (x, y) ink cells with a 1 px outline."""
        for (px, py) in cells:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if (px + dx, py + dy) not in cells:
                        self.px[py + dy][px + dx] = edge
        for (px, py) in cells:
            self.px[py][px] = ink

    def text(self, x: int, y: int, s: str, ink: int, edge: int) -> int:
        """Draw s with a 1 px outline, top-left of the letters at (x, y); returns the width."""
        cells, cx = set(), x
        for ch in s:
            g = FONT[ch]
            for gy, row in enumerate(g):
                for gx, c in enumerate(row):
                    if c == '1':
                        cells.add((cx + gx, y + gy))
            cx += len(g[0]) + 1
        for (px, py) in cells:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if (px + dx, py + dy) not in cells:
                        self.px[py + dy][px + dx] = edge
        for (px, py) in cells:
            self.px[py][px] = ink
        return cx - 1 - x


def width(s: str) -> int:
    return sum(len(FONT[c][0]) + 1 for c in s) - 1


SS = 4  # supersampling for the TrueType lettering


def layers(s: str, font: str, size: float, edge: float = 0, track: float = 0, wght: int = 0, angle: float = 0,
           stretch: float = 1):
    """Ink and ink+outline coverage of s at 1x as two 'L' images of the same size (antialiased).
    stretch: horizontal factor; a 512-pixel screen shows every pixel 0.625 as wide as it is tall."""
    f = ImageFont.truetype(str(FONTS / font), round(size * SS))
    if wght:
        f.set_variation_by_axes([wght, 100])
    e = round(edge * SS)
    w = round(sum(f.getlength(c) + track * SS for c in s)) + 4 * e + 8 * SS
    h = round(size * SS * 1.6) + 4 * e
    ink, out = Image.new('L', (w, h)), Image.new('L', (w, h))
    di, do = ImageDraw.Draw(ink), ImageDraw.Draw(out)
    x = 2 * e + 4 * SS
    for c in s:
        di.text((x, 2 * e), c, font=f, fill=255)
        do.text((x, 2 * e), c, font=f, fill=255, stroke_width=e, stroke_fill=255)
        x += f.getlength(c) + track * SS
    if stretch != 1:
        ink, out = (im.resize((round(w * stretch), h), Image.BICUBIC) for im in (ink, out))
    if angle:
        ink, out = (im.rotate(angle, resample=Image.BICUBIC, expand=True) for im in (ink, out))
    box = out.getbbox()
    # pad the crop to whole 1x pixels so ink and outline stay aligned
    x0, y0 = box[0] // SS * SS, box[1] // SS * SS
    x1, y1 = -(-box[2] // SS) * SS, -(-box[3] // SS) * SS
    return tuple(im.crop((x0, y0, x1, y1)).resize(((x1 - x0) // SS, (y1 - y0) // SS), Image.BOX) for im in (ink, out))


def blit(p: Pixels, cx: float, cy: float, lay, ink, edge=(0, 0, 0), cands=None, clip=None, cut: float = 0.3) -> None:
    """Composite the layers centred on (cx, cy): ink colour over the outline colour over the pixel below. Over a
    transparent pixel the outline fades to black (the PS1 style) and coverage below cut stays transparent."""
    a_im, o_im = lay
    w, h = o_im.size
    x0, y0 = round(cx - w / 2), round(cy - h / 2)
    cache = {}
    for yy in range(h):
        for xx in range(w):
            x, y = x0 + xx, y0 + yy
            if not (0 <= x < p.w and 0 <= y < p.h) or (clip and not clip(x, y)):
                continue
            a, o = a_im.getpixel((xx, yy)) / 255, o_im.getpixel((xx, yy)) / 255
            if o == 0:
                continue
            bg = p.rgb(x, y)
            if bg is None:
                if o < cut:
                    continue
                bg = (0, 0, 0)
            c = tuple(round(ink[k] * a + edge[k] * (o - a) + bg[k] * (1 - o)) for k in range(3))
            if c not in cache:
                cache[c] = p.nearest(c, cands)
            p.px[y][x] = cache[c]


def inpaint(p: Pixels, holes: set, cands=None, known=None) -> None:
    """Fill the hole pixels from their neighbours, ring by ring from the edge inwards (smooth backgrounds). known(rgb)
    limits which original pixels may be sampled (the background's colours, not the lettering's or a figure's)."""
    col = {}
    holes = set(holes)
    while holes:
        ring = {}
        for (x, y) in holes:
            n = []
            for q in ((x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                if q in holes or not (0 <= q[0] < p.w and 0 <= q[1] < p.h):
                    continue
                c = col[q] if q in col else p.rgb(*q)
                if c is not None and (q in col or known is None or known(c)):
                    n.append(c)
            if n:
                ring[(x, y)] = tuple(sum(c[k] for c in n) / len(n) for k in range(3))
        if not ring:
            break
        col.update(ring)
        holes -= set(ring)
    cache = {}
    for (x, y), c in col.items():
        c = tuple(round(v) for v in c)
        if c not in cache:
            cache[c] = p.nearest(c, cands)
        p.px[y][x] = cache[c]


def vblend(p: Pixels, x0: int, y0: int, x1: int, y1: int, cands=None) -> None:
    """Replace the rectangle by a vertical blend, per column, of the rows just above (y0 - 1) and below (y1)."""
    cache = {}
    for x in range(x0, x1):
        top, bot = p.rgb(x, y0 - 1), p.rgb(x, y1)
        for y in range(y0, y1):
            f = (y - y0 + 1) / (y1 - y0 + 1)
            c = tuple(round(top[k] * (1 - f) + bot[k] * f) for k in range(3))
            if c not in cache:
                cache[c] = p.nearest(c, cands)
            p.px[y][x] = cache[c]


def wipe(p: Pixels, box, ink, grow: int = 1, known=None, cands=None, where=None) -> set:
    """Erase the lettering in box (x0, y0, x1, y1): pixels whose colour satisfies ink (a transparent pixel counts as
    black), grown by `grow`, are filled from around them (sampling known colours, by default all that are not ink).
    where(x, y) limits the area. Returns them."""
    x0, y0, x1, y1 = box
    seed = {(x, y) for y in range(y0, y1) for x in range(x0, x1) if (where is None or where(x, y)) and ink(p.rgb(x, y) or (0, 0, 0))}
    r = range(-grow, grow + 1)
    holes = {(x + dx, y + dy) for x, y in seed for dx in r for dy in r if x0 <= x + dx < x1 and y0 <= y + dy < y1}
    inpaint(p, holes, cands, known or (lambda c: not ink(c)))
    return holes


def dark(limit: int):
    return lambda c: max(c) < limit
