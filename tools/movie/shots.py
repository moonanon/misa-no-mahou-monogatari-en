"""Take the Japanese lettering out of a movie's pictures and put English in (numpy, OpenCV, Pillow).

The letters are never blurred or boxed: what they hide is taken from frames of the same shot without them, moved to follow
the camera. Pictures are float RGB, h x w x 3. Frame numbers are the disc's own (the first is 1).
"""
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from pathlib import Path

FONTS = Path(__file__).resolve().parents[2] / 'src' / 'font'
SS = 8          # lettering is drawn this many times larger


def grey(im: np.ndarray) -> np.ndarray:
    return (im @ [.299, .587, .114]).astype(np.float32)


def follow(ref: np.ndarray, frame: np.ndarray, use: np.ndarray, start=None) -> np.ndarray:
    """2x3 matrix that takes a point of `frame` to `ref`, from the pixels where `use` is set."""
    m = np.eye(2, 3, dtype=np.float32) if start is None else start.copy()
    stop = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 80, 1e-5)
    return cv2.findTransformECC(grey(frame), grey(ref), m, cv2.MOTION_AFFINE, stop, use.astype(np.uint8) * 255, 3)[1]


def moved(ref: np.ndarray, m: np.ndarray, border=cv2.BORDER_REPLICATE) -> np.ndarray:
    """`ref` as `frame` sees it."""
    return cv2.warpAffine(ref.astype(np.float32), m, ref.shape[1::-1], flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=border)


def soft(mask: np.ndarray, blur: float = 1.2) -> np.ndarray:
    """1 inside the mask, falling to 0 just outside it."""
    m = mask.astype(np.float32)
    return np.maximum(m, cv2.GaussianBlur(cv2.dilate(m, np.ones((3, 3))), (0, 0), blur))[..., None]


def grow(mask: np.ndarray, n: int) -> np.ndarray:
    return cv2.dilate(mask.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * n + 1, 2 * n + 1))) > 0


def lettering(text: str, font: str, size: float, w: int, h: int, cx: float, base: float, wght: int = 0, track: float = 0,
              stretch: float = 1) -> np.ndarray:
    """Coverage 0..1 of one line centred on cx, its base line at `base`."""
    f = ImageFont.truetype(str(FONTS / font), round(size * SS))
    if wght:
        f.set_variation_by_axes([wght, 100] if 'Fredoka' in font else [wght])
    long = sum(f.getlength(c) + track * SS for c in text) - track * SS
    im = Image.new('L', (round(long) + 4 * SS, h * SS))
    d, x = ImageDraw.Draw(im), 2. * SS
    for c in text:
        d.text((x, round(base * SS)), c, font=f, fill=255, anchor='ls')
        x += f.getlength(c) + track * SS
    out = Image.new('L', (w * SS, h * SS))
    im = im.resize((round(im.width * stretch), im.height), Image.BICUBIC)
    out.paste(im, (round(cx * SS - im.width / 2), 0))
    return np.asarray(out.resize((w, h), Image.BOX), np.float32) / 255


def caption(im: np.ndarray, ink: np.ndarray, strength: float) -> np.ndarray:
    """White letters over a soft dark halo, as the original captions are."""
    halo = cv2.GaussianBlur(cv2.dilate(ink, np.ones((3, 3))), (0, 0), 1.6)[..., None].clip(0, 1) * .8 * strength
    a = ink[..., None] * strength
    return (im * (1 - halo) + 25 * halo) * (1 - a) + 242 * a


def fading_caption(frames: dict, text: str, box: tuple, clean: int, first: int, full: tuple, last: int, base: float,
                   size: float = 21, after: int = 0, people: bool = False) -> dict:
    """A caption that holds still while the camera drifts. `clean`: a frame of the shot without it; it shows from
    `first` to `last` and is solid from full[0] to full[1]. Before that it fades in; after it, it fades out, or (`after`: a
    frame of the next scene) the whole shot dissolves. `people`: somebody passes behind the letters."""
    h, w, _ = frames[clean].shape
    x0, y0, x1, y1 = box
    inside = np.zeros((h, w), bool)
    inside[y0:y1, x0:x1] = True
    away = ~inside
    away[:4] = away[-4:] = away[:, :4] = away[:, -4:] = False
    away_in = away.copy()
    away_in[:, :40] = away_in[:, -40:] = away_in[:12] = away_in[-12:] = False
    ref, step, back, steps = frames[clean], None, {}, {}
    numbers = range(first, (full[1] if after else last) + 1)
    for n in numbers if clean < first else reversed(numbers):
        step = steps[n] = follow(ref, frames[n], away, step)
        back[n] = moved(ref, step)
    if after:                       # the camera goes on as it went
        a, b = steps[full[1] - 12], steps[full[1]]
        for n in range(full[1] + 1, last + 1):
            back[n] = moved(ref, (b + (b - a) * (n - full[1]) / 12).astype(np.float32))
        at, mix = (0, 0), {}        # the next scene moves too: line it up frame by frame, backwards from where it stands alone
        for n in range(last, full[1], -1):
            best = None
            for dx in range(at[0] - 3, at[0] + 4):
                for dy in range(at[1] - 2, at[1] + 3):
                    e = np.roll(frames[after], (dy, dx), (0, 1)) - back[n]
                    d = frames[n] - back[n]
                    e, d = e[away_in][::3], d[away_in][::3]
                    share = float(np.clip((d * e).sum() / (e * e).sum(), 0, 1))
                    error = float(((d - e * share) ** 2).mean())
                    if best is None or error < best[0]:
                        best = error, (dx, dy), share
            _, at, share = best
            m = np.float32([[1, 0, -at[0]], [0, 1, -at[1]]])
            mix[n] = back[n] + (moved(frames[after], m) - back[n]) * share
    solid = range(full[0], full[1] + 1)
    mean = np.median([frames[n] - back[n] for n in solid], 0)
    letters = grow((np.abs(mean).max(-1) > 14) & inside, 2)
    shown = np.median([frames[n] for n in solid], 0)
    typical = grey(shown)
    left = np.median([(grey(frames[n]) + 1) / (grey(back[n]) + 1) for n in solid], 0)     # what the dark halo leaves of the picture
    stroke = letters & ((typical - cv2.erode(typical, np.ones((7, 7))) > 40) & (typical > 105) | (left < .3))
    left = np.where(letters & ~stroke, left, 1).clip(.3, 1)
    weight = (~letters).astype(np.float32)
    near = np.maximum(cv2.GaussianBlur(weight, (0, 0), 4), .02)[..., None]
    fine = lambda p: p - cv2.GaussianBlur(p.astype(np.float32), (0, 0), 3)

    out = {}
    ink = lettering(text, 'Fredoka.ttf', size, w, h, (x0 + x1) / 2, base, 500)
    k = soft(letters)
    for n in range(first, last + 1):
        im = frames[n].astype(np.float32)
        fill = back[n]
        if after and n > full[1]:
            fill = mix[n]
        d = im - fill
        if after and n > full[1]:
            a, b = fine(d)[letters], fine(mean)[letters]
        else:
            a, b = d[letters], mean[letters]
        strength = 1. if n in solid else float(np.clip((a * b).sum() / (b * b).sum(), 0, 1))
        if people:
            bare = (im / (1 - (1 - left) * strength)[..., None]).clip(0, 255).astype(np.uint8)
            bare = cv2.inpaint(bare, stroke.astype(np.uint8) * 255, 3, cv2.INPAINT_TELEA)
            bare = cv2.medianBlur(bare, 3).astype(np.float32)
            seen = (~stroke).astype(np.float32)
            off = cv2.GaussianBlur((np.abs(bare - fill).max(-1) * seen).astype(np.float32), (0, 0), 2) / np.maximum(
                cv2.GaussianBlur(seen, (0, 0), 2), .05)
            s = soft(cv2.morphologyEx(grow(off > 26, 3).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((13, 13))) > 0)
            fill = fill * (1 - s) + bare * s
        else:                   # light that moves over the shot: carry it across from around the letters
            spill = cv2.GaussianBlur((d * weight[..., None]).astype(np.float32), (0, 0), 4) / near
            fill = fill + spill.clip(-60, 60)
        if strength < .04:
            continue
        out[n] = caption(im * (1 - k) + fill * k, ink, strength)
    return out


def onto(m: np.ndarray, frame: np.ndarray) -> np.ndarray:
    """`frame` as its reference sees it (the reverse of `moved`)."""
    return cv2.warpAffine(frame.astype(np.float32), m, frame.shape[1::-1], flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def slanted(lines: list, corners: list, w: int, h: int, size: tuple) -> np.ndarray:
    """Coverage of lines of text on a surface seen at an angle. `lines`: (text, font, size, weight, tracking, centre, base
    line) on a flat canvas of `size`; `corners`: where its corners are in the picture (from the top left, clockwise)."""
    cw, ch = size
    flat = np.zeros((ch * SS, cw * SS), np.float32)
    for text, font, points, wght, track, cx, base in lines:
        f = ImageFont.truetype(str(FONTS / font), round(points * SS))
        if wght:
            f.set_variation_by_axes([wght, 100] if 'Fredoka' in font else [wght])
        im = Image.new('L', (cw * SS, ch * SS))
        x = cx * SS - (sum(f.getlength(c) + track * SS for c in text) - track * SS) / 2
        for c in text:
            ImageDraw.Draw(im).text((x, base * SS), c, font=f, fill=255, anchor='ls')
            x += f.getlength(c) + track * SS
        flat = np.maximum(flat, np.asarray(im, np.float32) / 255)
    big = 4
    t = cv2.getPerspectiveTransform(np.float32([[0, 0], [cw, 0], [cw, ch], [0, ch]]) * SS, np.float32(corners) * big)
    return cv2.resize(cv2.warpPerspective(flat, t, (w * big, h * big), flags=cv2.INTER_AREA), (w, h), interpolation=cv2.INTER_AREA)


def black_sign(frames: dict, first: int, last: int, lines: list, corners: list, size: tuple) -> dict:
    """White letters on a black board, the camera closing in. `corners`: the board's face in frame `first`."""
    ref = frames[first]
    h, w, _ = ref.shape
    face = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(face, np.int32(corners), 1)
    face = cv2.erode(face, np.ones((9, 9))) > 0
    old = grow((grey(ref) > 34) & face, 3) & face
    bare = cv2.inpaint(ref.clip(0, 255).astype(np.uint8), old.astype(np.uint8) * 255, 5, cv2.INPAINT_TELEA).astype(np.float32)
    ink = slanted(lines, corners, w, h, size)
    white = np.median(ref[(grey(ref) > 190) & face], 0)
    new = bare * (1 - ink[..., None]) + white * ink[..., None]
    change = soft(old | grow(ink > .02, 1), .8)
    out, step = {}, None
    for n in range(first, last + 1):
        step = follow(ref, frames[n], np.ones((h, w), bool), step)
        k = moved(change, step)
        k = (k[..., None] if k.ndim == 2 else k).clip(0, 1)
        out[n] = frames[n] * (1 - k) + moved(new, step) * k
    return out


def stone_sign(frames: dict, first: int, last: int, middle: int, face: list, lines: list, corners: list, size: tuple) -> dict:
    """Dark letters cut in a pale stone, with light and petals passing in front. `face`: the outline of the lettered part;
    `corners`: where the text canvas lies; both in frame `middle`."""
    h, w, _ = frames[middle].shape
    every = np.ones((h, w), bool)
    steps, step = {}, None
    for n in [*range(middle, last + 1), *range(middle - 1, first - 1, -1)]:
        step = steps[n] = follow(frames[middle], frames[n], every, None if n == middle else steps[n - 1 if n > middle else n + 1])
    ref = np.median([onto(steps[n], frames[n]) for n in steps], 0).astype(np.float32)
    inside = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(inside, np.int32(face), 1)
    around = cv2.morphologyEx(grey(ref), cv2.MORPH_CLOSE, np.ones((17, 17)))
    old = grow((around - grey(ref) > 17) & (inside > 0), 2)
    bare = cv2.inpaint(ref.clip(0, 255).astype(np.uint8), old.astype(np.uint8) * 255, 4, cv2.INPAINT_TELEA).astype(np.float32)
    ink = slanted(lines, corners, w, h, size)[..., None]
    light = np.roll(ink, (1, 1), (0, 1))
    new = bare + 16 * (light - ink).clip(0, 1)
    new = new * (1 - .82 * ink) + np.float32([72, 66, 78]) * .82 * ink
    touched = soft(old | grow(np.maximum(ink, light)[..., 0] > .02, 1), .8)
    out = {}
    for n in range(first, last + 1):
        there = moved(ref, steps[n])
        pink = lambda p: p[..., 0] - p[..., 1]
        petal = ((pink(frames[n]) - pink(there) - 9) / 9).clip(0, 1) * ((frames[n][..., 0] - 165) / 30).clip(0, 1)   # pink, and not a dark letter's edge
        clear = 1 - cv2.GaussianBlur(petal.astype(np.float32), (0, 0), .5)
        light = (frames[n] - there) * clear[..., None]          # the rays, without the old letters' outlines
        light = cv2.GaussianBlur(light, (0, 0), 1.6) / np.maximum(cv2.GaussianBlur(clear, (0, 0), 1.6), .05)[..., None]
        k = moved(touched, steps[n]).clip(0, 1)
        k = (k if k.ndim == 2 else k[..., 0])[..., None] * clear[..., None]
        out[n] = frames[n] * (1 - k) + (moved(new, steps[n]) + light) * k
    return out


def ticker(frames: dict, first: int, last: int, ref_at: int, strip: tuple, text: str, size: float, base: float, left: float,
           speed: float) -> dict:
    """White news text running across a television while the camera draws back. Everything is measured in frame `ref_at`:
    `strip` = the part of the screen the text runs through, `left` = where the text starts there, `speed` = px a frame."""
    ref = frames[ref_at]
    h, w, _ = ref.shape
    x0, y0, x1, y1 = strip
    use = np.ones((h, w), bool)
    use[y0 - 4:y1 + 4] = False
    steps, step = {}, None
    for n in range(ref_at, min(frames) - 1, -1):
        step = steps[n] = follow(ref, frames[n], use, step)
    for n in range(ref_at + 1, last + 1):
        steps[n] = follow(ref, frames[n], use, steps[n - 1])
    seen = []
    for n in steps:                 # the art behind the text: the text is brighter, and moves
        im = cv2.warpAffine(frames[n].astype(np.float32), steps[n], (w, h), flags=cv2.INTER_CUBIC, borderValue=(999, 999, 999))
        ok = cv2.warpAffine(np.ones((h, w), np.float32), steps[n], (w, h)) > .99
        seen.append(np.where(ok[..., None], im, np.nan))
    bare = np.nanpercentile(seen, 30, 0).astype(np.float32)
    zone = np.zeros((h, w), np.float32)
    zone[y0:y1, x0:x1] = 1
    f = ImageFont.truetype(str(FONTS / 'Fredoka.ttf'), round(size * SS))
    f.set_variation_by_axes([600, 100])
    out = {}
    for n in range(first, last + 1):
        big = Image.new('L', (w * SS, h * SS))
        ImageDraw.Draw(big).text(((left + speed * (ref_at - n)) * SS, base * SS), text, font=f, fill=255, anchor='ls')
        ink = np.asarray(big.resize((w, h), Image.BOX), np.float32) / 255 * zone
        glow = cv2.GaussianBlur(ink, (0, 0), 1.2)[..., None] * .35
        new = bare * (1 - glow) + 235 * glow
        new = new * (1 - ink[..., None]) + np.float32([250, 246, 255]) * ink[..., None]
        there = grow(np.abs(onto(steps[n], frames[n]) - bare).max(-1) > 24, 3) | grow(ink > .02, 3)
        k = moved(soft(there, 1)[..., 0] * zone, steps[n]).clip(0, 1)
        k = k[..., None] if k.ndim == 2 else k
        out[n] = frames[n] * (1 - k) + moved(new, steps[n]) * k
    return out


def title_logo(w: int, h: int, x0: int, x1: int, middle: float) -> tuple[np.ndarray, np.ndarray]:
    """Coverage of the English title's letters, and of the letters with their edge, as on the title screen."""
    import sys
    sys.path.append(str(Path(__file__).resolve().parents[1] / 'gfx'))
    from draw import layers
    from signs import TITLE
    parts = [layers(t, 'CinzelDecorative-Black.ttf', n, edge=2.2, stretch=.82) for t, n in zip(TITLE, (56, 43))]
    gap = 4
    wide, tall = sum(o.size[0] for _, o in parts) + gap, max(o.size[1] for _, o in parts)
    out = []
    for k in (0, 1):
        im, x = Image.new('L', (wide, tall)), 0
        for p in parts:
            im.paste(p[k], (x, tall - p[k].size[1]))
            x += p[1].size[0] + gap
        full = Image.new('L', (w, h))
        full.paste(im.resize((x1 - x0, tall), Image.LANCZOS), (x0, round(middle - tall / 2)))
        out.append(np.asarray(full, np.float32) / 255)
    return out[0], np.maximum(*out)


def logo(frames: dict, reveal: int, dark: tuple, colour: int, still: tuple, last: int, x0: int, x1: int, middle: float) -> dict:
    """The opening's logo: uncovered by a passing ring of light (from `reveal`), dark on black (`dark`), a flash, then in
    colour on clouds (from `colour`, unchanged through `still`), fading to white by `last`."""
    h, w, _ = frames[reveal].shape
    night = np.median([frames[n] for n in range(dark[0], dark[1] + 1)], 0).astype(np.float32)
    plate = np.median([frames[n] for n in range(still[0], still[1] + 1)], 0).astype(np.float32)
    old = cv2.morphologyEx((grey(night) > 38).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5))) > 0
    old[:60] = old[135:] = False
    ys = np.nonzero(old.any(1))[0]
    top, low = int(ys[0]) - 7, int(ys[-1]) + 7
    letters, whole = title_logo(w, h, x0, x1, middle)
    ink, edge = letters[..., None], (whole - letters).clip(0, 1)[..., None]
    body = whole[..., None]

    # the clouds behind the old logo: their colours from around it, their grain from just below
    hole = grow(old, 5)
    keep = (~hole).astype(np.float32)[..., None]
    wide = lambda p, s: cv2.GaussianBlur(p.astype(np.float32), (0, 0), s)
    near = lambda s: wide(plate * keep, s) / np.maximum(wide(keep[..., 0], s), 1e-3)[..., None]
    grain = np.roll(plate - wide(plate, 5), -(low - top), 0)
    clouds = plate * (1 - soft(hole)) + (near(9) + grain) * soft(hole)

    t = ((np.arange(h) - (middle - 18)) / 36).clip(0, 1)[:, None, None]
    fill = np.where(t < .45, np.float32([255, 128, 178]) * (1 - t / .45) + 255 * t / .45,
                    255 * (1 - (t - .45) / .55) + np.float32([140, 140, 222]) * (t - .45) / .55).astype(np.float32)
    gold = np.float32([150, 100, 45]) * (1.12 - .35 * t)
    shade = wide(np.roll(whole, (2, 2), (0, 1)), 1.6)[..., None] * .55
    day = clouds * (1 - shade) + np.float32([45, 30, 25]) * shade
    day = day * (1 - body) + fill * ink + gold * edge

    def between(im: np.ndarray, a: int, b: int, edge_at=None) -> np.ndarray:
        """Rows a to b filled from the rows just outside, following the ring of light where there is one."""
        new = im.astype(np.float32).copy()
        up, down = im[a - 5:a].mean(0), im[b:b + 5].mean(0)
        xs = np.arange(w, dtype=np.float32)
        for y in range(a, b):
            s = (y - a) / (b - a)
            u, d = up, down
            if edge_at is not None:
                u, d = (np.stack([np.interp(xs - edge_at[y] + edge_at[k], xs, row[:, c]) for c in range(3)], -1) for k, row in ((a - 3, up), (b + 2, down)))
            new[y] = u * (1 - s) + d * s
        return new

    ea, eb = min(top, int(np.nonzero(whole.any(1))[0][0]) - 2), max(low, int(np.nonzero(whole.any(1))[0][-1]) + 3)
    metal, rim = (np.median(night[m], 0) for m in ((grey(night) > 55) & (grey(night) < 95) & old, (grey(night) > 135) & old))
    out = {}
    for n in range(reveal, dark[1] + 1):
        im = frames[n].astype(np.float32)
        bright = im.min(-1) > 205
        run = np.where(bright.any(1), bright.argmax(1), w + 30).astype(np.float32)
        run = cv2.GaussianBlur(cv2.medianBlur(run[:, None], 5), (1, 0), 0, sigmaY=1.5)[:, 0] if run.min() < w else run
        shown = ((run[:, None] - 1 - np.arange(w)) / 3).clip(0, 1)[..., None].astype(np.float32)
        empty = between(im, top, low, run if run[top:low].max() < w else None)
        rows = np.zeros((h, w, 1), np.float32)
        rows[top:low] = 1
        base = im * (1 - shown * rows) + empty * shown * rows
        a = body * shown
        lit = metal * ink + rim * edge
        out[n] = base * (1 - a) + lit * shown

    far = np.zeros((h, w), bool)
    far[:42] = far[162:] = True
    halo_of = lambda m: [wide(m.astype(np.float32), s)[..., None] for s in (2.5, 7, 16)]
    old_halo, new_halo = halo_of(old), halo_of(whole)
    core, ring = cv2.erode(old.astype(np.uint8), np.ones((2, 2))) > 0, grow(old, 26) & ~grow(old, 1)
    core[:, x0 + 110:] = False      # past the first word the old logo is one white blot
    for n in range(dark[1] + 1, still[0]):          # the flash: how the old logo shines, given to the new one
        im = frames[n].astype(np.float32)
        gain = [np.linalg.lstsq(np.stack([clouds[far][:, c], night[far][:, c], np.ones(far.sum())], -1), im[far][:, c], rcond=None)[0] for c in range(3)]
        back = np.stack([clouds[..., c] * gain[c][0] + between(night, top, low)[..., c] * gain[c][1] + gain[c][2] for c in range(3)], -1)
        shine = np.zeros_like(im)
        face = np.zeros_like(im)
        for c in range(3):
            a = np.stack([g[ring][:, 0] for g in old_halo], -1)
            amount = np.linalg.lstsq(a, (im - back)[ring][:, c], rcond=None)[0]
            shine[..., c] = sum(g[..., 0] * v for g, v in zip(new_halo, amount))
            a, b = plate[core][:, c], im[core][:, c]
            share = float(np.clip(((a - a.mean()) * (b - b.mean())).sum() / ((a - a.mean()) ** 2).sum(), 0, 1))
            face[..., c] = np.median(b) + share * (day[..., c] - np.median(a))
        new = (back + shine).clip(0, 255) * (1 - body) + face.clip(0, 255) * body
        k = np.zeros((h, w), np.float32)
        k[ea - 22:eb + 22] = 1
        k = wide(k, 5)[..., None]
        out[n] = im * (1 - k) + new * k

    change = soft(hole | grow(shade[..., 0] > .02, 1), .8)
    detail = lambda p: p - wide(p, 6)
    for n in range(still[0], last + 1):
        im = frames[n].astype(np.float32)
        a, b = detail(im)[far], detail(plate)[far]
        share = 1. if n <= still[1] else float(np.clip((a * b).sum() / (b * b).sum(), 0, 1))
        if n <= still[1]:
            out[n] = im * (1 - change) + (day + (im - plate)[far].mean(0)) * change
        elif share > .02:
            left = wide(im - plate * share, 9)      # the white coming over it, without the old logo's outlines
            out[n] = im * (1 - change) + (day * share + left) * change
    return out
