#!/usr/bin/env python3
"""Contact sheets of dumped PNGs: sheet.py DIR OUT_PREFIX [per_sheet] — labelled thumbnails, 8 across."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

d, prefix = Path(sys.argv[1]), sys.argv[2]
per = int(sys.argv[3]) if len(sys.argv) > 3 else 40
files = sorted(d.glob('*.png'))
T = 160
for s in range(0, len(files), per):
    chunk = files[s:s + per]
    rows = (len(chunk) + 7) // 8
    sheet = Image.new('RGB', (8 * T, rows * (T + 12)), (60, 60, 60))
    dr = ImageDraw.Draw(sheet)
    for k, f in enumerate(chunk):
        im = Image.open(f).convert('RGBA')
        im.thumbnail((T - 4, T - 4))
        x, y = k % 8 * T, k // 8 * (T + 12)
        sheet.paste(im, (x + 2, y + 12), im)
        dr.text((x + 2, y), f.stem.split('_', 1)[1], fill=(255, 255, 0))
    sheet.save(f'{prefix}{s // per:02d}.png')
    print(f'{prefix}{s // per:02d}.png', len(chunk))
