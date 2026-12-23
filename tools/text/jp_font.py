#!/usr/bin/env python3
"""Inspect and render glyphs from the game font on the original disc.

    python3 -I tools/text/jp_font.py --sheet 0x100 0x110 out.png
    python3 -I tools/text/jp_font.py --disc path/to/disc.bin --sheet 0x000 0x0ff sheet.png

The font block is WCW/GRP.WCW at offset 0x1a000 (sector 52), 129 sectors (264,192 bytes). Glyph code N is
the 16x16 4bpp bitmap at N * 0x80 in the block: 16 rows of 8 bytes, each byte holding two pixels with the
low nibble as the left pixel and the high nibble as the right, brightness nibble * 17. Pillow is imported
only when rendering or saving a sheet, so this module can be imported without it.
"""

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'tools' / 'disc'))
from iso import Disc  # noqa: E402

DEFAULT_DISC = REPO / 'roms' / 'Misa no Mahou Monogatari (Japan) (Disc 1) (Shokai Genteiban).bin'
GRP_PATH = 'WCW/GRP.WCW'
FONT_SECTOR = 52
FONT_SECTORS = 129
FONT_OFFSET = FONT_SECTOR * 2048
FONT_SIZE = FONT_SECTORS * 2048
GLYPH_SIZE = 0x80
GLYPH_SIDE = 16

_DEFAULT_FONT: bytes | None = None


def font_from_grp(grp: bytes) -> bytes:
    """Return the font block from the bytes of WCW/GRP.WCW."""
    if len(grp) < FONT_OFFSET + FONT_SIZE:
        raise ValueError(f'GRP.WCW is {len(grp)} bytes, need at least {FONT_OFFSET + FONT_SIZE} for the font block')
    return grp[FONT_OFFSET:FONT_OFFSET + FONT_SIZE]


def load_font(disc_path: Path = DEFAULT_DISC) -> bytes:
    """Read the font block from GRP.WCW on a disc image."""
    if not disc_path.exists():
        raise SystemExit(f'disc image not found: {disc_path}')
    disc = Disc(disc_path)
    try:
        for lba, size, path in disc.walk():
            if path.upper() == GRP_PATH:
                return font_from_grp(disc.read(lba, size))
    finally:
        disc.f.close()
    raise SystemExit(f'{GRP_PATH} not found on disc {disc_path}')


def _get_font(font: bytes | None) -> bytes:
    global _DEFAULT_FONT
    if font is not None:
        return font
    if _DEFAULT_FONT is None:
        _DEFAULT_FONT = load_font()
    return _DEFAULT_FONT


def glyph_bitmap(code: int, font: bytes | None = None) -> list[list[int]]:
    """Return the 16x16 brightness values (0..255) for a glyph code."""
    data = _get_font(font)
    if code < 0 or (code + 1) * GLYPH_SIZE > len(data):
        raise ValueError(f'glyph code 0x{code:x} out of range')
    off = code * GLYPH_SIZE
    rows: list[list[int]] = []
    for y in range(GLYPH_SIDE):
        row: list[int] = []
        base = off + y * 8
        for byte in data[base:base + 8]:
            row.append((byte & 0x0f) * 17)
            row.append((byte >> 4) * 17)
        rows.append(row)
    return rows


def render_glyph(code: int, scale: int = 1, font: bytes | None = None):
    """Return a PIL image of the glyph at the given integer scale."""
    if scale < 1:
        raise ValueError('scale must be >= 1')
    from PIL import Image

    bmp = glyph_bitmap(code, font)
    img = Image.new('L', (GLYPH_SIDE, GLYPH_SIDE))
    img.putdata([value for row in bmp for value in row])
    if scale != 1:
        resample = getattr(Image, 'Resampling', Image).NEAREST
        img = img.resize((GLYPH_SIDE * scale, GLYPH_SIDE * scale), resample)
    return img


def save_sheet(start: int, end: int, out: Path, font: bytes | None = None, scale: int = 2) -> int:
    """Write a contact sheet for the inclusive glyph code range START..END; return the glyph count."""
    if scale < 1:
        raise ValueError('scale must be >= 1')
    data = _get_font(font)
    slots = len(data) // GLYPH_SIZE
    if not (0 <= start <= end < slots):
        raise ValueError(f'glyph code range 0x{start:x}..0x{end:x} outside 0..0x{slots - 1:x}')
    from PIL import Image, ImageDraw

    count = end - start + 1
    cols = min(16, count)
    glyph_px = GLYPH_SIDE * scale
    cell_w = max(48, glyph_px + 8)
    cell_h = glyph_px + 18
    rows = (count + cols - 1) // cols
    sheet = Image.new('L', (cols * cell_w, rows * cell_h), 0)
    draw = ImageDraw.Draw(sheet)
    for i, code in enumerate(range(start, end + 1)):
        x = (i % cols) * cell_w
        y = (i // cols) * cell_h
        glyph = render_glyph(code, scale, data)
        sheet.paste(glyph, (x + (cell_w - glyph_px) // 2, y + 2))
        draw.text((x + 4, y + glyph_px + 4), f'{code:03x}', fill=255)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return count


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--disc', type=Path, default=DEFAULT_DISC)
    ap.add_argument('--sheet', nargs=3, metavar=('START', 'END', 'OUT'),
                    help='write a contact sheet PNG for inclusive glyph code range START..END')
    ap.add_argument('--scale', type=int, default=2, help='glyph scale for --sheet (default 2)')
    a = ap.parse_args()
    if not a.sheet:
        ap.print_help()
        return
    try:
        start = int(a.sheet[0], 0)
        end = int(a.sheet[1], 0)
    except ValueError:
        ap.error('START and END must be decimal or 0x-prefixed hex integers')
    out = Path(a.sheet[2])
    font = load_font(a.disc)
    n = save_sheet(start, end, out, font, a.scale)
    print(f'wrote {n} glyphs 0x{start:03x}..0x{end:03x} -> {out}')


if __name__ == '__main__':
    main()
