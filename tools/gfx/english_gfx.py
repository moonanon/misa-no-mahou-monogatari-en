#!/usr/bin/env python3
"""English lettering for the game's graphics: edits TIM pixel indices in place (same size, same palette) so a disc build
can write the archives back. Used by tools/build.py; run on its own to list the edits and write previews:

    /usr/bin/python3 -I tools/gfx/english_gfx.py [OUTDIR]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from draw import Pixels, blit, inpaint, layers, vblend, width  # noqa: E402
from signs import SIGNS  # noqa: E402
from tim import parse, render  # noqa: E402
from wcw_scan import entries  # noqa: E402

YEN_SIGN = [  # 2 px stems, about the height of the panel's digits
    'DD......DD',
    'DD......DD',
    '.DD....DD.',
    '..DD..DD..',
    '...DDDD...',
    '....DD....',
    '.DDDDDDDD.',
    '....DD....',
    '.DDDDDDDD.',
    '....DD....',
    '....DD....',
    '....DD....',
]


def grp_yen_sign(p: Pixels) -> None:
    """GRP entry 11: the status panel's unit sprite (22x21 at x 49, y 75; white 0 on transparent 255). 円 becomes "¥",
    which the game then puts before the number (src/patches/pairs.s `yen`)."""
    p.fill(49, 75, 71, 96, 255)
    for dy, row in enumerate(YEN_SIGN):
        for dx, c in enumerate(row):
            if c == 'D':
                p.px[82 + dy][50 + dx] = 0


# (archive, entry, what) -> function(Pixels); 15 is the white ink, 4 the dark outline in the strips of GRP 005
def grp_date_strip(p: Pixels) -> None:
    """GRP entry 5: the weekday strip (7 cells of 16 px at x 144, y 36..52) in English."""
    p.fill(144, 36, 256, 53)
    for i, day in enumerate(['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT']):
        w = width(day)
        p.text(144 + i * 16 + (16 - w) // 2, 41, day, 15, 4)


def grp_date_units(p: Pixels) -> None:
    """GRP entry 5: the date window's units. Both 年 (bold at x 159..177, small at 178..191) become a slash and 月/日
    (x 192..222, y 24..36) become blank: "1996/ 4" over "8 (MON) AM"."""
    p.fill(159, 20, 178, 37)
    p.fill(178, 24, 192, 37)
    p.fill(192, 24, 223, 37)
    # bold slash: a 2 px wide diagonal, 15 rows tall, in the bold cell
    p.stamp({(x + dx, 20 + i) for i in range(15) for x in [172 - i * 8 // 14] for dx in (0, 1)}, 15, 4)
    # small slash: the 3x5 font's, centred in its cell
    p.text(182, 27, '/', 15, 4)


def left(p: Pixels, x: int, cy: float, lay, *args, **kw) -> None:
    blit(p, x + lay[1].size[0] / 2, cy, lay, *args, **kw)


GREYS = list(range(31))                                   # GRP 000: 0 white .. 30 near black, 208 transparent
REDS = [0, 31, 32, 33, 34, 35, 36] + list(range(125, 208))  # GRP 000: white, pinks and reds of "disc が違います"


def grp_disc_prompts(p: Pixels) -> None:
    """GRP entry 0, the disc-swap prompts (8 bpp, 208 = transparent). Rows: "disc 1 に" y 2..38, "入れかえてください"
    y 40..63, the same for disc 2 at y 65..101 / 104..127, "discが違います" (red) y 129..157, "確認中です" y 161..184.
    English: "disc 1" / "Please insert this disc", "Wrong disc", "Checking disc"; the grey rows keep white ink with a
    thick dark grey outline, the red row a red one."""
    grey = dict(ink=(255, 255, 255), edge=(74, 74, 74), cands=GREYS)
    for top in (2, 65):
        p.fill(165, top, 256, top + 37, 208)                   # に
        p.fill(0, top + 38, 256, top + 63, 208)                # 入れかえてください
        left(p, 4, top + 50, layers('Please insert this disc', 'Fredoka.ttf', 20, edge=2.5, wght=650), **grey)
    p.fill(0, 128, 256, 159, 208)
    left(p, 5, 144, layers('Wrong disc', 'Fredoka.ttf', 25, edge=3, wght=700),
         ink=(255, 255, 255), edge=(255, 0, 66), cands=REDS)
    p.fill(0, 160, 256, 186, 208)
    left(p, 4, 172, layers('Checking disc', 'Fredoka.ttf', 20, edge=2.5, wght=650), **grey)


YEN = {  # lower case with 2 px stems like the 円 it replaces; x-height rows 0..5, the y's tail to row 7
    'y': ['11011', '11011', '11011', '11011', '01111', '00011', '00011', '01110'],
    'e': ['01110', '11011', '11111', '11000', '11001', '01110'],
    'n': ['11110', '11011', '11011', '11011', '11011', '11011'],
}


def grp_yen(p: Pixels) -> None:
    """GRP entry 11: the money frame's unit. 円 (white 0 on red 34, x 88..99 y 84..92) becomes "yen" ("pts." above
    stays: the game's overseas part switches yen to pts)."""
    p.fill(78, 78, 102, 93, 34)
    x = 85
    for ch in 'yen':
        for gy, row in enumerate(YEN[ch]):
            for gx, c in enumerate(row):
                if c == '1':
                    p.px[85 + gy][x + gx] = 0
        x += 6


def q_top_ranking(p: Pixels) -> None:
    """Q_TIM entries 31/32, the newspaper chart: "ＴＯＰランキング" (black serif, y 8..37) becomes "TOP RANKING". The
    band is blended from the rows above and below it (the spotlight gradient), then redrawn in Crimson."""
    vblend(p, 0, 6, 256, 38)
    lay = layers('TOP RANKING', 'CrimsonPro-Regular.ttf', 34, edge=1, track=3)
    left(p, 4, 23, lay, ink=(0, 0, 0), edge=(255, 255, 255))


def f_graduation(p: Pixels) -> None:
    """F_TIM entry 8 (16 bpp), the graduation hall: the white plaque's "第128回 法楠学園卒業式" (black, x 124..400,
    y 34..48) becomes "128th Honan Academy Graduation"."""
    vblend(p, 118, 33, 406, 49)
    lay = layers('128th Honan Academy Graduation', 'Fredoka.ttf', 17, wght=600)
    blit(p, 261, 41, lay, ink=(16, 16, 16))


def f_comic_show(p: Pixels) -> None:
    """F_TIM entry 27 (16 bpp), the rooftop stage: the pink banner's "屋上コミックショー" (black brush, x 50..460,
    y 30..80, 上 hidden behind the rabbit ears) becomes "ROOF TOP" stacked left of the ears and "COMIC SHOW" right of
    them. Erased: dark or purplish (black over pink) pixels inside the banner more than 1 px from a figure's colour
    (ears, hair, skin, white fur), so strokes that touch a figure leave it a 1 px outline."""
    def banner(c):
        return c and c[0] > 215 and 165 < c[1] < 218 and c[2] > 185

    def lettering(c):  # black, or black blended with the banner's pink (the same r:g:b ratios, darker)
        return c and not banner(c) and (max(c) < 70 or (.66 < c[1] / c[0] < .86 and .76 < c[2] / c[0] < .94))

    def figure(c):  # anything else that is not sky blue: ears, hair, skin, white fur
        return c and not banner(c) and not lettering(c) and c[2] <= c[0] + 20

    # the banner's lower edge (it sags), measured where nothing covers it
    edge = [(40, 71), (80, 76), (112, 79), (200, 86), (260, 88), (372, 81), (470, 70)]

    def bottom(x):
        for (xa, ya), (xb, yb) in zip(edge, edge[1:]):
            if xa <= x <= xb:
                return ya + (yb - ya) * (x - xa) // (xb - xa)

    # figures are large; a few stray pixels of a figure's colour are lettering antialias
    fig = {(x, y) for x in range(40, 470) for y in range(20, 96) if figure(p.rgb(x, y))}
    keep = set()
    while fig:
        part, todo = set(), [fig.pop()]
        while todo:
            q = todo.pop()
            part.add(q)
            for n in ((q[0] + dx, q[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                if n in fig:
                    fig.discard(n)
                    todo.append(n)
        if len(part) >= 20:
            keep |= {(x + dx, y + dy) for (x, y) in part for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    holes, inside = set(), set()
    for x in range(40, 470):
        ys = [y for y in range(20, 96) if banner(p.rgb(x, y))]
        for y in range(ys[0], bottom(x)) if ys else ():
            c = p.rgb(x, y)
            if banner(c):
                inside.add((x, y))
            elif lettering(c) and (x, y) not in keep:
                holes.add((x, y))
    inpaint(p, holes, known=banner)
    inside |= holes
    ink = dict(ink=(8, 8, 8), clip=lambda x, y: (x, y) in inside)
    blit(p, 72, 47, layers('ROOF', 'Fredoka.ttf', 17, wght=700, angle=-5), **ink)
    blit(p, 74, 63, layers('TOP', 'Fredoka.ttf', 17, wght=700, angle=-5), **ink)
    blit(p, 330, 53, layers('COMIC SHOW', 'Fredoka.ttf', 36, wght=700, track=1, angle=3), **ink)


EDITS = [('GRP.WCW', 5, grp_date_strip), ('GRP.WCW', 5, grp_date_units), ('GRP.WCW', 0, grp_disc_prompts),
         ('GRP.WCW', 11, grp_yen), ('GRP.WCW', 11, grp_yen_sign), ('Q_TIM.WCW', 31, q_top_ranking), ('Q_TIM.WCW', 32, q_top_ranking),
         ('F_TIM.WCW', 8, f_graduation), ('F_TIM.WCW', 27, f_comic_show), *SIGNS]


FONT_BLOCK, GLYPH = 0x1A000, 0x80       # GRP.WCW: the game's font, 16x16 glyphs, 4 bpp, low nibble left, 15 = white


def company_logo(out: bytearray) -> None:
    """The maker's logo at the end of the staff roll, two rows of 8 glyphs (0xE8, 0xF8): 株式会社 (x 64..127) becomes
    "Co., Ltd." on the baseline of "Sammy" (under row 18), which is not touched."""
    ink = layers('Co., Ltd.', 'NimbusSansNarrow-Regular.otf', 18)[0]
    x0, y0, x1, _ = ink.getbbox()
    base = layers('L', 'NimbusSansNarrow-Regular.otf', 18)[0].getbbox()
    height = base[3] - base[1]
    assert x1 - x0 <= 62
    for y in range(32):
        for x in range(64, 128):
            sx, sy = x - 66 + x0, y - (19 - height) + y0
            v = round(ink.getpixel((sx, sy)) / 17) if 0 <= sx < ink.width and 0 <= sy < ink.height else 0
            at = FONT_BLOCK + (0xE8 + y // 16 * 16 + x // 16) * GLYPH + y % 16 * 8 + x % 16 // 2
            out[at] = out[at] & 0x0F | v << 4 if x % 2 else out[at] & 0xF0 | v


def apply(name: str, data: bytes) -> bytes:
    """data of one WCW archive -> the same archive with the English edits for it."""
    out = bytearray(data)
    for arch, i, fn in EDITS:
        if arch != name:
            continue
        _, _, length, start, count = list(entries(data))[i]
        base = start * 2048
        blob = bytes(out[base:base + length])  # earlier edits of the same entry stay
        t = parse(blob)
        # position of the pixel data inside the entry: the image block ends at t['end']
        p = Pixels(t)
        fn(p)
        new = p.data()
        assert len(new) == len(t['data'])
        out[base + t['end'] - len(new):base + t['end']] = new
    if name == 'GRP.WCW':
        company_logo(out)
    return bytes(out)


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else 'build/gfxsheets')
    out.mkdir(parents=True, exist_ok=True)
    for name in sorted({a for a, _, _ in EDITS}):
        src = Path('reference/gfx/wcw') / name
        new = apply(name, src.read_bytes())
        for i in sorted({i for arch, i, _ in EDITS if arch == name}):
            _, _, length, start, count = list(entries(new))[i]
            t = parse(new[start * 2048:start * 2048 + length])
            render(t).save(out / f'{Path(name).stem}_{i:03d}_en.png')
        print(name, 'edited')


if __name__ == '__main__':
    main()
