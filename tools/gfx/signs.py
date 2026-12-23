"""English for the signs, posters and cards inside the game's pictures. Each function edits one picture (draw.py `Pixels`);
SIGNS lists them for english_gfx.py. Coordinates are the picture's own pixels.

Left in Japanese on purpose, as decoration of a Japanese place: the calligraphy scrolls (B_TIM 067, 068, 079), the shop
curtain with the family crest (082), the shrine's offertory box (071) and the festival stalls' small paper slips.
"""

from PIL import Image, ImageChops, ImageFilter

from draw import Pixels, blit, dark, inpaint, layers, vblend, wipe

ROUND, SERIF = 'Fredoka.ttf', 'CrimsonPro-Bold.ttf'
BLACK, WHITE, RED = (12, 12, 12), (250, 250, 250), (230, 20, 20)
W512 = 1.25         # letters on a 512-pixel picture, widened part of the way to their natural shape


def put(p: Pixels, x: float, y: float, text: str, size: float, ink, font=ROUND, wght=600, edge=0, edgec=BLACK, **kw) -> None:
    """One line of lettering centred on (x, y)."""
    where = {k: kw.pop(k) for k in ('clip', 'cands', 'cut') if k in kw}
    blit(p, x, y, layers(text, font, size, edge=edge, wght=wght if font == ROUND else 0, **kw), ink=ink, edge=edgec, **where)


def board(p: Pixels, box, is_board, is_figure, is_ink=lambda c: True, where=lambda x, y: True):
    """Clean a sign that people stand in front of. Lettering: pixels of the box that are ink, not the
    board, and do not touch a figure (a patch of 20+ pixels in a figure's colours), where where(x, y) allows. Returns a clip test for the clean sign."""
    x0, y0, x1, y1 = box
    fig = {(x, y) for x in range(x0, x1) for y in range(y0, y1) if (c := p.rgb(x, y)) and is_figure(c)}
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
            keep |= {(x + dx, y + dy) for x, y in part for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    cells = {(x, y) for x in range(x0, x1) for y in range(y0, y1)}
    letters = {q for q in cells - keep if where(*q) and not is_board(c := p.rgb(*q) or (0, 0, 0)) and is_ink(c)}
    inpaint(p, letters, known=is_board)
    inside = letters | {q for q in cells if is_board(p.rgb(*q) or (0, 0, 0))}
    return lambda x, y: (x, y) in inside


# ---- posters, cards and banners -------------------------------------------------------------------------------------
def graduation(nth: str):
    def edit(p: Pixels) -> None:
        """B_TIM 103/104, the hall's plaque: 第128回 / 第131回 法楠学園卒業式."""
        vblend(p, 118, 32, 402, 51)
        put(p, 257, 42, f'{nth} Honan Academy Graduation', 16, BLACK)
    return edit


def pale(c):
    return min(c) > 228


def warm(c):        # skin, hair, clothes
    return max(c) - min(c) > 45


def stage(top: int, left: int, right: int, mic=lambda x, y: False):
    def edit(p: Pixels) -> None:
        """F_TIM 048/056/057, 小学部 学園祭 behind the singer, who stands between the columns left and right."""
        clip = board(p, (118, top, 357, 92), pale, warm, where=lambda x, y: (x < left or x > right) and not mic(x, y))
        put(p, 158, 47, 'ELEMENTARY', 9, BLACK, stretch=W512, clip=clip)
        put(p, 165, 82, 'SCHOOL', 17, BLACK, wght=700, stretch=W512, clip=clip)
        put(p, 322, 82, 'FEST', 17, BLACK, wght=700, stretch=W512, clip=clip)
    return edit


def cooking(p: Pixels) -> None:
    """F_TIM 054, 料理コンテスト behind the cook's head."""
    clip = board(p, (18, 10, 512, 67), pale, warm)
    put(p, 104, 40, 'COOKING', 31, BLACK, wght=700, stretch=W512, clip=clip)
    put(p, 410, 40, 'CONTEST', 31, BLACK, wght=700, stretch=W512, clip=clip)


def pink(c):
    return c[0] > 222 and 165 < c[1] < 222 and c[2] > 185


def rabbit(c):      # white fur, inner ear, face, hair
    return min(c) > 226 or (c[0] > 120 and c[2] < 168)


def not_sky(c):
    return c[2] <= c[0] + 12 or max(c) < 110


def comic_show(p: Pixels) -> None:
    """F_TIM 124, 屋上コミックショー behind the rabbit's ears."""
    clip = board(p, (54, 33, 436, 79), pink, rabbit, not_sky)
    for box in ((188, 53, 199, 62), (174, 71, 181, 74), (284, 79, 297, 82)):    # strokes that touch the ears
        wipe(p, box, dark(110), known=pink)
    put(p, 113, 55, 'ROOFTOP', 20, BLACK, wght=700, angle=-5, stretch=W512, clip=clip)
    put(p, 350, 55, 'COMIC SHOW', 20, BLACK, wght=700, angle=5, stretch=W512, clip=clip)


def comic_show_small(p: Pixels) -> None:
    """STAFF 048, the same at 160x112."""
    clip = board(p, (17, 16, 136, 41), pink, rabbit, not_sky)
    for box in ((49, 22, 57, 26), (54, 34, 59, 38), (69, 27, 74, 35), (59, 28, 63, 33)):
        wipe(p, box, dark(130), known=pink)
    put(p, 36, 27, 'ROOFTOP', 8.5, BLACK, wght=700, angle=-7, clip=clip)
    put(p, 110, 27, 'COMIC SHOW', 8.5, BLACK, wght=700, angle=7, clip=clip)


def comic_show_empty(p: Pixels) -> None:
    """B_TIM 106, the banner with nobody in front of it."""
    wipe(p, (60, 30, 424, 80), dark(150), grow=2)
    for x, y, a, t in ((124, 54, -5, 'ROOFTOP'), (252, 61, 0, 'COMIC'), (358, 55, 5, 'SHOW')):
        put(p, x, y, t, 24, BLACK, wght=700, angle=a, stretch=W512)


def gate(p: Pixels) -> None:
    """F_TIM 058, the vertical 法楠学園卒業式 between two rows of paper flowers."""
    wipe(p, (430, 62, 466, 176), dark(150))
    put(p, 454, 119, 'HONAN ACADEMY', 12, BLACK, wght=700, angle=-88)
    put(p, 441, 119, 'GRADUATION', 12, BLACK, wght=700, angle=-88)


def gate_small(p: Pixels) -> None:
    """STAFF 023, the same picture at 160x112."""
    wipe(p, (133, 32, 145, 87), dark(150))
    put(p, 139, 59, 'GRADUATION', 9, BLACK, wght=700, angle=-88)


def cotton_candy(p: Pixels) -> None:
    """F_TIM 059, the festival banner わたあめ (it leans 16 degrees): two lines read down the banner, COTTON on the right."""
    wipe(p, (72, 33, 136, 129), dark(185), grow=1, where=lambda x, y: 74 + (y - 33) * .29 < x < 111 + (y - 33) * .29)
    put(p, 114, 78, 'COTTON', 21.5, (52, 50, 44), angle=-74)
    put(p, 97, 82, 'CANDY', 21.5, (52, 50, 44), angle=-74)


def takoyaki(first, second=None, squid=None):
    def edit(p: Pixels) -> None:
        """The octopus stall's たこ焼き (white on red) and its neighbour's 焼きいか (B_TIM 102, F_TIM 041/046/065)."""
        for spec, text in ((first, 'TAKO'), (second, 'YAKI'), (squid, 'GRILLED')):
            if spec:
                x, y, size, box = spec
                teal = text == 'GRILLED'
                ink = {'GRILLED': lambda c: c[0] > 105, 'YAKI': lambda c: c[1] > 70 and c[2] > 55,
                       'TAKO': lambda c: min(c) > 120 and max(c) - min(c) < 40}[text]
                wipe(p, box, ink, grow=1)
                put(p, x, y, text, size, (215, 220, 190) if teal else (240, 225, 225), stretch=W512)
    return edit


def newspaper(p: Pixels) -> None:
    """F_TIM 072, 日日新聞: 吸血鬼現る！ / 今日未明 世田谷... / その首筋には二ヶ所 異様な傷痕 / 目撃者談. The page leans 12 degrees;
    its columns run 59 degrees down. The small print stays."""
    def col(x0, y0, x1, slope=.61):         # between two parallel column edges, given at row y0
        return lambda x, y: x0 + (y - y0) * slope < x < x1 + (y - y0) * slope
    wipe(p, (4, 24, 306, 104), lambda c: c[0] > 60 and c[1] < 110 and c[2] < 150, grow=1,
         where=lambda x, y: 67 - x * .207 < y < 112 - x * .207)
    put(p, 156, 57, 'VAMPIRE SIGHTED!', 29, (255, 45, 45), wght=700, angle=12, stretch=1.1)
    wipe(p, (312, 0, 480, 166), dark(75), grow=2,
         where=lambda x, y: col(314, 5, 388)(x, y) and y < 169 - (x - 410) * .21)
    put(p, 398, 83, 'DAILY NEWS', 34, (8, 8, 8), font=SERIF, angle=-59, stretch=.9)
    wipe(p, (204, 58, 396, 224), dark(150), grow=1, where=lambda x, y: 205 + (y - 85) * .64 < x < 316 + (y - 85) * .61
         and (y < 193 - (x - 290) * .21 or x > 344 + (y - 197) * .6))
    for i, t in enumerate(('Found before', 'dawn today', 'in Setagaya:', 'two strange', 'wounds on', 'her neck')):
        put(p, 274 + i * 10.4, 84 + i * 17, t, 14, (20, 20, 20), font=SERIF, angle=12)
    wipe(p, (141, 131, 176, 168), dark(140), where=col(144, 135, 157))
    put(p, 159, 150, 'WITNESS', 9, (10, 10, 10), wght=700, angle=-60)
    for x, y in ((127, 31), (164, 23), (204, 15), (253, 5)):
        wipe(p, (x - 9, max(0, y - 4), x + 9, y + 4), dark(130), known=lambda c: 150 < c[0] < c[2] + 40)
    put(p, 190, 17, 'DAILY NEWS', 9, (20, 20, 20), font=SERIF, angle=12, track=3)


def cinderella(p: Pixels) -> None:
    """F_TIM 091, シンデレラ役募集！！ 学園祭でシンデレラになろう！！ 演劇部."""
    wipe(p, (105, 45, 412, 190), dark(235), grow=2)
    put(p, 258, 66, 'CINDERELLA WANTED!', 24, BLACK, wght=700, stretch=W512)
    put(p, 258, 104, 'Take the stage as Cinderella', 16, BLACK, wght=500, stretch=W512)
    put(p, 258, 124, 'at the School Festival!', 16, BLACK, wght=500, stretch=W512)
    put(p, 350, 164, 'Drama Club', 16, BLACK, wght=600, stretch=W512)


def blackboard(p: Pixels) -> None:
    """F_TIM 098, 鳴海陽 in chalk."""
    wipe(p, (343, 38, 374, 84), lambda c: c[0] > 60)
    put(p, 381, 60, 'Yo Narumi', 14, (225, 235, 225), wght=400, stretch=W512)


def poster_shima(p: Pixels) -> None:
    """F_TIM 123, 志摩・ひと夏・恋 / ドリーム・ガール / 衝撃デビュー曲 (the last two climb across her dress)."""
    lettering = lambda c: c[2] < 205 or c[0] > c[2] + 12  # noqa: E731  the poster is sky blue to white
    wipe(p, (288, 50, 316, 137), lettering, grow=2)
    wipe(p, (333, 66, 374, 124), lettering, grow=2)
    red = lambda c: c[0] > 95 and c[1] < 75 and c[2] < 95  # noqa: E731
    wipe(p, (140, 135, 316, 178), red, grow=2)
    wipe(p, (276, 135, 316, 152), lettering, grow=2)
    wipe(p, (166, 152, 324, 192), lettering, grow=2, where=lambda x, y: y > 173 - (x - 168) * .15)
    put(p, 332, 62, 'SHIMA', 23, BLACK, font=SERIF, stretch=W512)
    for i, t in enumerate(('One', 'Summer', 'Love')):
        put(p, 332, 84 + i * 15, t, 17, (0, 90, 120), font=SERIF, stretch=W512)
    put(p, 226, 158, 'DREAM GIRL', 21, (200, 0, 20), font=SERIF, angle=7, stretch=W512, edge=1.5, edgec=WHITE)
    put(p, 250, 180, 'The Sensational Debut!', 15, (30, 15, 60), font=SERIF, angle=7, stretch=W512)


def poster_misa(p: Pixels) -> None:
    """F_TIM 125, 明日をリアライズ (its end lies over her hair) / 期待の大型新人."""
    wipe(p, (144, 56, 234, 74), lambda c: c[1] < 200, grow=2)
    wipe(p, (160, 75, 255, 93), lambda c: c[1] < 200, grow=2)
    wipe(p, (254, 75, 284, 93), lambda c: c[0] > 90 and c[2] > 60 and c[1] < 60, grow=1)
    wipe(p, (156, 163, 362, 184), lambda c: c[1] < 150 and not (c[0] > 200 and c[2] > 120), grow=2)
    put(p, 194, 58, 'REALIZE', 21, (0, 85, 130), font=SERIF, stretch=W512)
    put(p, 190, 77, 'TOMORROW', 15.5, (170, 0, 90), font=SERIF, stretch=W512)
    put(p, 190, 174, 'The Next', 20, BLACK, font=SERIF, stretch=W512)
    put(p, 303, 174, 'BIG STAR', 20, (215, 10, 10), font=SERIF, stretch=W512)


def cd_sales(p: Pixels) -> None:
    """F_TIM 131, CD売り上げ 500万枚突破！「志摩のひと夏」."""
    wipe(p, (60, 28, 512, 178), lambda c: min(c) < 235, grow=2)
    put(p, 270, 52, 'CD SALES TOP', 32, BLACK, stretch=W512)
    put(p, 270, 98, '5 MILLION!', 40, RED, wght=700, stretch=W512)
    put(p, 270, 146, 'Shima: “One Summer Love”', 25, BLACK, stretch=W512)


def cd_sales_small(p: Pixels) -> None:
    """STAFF 050, the same at 160x112."""
    wipe(p, (20, 14, 160, 88), lambda c: min(c) < 235, grow=1)
    put(p, 84, 26, 'CD SALES TOP', 16, BLACK, track=.3)
    put(p, 84, 49, '5 MILLION!', 20, RED, wght=700, track=.3)
    put(p, 84, 73, 'Shima: “One Summer Love”', 11.5, BLACK)


def bath_salts(p: Pixels) -> None:
    """F_TIM 122, バス一番 on the green band of the can (it sinks to the right) and the tiny row above it."""
    blue = lambda c: c[2] > 238 and c[0] < 160
    tiny = {(x, y) for x in range(203, 223) for y in range(88, 92 if x < 208 else 93)}
    inpaint(p, {q for q in tiny if not blue(p.rgb(*q) or (0, 0, 0))}, known=blue)
    green = lambda c: c[1] > 200 and c[2] < 125 and c[0] > 170
    band = {(x, y) for x in range(192, 227) for y in range(90 + round(min(x - 191, 20) * .2), 98 + round(min(x - 191, 20) * .18))}
    band |= {(227, y) for y in range(93, 97)}
    inpaint(p, {q for q in band if not green(p.rgb(*q) or (0, 0, 0))}, known=green)
    put(p, 209, 96, 'BATH No.1', 6.4, (70, 0, 0), wght=600, track=.15, stretch=1.05, angle=-5)


def drama(p: Pixels) -> None:
    """F_TIM 132, チャンネル15 連続ドラマ「あかり」制作発表会."""
    wipe(p, (52, 27, 455, 62), lambda c: min(c) < 190, grow=2)
    put(p, 97, 33, 'Channel 15', 13, RED, wght=700, stretch=W512)
    put(p, 256, 50, 'New Drama Series “Akari” Press Conference', 16, BLACK, stretch=1.15)


def fin(x, y, box, ink, edge=None, size=21):
    def edit(p: Pixels) -> None:
        """STAFF 066-071/077, the last card's 終."""
        if edge is None:
            if max(ink) < 60:
                wipe(p, box, dark(125), grow=1)
            else:                           # white on an empty card
                p.fill(*box, p.px[8][8])
        else:
            wipe(p, box, lambda c: min(c) > 190 or max(c) < 60, grow=1)
        put(p, x, y, 'END', size, ink, font=SERIF, edge=1.5 if edge else 0, edgec=edge or BLACK, track=1)
    return edit


def tag(p: Pixels) -> None:
    """Q_TIM 017, the gift's 義理と人情でぜ."""
    wipe(p, (113, 43, 157, 80), dark(215), grow=1)
    for i, t in enumerate(('Just doing', 'my duty,', 'pal!')):
        put(p, 134, 48 + i * 11, t, 10.5, (30, 30, 40), wght=500)


def chart(rows):
    def edit(p: Pixels) -> None:
        """Q_TIM 031/032, the rows under TOP RANKING."""
        for y0, y1, y, text, strength in rows:
            for x in range(p.w):
                for yy in range(y0, y1):
                    p.px[yy][x] = p.px[y0 - 1][x]
            lay = [im.point(lambda a: round(a * strength)) for im in layers(text, ROUND, 12.5, wght=500)]  # faded: black at half strength
            blit(p, 8 + lay[1].size[0] / 2, y, lay, ink=BLACK)
    return edit


CHART = [(49, 73, 57, '1. “One Summer Love” - Shima', 1), (75, 98, 82, '2. “In a Flash” - S. WAT', 1),
         (98, 112, 107, '3. “Catch the Love Goddess” - Yuka', 1)]
CHART_MISA = [(49, 73, 57, '1. “Realize Tomorrow” - MISA', 1), (75, 98, 82, '2. “One Summer Love” - Shima', .5),
              (98, 112, 107, '3. “In a Flash” - S. WAT', .5)]

def disc_prompts(p: Pixels) -> None:
    """STAFF 078, what New Game on Disc 2 shows: "DISC 1 に" y 0..37, "入れかえてください" y 39..63, the same for DISC 2 64 rows
    lower, "DISCが違います" y 128..160, "確認中です" y 161..187. (GRP 000 is an earlier version of the same card.)"""
    empty = p.px[220][250]
    brown = dict(ink=WHITE, wght=650, edge=2.5, edgec=(74, 34, 24), cut=.5)
    for top in (0, 64):
        p.fill(180, top, 256, top + 38, empty)
        p.fill(0, top + 39, 256, top + 64, empty)
        put(p, 4 + 88, top + 51, 'Please insert this disc', 18, **brown)
    p.fill(0, 128, 256, 224, empty)
    put(p, 4 + 62, 144, 'Wrong disc', 24, WHITE, wght=700, edge=3, edgec=(255, 24, 74), cut=.5)
    put(p, 4 + 56, 172, 'Checking disc', 18, **brown)


TITLE = ("MISA'S", 'MAGICAL  TALE')


def logo(p: Pixels, x0: int, x1: int, middle: float, big: float, small: float, edge: float, shadow) -> None:
    """The title in the original logo's colours: pink to white to lavender letters on a wide gold-brown edge, with a shadow."""
    parts = [layers(t, 'CinzelDecorative-Black.ttf', n, edge=edge, stretch=1.3) for t, n in zip(TITLE, (big, small))]
    gap = round(small * .12)
    w, h = sum(o.size[0] for _, o in parts) + gap, max(o.size[1] for _, o in parts)
    ink, out = Image.new('L', (w, h)), Image.new('L', (w, h))
    x = 0
    for a, o in parts:                      # both words on one base line
        ink.paste(a, (x, h - a.size[1]))
        out.paste(ImageChops.lighter(o, out.crop((x, h - o.size[1], x + o.size[0], h))), (x, h - o.size[1]))
        x += o.size[0] + gap
    ink, out = (im.resize((x1 - x0, h), Image.BICUBIC) for im in (ink, out))
    y0 = round(middle - h / 2)
    if shadow:
        blit(p, (x0 + x1) / 2 + 3, middle + 3, (Image.new('L', out.size), out.filter(ImageFilter.GaussianBlur(1.5)).point(lambda v: v * 7 // 10)),
             ink=BLACK, edge=(45, 30, 15))
    cache: dict = {}
    for y in range(h):
        t = min(1, max(0, (y - h * .16) / (h * .68)))
        top, mid, low = (255, 128, 178), (255, 255, 255), (150, 140, 216)
        a, b, f = (top, mid, t / .45) if t < .45 else (mid, low, (t - .45) / .55)
        fill = [a[k] + (b[k] - a[k]) * f for k in range(3)]
        gold = [c * (1.12 - .35 * t) for c in (140, 92, 18)]
        for x in range(out.size[0]):
            if not (0 <= x0 + x < p.w and 0 <= y0 + y < p.h):
                continue
            i, o = ink.getpixel((x, y)) / 255, out.getpixel((x, y)) / 255
            if o < .04:
                continue
            under = p.rgb(x0 + x, y0 + y) or (0, 0, 0)
            c = tuple(min(255, round(fill[k] * i + gold[k] * max(0, o - i) + under[k] * (1 - o))) for k in range(3))
            if c not in cache:
                cache[c] = p.nearest(c)
            p.px[y0 + y][x0 + x] = cache[c]


def inside(poly):
    """Is (x, y) inside the polygon?"""
    def test(x, y):
        hit = False
        for (xa, ya), (xb, yb) in zip(poly, poly[1:] + poly[:1]):
            if (ya > y) != (yb > y) and x < (xb - xa) * (y - ya) / (yb - ya) + xa:
                hit = not hit
        return hit
    return test


def smooth(p: Pixels, cells: set, known, passes: int = 12) -> None:
    """Fill cells from the known colours around them, then even the fill out so that no streaks are left."""
    inpaint(p, cells, known=known)
    col = {q: p.rgb(*q) or (0, 0, 0) for q in cells}
    for _ in range(passes):
        new = {}
        for x, y in cells:
            n = [col.get(q) or p.rgb(*q) or (0, 0, 0) for q in ((x - 2, y), (x + 2, y), (x, y - 1), (x, y + 1), (x, y))
                 if 0 <= q[0] < p.w and 0 <= q[1] < p.h]
            n = [c for c in n if known(c)] or [col[x, y]]
            new[x, y] = tuple(sum(c[k] for c in n) / len(n) for k in range(3))
        col = new
    cache: dict = {}
    for (x, y), c in col.items():
        c = tuple(round(v) for v in c)
        if c not in cache:
            cache[c] = p.nearest(c)
        p.px[y][x] = cache[c]


def title(p: Pixels) -> None:
    """B_TIM 114, the title screen's ミサの魔法物語."""
    hull = inside([(12, 62), (26, 27), (40, 5), (120, 16), (126, 7), (206, 7), (214, 22), (250, 19), (500, 20), (511, 40), (508, 68),
                   (494, 77), (445, 78), (430, 71), (360, 69), (345, 74), (300, 78), (150, 79), (50, 78), (14, 68)])
    smooth(p, {(x, y) for x in range(8, 512) for y in range(4, 80) if hull(x, y)},
           passes=40,
           known=lambda c: c[0] > 185 and c[0] - 65 < c[1] < c[0] - 12 and c[2] < c[1] - 18)
    logo(p, 14, 500, 42, 58, 45, 3.2, True)


def advert(p: Pixels) -> None:
    """F_TIM 156, 魔法少女育成シミュレーション / ミサの魔法物語 / '98年春発売予定."""
    wipe(p, (50, 26, 282, 42), lambda c: min(c) > 105, grow=2)
    area = inside([(6, 76), (18, 37), (130, 36), (139, 44), (310, 46), (318, 58), (314, 88), (56, 89), (8, 82)])
    smooth(p, {(x, y) for x in range(5, 319) for y in range(35, 90) if area(x, y)}, passes=30,
           known=lambda c: max(c) < 175 and c[2] > c[1] + 8)
    wipe(p, (12, 150, 322, 193), lambda c: min(c) > 150 or (c[0] > 190 and c[1] < 90), grow=3)
    put(p, 160, 33, 'Magical Girl Raising Simulation', 13, WHITE, font=SERIF, stretch=W512)
    logo(p, 10, 312, 61, 36, 28, 2, False)
    put(p, 72, 172, 'Coming', 30, WHITE, font=SERIF, stretch=W512)
    put(p, 195, 172, 'Spring', 30, (250, 20, 20), font=SERIF, stretch=W512, edge=1, edgec=WHITE)
    put(p, 287, 172, '’98', 30, WHITE, font=SERIF, stretch=W512)


SIGNS = [
    ('B_TIM.WCW', 114, title), ('F_TIM.WCW', 156, advert), ('STAFF.WCW', 78, disc_prompts),
    ('B_TIM.WCW', 103, graduation('128th')), ('B_TIM.WCW', 104, graduation('131st')),
    ('B_TIM.WCW', 102, takoyaki((226, 124, 22, (198, 108, 258, 138)), (307, 144, 22, (264, 128, 352, 160)), (470, 110, 15, (426, 101, 512, 121)))),
    ('F_TIM.WCW', 41, takoyaki(None, (262, 151, 20, (236, 135, 286, 168)), (463, 116, 15, (416, 106, 506, 126)))),
    ('F_TIM.WCW', 46, takoyaki((299, 190, 22, (270, 172, 347, 206)))), ('F_TIM.WCW', 65, takoyaki((299, 190, 22, (270, 172, 347, 206)))),
    ('F_TIM.WCW', 48, stage(42, 236, 282)), ('F_TIM.WCW', 56, stage(39, 228, 264, lambda x, y: 222 < x < 240 and y > 63)),
    ('F_TIM.WCW', 57, stage(42, 231, 267)), ('F_TIM.WCW', 54, cooking),
    ('F_TIM.WCW', 58, gate), ('F_TIM.WCW', 59, cotton_candy), ('F_TIM.WCW', 91, cinderella), ('F_TIM.WCW', 98, blackboard),
    ('F_TIM.WCW', 72, newspaper), ('F_TIM.WCW', 123, poster_shima), ('F_TIM.WCW', 125, poster_misa),
    ('F_TIM.WCW', 124, comic_show), ('B_TIM.WCW', 106, comic_show_empty), ('STAFF.WCW', 48, comic_show_small),
    ('F_TIM.WCW', 122, bath_salts), ('F_TIM.WCW', 131, cd_sales), ('F_TIM.WCW', 132, drama),
    ('Q_TIM.WCW', 17, tag), ('Q_TIM.WCW', 31, chart(CHART)), ('Q_TIM.WCW', 32, chart(CHART_MISA)),
    ('STAFF.WCW', 23, gate_small), ('STAFF.WCW', 50, cd_sales_small),
    ('STAFF.WCW', 66, fin(288, 186, (276, 170, 306, 202), BLACK)), ('STAFF.WCW', 67, fin(292, 200, (278, 186, 310, 215), BLACK)),
    ('STAFF.WCW', 69, fin(288, 200, (278, 184, 308, 216), WHITE, BLACK)),
    ('STAFF.WCW', 70, fin(280, 195, (262, 176, 304, 214), WHITE, BLACK, 26)),
    ('STAFF.WCW', 71, fin(280, 197, (260, 178, 304, 216), WHITE, BLACK, 26)),
    ('STAFF.WCW', 77, fin(276, 185, (250, 158, 306, 212), WHITE, None, 30)),
]
