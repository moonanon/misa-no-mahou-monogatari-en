#!/usr/bin/env python3
"""PlayStation TIM images: parse, render to PNG, and dump every image of the WCW archives.

    /usr/bin/python3 -I tools/gfx/tim.py dump reference/gfx/wcw/GRP.WCW OUTDIR     # one PNG per image + index.tsv
"""

import struct
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from wcw_scan import entries  # noqa: E402


def parse(blob: bytes, pos: int = 0):
    """Returns dict(bpp, clut=(x,y,w,h,[rgba..] rows), x, y, w (pixels), h, data, end) or None."""
    if len(blob) < pos + 8 or blob[pos:pos + 4] != b'\x10\x00\x00\x00':
        return None
    flags = struct.unpack_from('<I', blob, pos + 4)[0]
    if flags & ~0xF or flags & 7 > 3:
        return None
    bpp = [4, 8, 16, 24][flags & 3]
    p = pos + 8
    clut = None
    if flags & 8:
        size, cx, cy, cw, ch = struct.unpack_from('<IHHHH', blob, p)
        if size < 12 or p + size > len(blob):
            return None
        raw = struct.unpack_from(f'<{(size - 12) // 2}H', blob, p + 12)
        clut = (cx, cy, cw, ch, raw)
        p += size
    if p + 12 > len(blob):
        return None
    size, x, y, w, h = struct.unpack_from('<IHHHH', blob, p)
    if size < 12 or p + size > len(blob):
        return None
    wpx = w * {4: 4, 8: 2, 16: 1, 24: 2 / 3}[bpp]
    return dict(bpp=bpp, clut=clut, x=x, y=y, w=int(wpx), vw=w, h=h, data=blob[p + 12:p + size], end=p + size)


def rgba(v: int) -> tuple[int, int, int, int]:
    r, g, b = (v & 31) << 3, (v >> 5 & 31) << 3, (v >> 10 & 31) << 3
    return r | r >> 5, g | g >> 5, b | b >> 5, 0 if v == 0 else 255


def render(t: dict, palette: int = 0) -> Image.Image:
    w, h, d, bpp = t['w'], t['h'], t['data'], t['bpp']
    img = Image.new('RGBA', (w, h))
    px = img.load()
    if bpp == 16:
        vals = struct.unpack(f'<{w * h}H', d[:w * h * 2])
        for i, v in enumerate(vals):
            px[i % w, i // w] = rgba(v)
        return img
    if bpp == 24:
        for i in range(w * h):
            r, g, b = d[i * 3:i * 3 + 3]
            px[i % w, i // w] = (r, g, b, 255)
        return img
    cx, cy, cw, ch, raw = t['clut']
    pal = [rgba(v) for v in raw[palette * cw:(palette + 1) * cw]] or [(0, 0, 0, 255)]
    for yy in range(h):
        if bpp == 8:
            row = d[yy * t['vw'] * 2:(yy + 1) * t['vw'] * 2]
            idx = list(row)
        else:
            row = d[yy * t['vw'] * 2:(yy + 1) * t['vw'] * 2]
            idx = [n for b in row for n in (b & 15, b >> 4)]
        for xx in range(w):
            i = idx[xx] if xx < len(idx) else 0
            px[xx, yy] = pal[i] if i < len(pal) else (255, 0, 255, 255)
    return img


def dump(path: Path, out: Path) -> None:
    data = path.read_bytes()
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, prefix, length, start, count in entries(data):
        blob = data[start * 2048:start * 2048 + length]
        pos, n = 0, 0
        while (t := parse(blob, pos)):
            name = f'{path.stem}_{i:03d}_{n}'
            render(t).save(out / f'{name}.png')
            ncl = t['clut'][3] if t['clut'] else 0
            rows.append(f'{name}\t{prefix.hex()}\t{t["bpp"]}\t{t["x"]},{t["y"]}\t{t["w"]}x{t["h"]}\tcluts {ncl}')
            pos = (t['end'] + 3) & ~3
            n += 1
    (out / 'index.tsv').write_text('\n'.join(rows) + '\n')
    print(path.name, len(rows), 'images')


if __name__ == '__main__':
    if sys.argv[1] == 'dump':
        dump(Path(sys.argv[2]), Path(sys.argv[3]))
