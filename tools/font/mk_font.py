#!/usr/bin/env python3
"""src/font/CrimsonPro-Bold.ttf (SIL OFL) -> src/font/crimson.json, and Fredoka.ttf (SIL OFL) ->
crimson_narrow.json, the label set (menus and battles): for each letter its advance and 16 rows of 16
pixels, 4 bits each, in the game's glyph format (low nibble = left pixel). Needs Pillow; build.py only reads the JSON.

    /usr/bin/python3 -I tools/font/mk_font.py

The game runs 512 pixels wide, so a TV shows every pixel narrow: letters are drawn WIDEN times their natural width.
"""

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'tools' / 'text'))
from english import CHARS, FONT, NARROW_CHARS, NARROW_FONT, SANS_MARKS  # noqa: E402

SIZE, WIDEN, BASELINE = 16, 1.15, 12   # pixels, factor, rows above the baseline
SS = 8                                 # supersampling
LABEL_SIZE, NARROW = 15.5, 1.03        # label set: pixels, factor
LABEL_AXES = {'wght': 500, 'wdth': 75}
EDGE = 50                              # fainter columns at a letter's sides are dropped


def glyph(font: ImageFont.FreeTypeFont, ch: str, widen: float = WIDEN) -> dict:
    length = font.getlength(ch)
    im = Image.new('L', (int(length) + 8 * SS, 16 * SS))
    ImageDraw.Draw(im).text((4 * SS, BASELINE * SS), ch, font=font, fill=255, anchor='ls')
    im = im.resize((round(im.width * widen / SS), 16), Image.BOX)
    box = im.point(lambda v: 255 if v > EDGE else 0).getbbox()
    if not box:
        return {'width': round(length * widen / SS), 'ink': 0, 'rows': '00' * 128}
    letter = im.crop((box[0], 0, box[2], 16))
    if letter.width > 16:   # W
        letter = letter.resize((16, 16), Image.BOX)
    ink = letter.width
    cell = Image.new('L', (16, 16))
    cell.paste(letter, (0, 0))
    px = [round(v / 17) for v in cell.tobytes()]
    return {'width': ink + 1, 'ink': ink, 'rows': bytes(px[i] | px[i + 1] << 4 for i in range(0, 256, 2)).hex()}


def main() -> None:
    font = ImageFont.truetype(str(REPO / 'src' / 'font' / 'CrimsonPro-Bold.ttf'), SIZE * SS)
    FONT.write_text(json.dumps({c: glyph(font, c) for c in CHARS}, ensure_ascii=False, indent=0) + '\n')
    sans = ImageFont.truetype(str(REPO / 'src' / 'font' / 'Fredoka.ttf'), round(LABEL_SIZE * SS))
    sans.set_variation_by_axes([LABEL_AXES['wght' if b'eight' in a['name'] else 'wdth'] for a in sans.get_variation_axes()])
    NARROW_FONT.write_text(json.dumps({c: glyph(sans, c, NARROW) for c in NARROW_CHARS + SANS_MARKS}, ensure_ascii=False, indent=0) + '\n')


if __name__ == '__main__':
    main()
