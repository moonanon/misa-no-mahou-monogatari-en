"""The subtitles of captions.py, drawn on the frames. White letters with a black edge at the bottom of the picture."""
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import captions

FONT = Path(__file__).resolve().parents[2] / 'src' / 'font' / 'Nunito-Bold.ttf'
FPS, CHUNK = 15, 120
SIZE, ROW, LAST, WIDTH, FADE = 26, 31, 24, 590, .15     # drawn at twice the movie's size; LAST: the last row's middle above the bottom


@lru_cache(8)
def drawn(text: str, w: int, h: int) -> tuple[np.ndarray, np.ndarray]:
    """(colour, cover) of a subtitle."""
    font, rows = ImageFont.truetype(str(FONT), SIZE), text.split('\n')
    if len(rows) > 2 or (wide := max(map(font.getlength, rows))) > WIDTH:
        raise SystemExit(f'subtitle {text!r}: {len(rows)} rows, {wide:.0f} of {WIDTH} pixels wide')
    fill, edge = Image.new('L', (2 * w, 2 * h)), Image.new('L', (2 * w, 2 * h))
    for n, row in enumerate(rows):
        at = w, 2 * h - LAST - ROW * (len(rows) - 1 - n)
        ImageDraw.Draw(fill).text(at, row, font=font, anchor='mm', fill=255)
        ImageDraw.Draw(edge).text(at, row, font=font, anchor='mm', fill=255, stroke_width=3)
    fill, edge = (np.asarray(i, float).reshape(h, 2, w, 2).mean((1, 3))[..., None] / 255 for i in (fill, edge))
    return 255 * fill / np.maximum(edge, 1e-6), edge


def frames(name: str) -> set[int]:
    """The frames of a movie that carry a subtitle. Frame 1 is shown at 0 s."""
    return {n for a, b, _ in captions.SPEECH.get(name, []) for n in range(int(np.ceil(a * FPS)) + 1, int(np.ceil(b * FPS)) + 1)}


def on(name: str, number: int, picture: np.ndarray) -> np.ndarray:
    t = (number - 1) / FPS
    for a, b, text in captions.SPEECH.get(name, []):
        if a <= t < b:
            colour, cover = drawn(text, picture.shape[1], picture.shape[0])
            cover = cover * min(1, (t - a) / FADE + .3, (b - t) / FADE + .3)
            return picture * (1 - cover) + colour * cover
    return picture


def runs(name: str, taken: set[int]) -> list[tuple[int, int]]:
    """The subtitled frames no redrawn shot covers, as (first, last) of at most CHUNK frames."""
    out = []
    for n in sorted(frames(name) - taken):
        if out and n == out[-1][1] + 1 and n - out[-1][0] < CHUNK:
            out[-1] = out[-1][0], n
        else:
            out.append((n, n))
    return out
