#!/usr/bin/python3
"""Before | after of one shot, without building.

    /usr/bin/python3 -I tools/movie/preview.py FILE.str MOVIE SHOT OUT.png [STEP]     # MOVIE as in plan.py, SHOT counts from 0
"""
import site
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent)]
sys.path.append(site.getusersitepackages())     # numpy and OpenCV (-I leaves them out)
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

import mdec  # noqa: E402
import pixels  # noqa: E402
import plan  # noqa: E402


def main() -> None:
    movie = mdec.Movie(Path(sys.argv[1]).read_bytes())
    first, last, make = plan.MOVIES[sys.argv[2]][int(sys.argv[3])]
    frames = {}
    for n in range(first, last + 1):
        _, w, h = movie.head(n)
        frames[n] = pixels.decode(*mdec.parse(movie.data(n), w * h // 256 * 6), w, h)
    new = make(frames)
    picked = sorted(new)[::int(sys.argv[5]) if len(sys.argv) > 5 else max(1, len(new) // 15)]
    cols = 3
    sheet = Image.new('RGB', (cols * 2 * w + cols * 8, -(-len(picked) // cols) * h))
    for i, n in enumerate(picked):
        pair = np.hstack([frames[n], new[n]]).clip(0, 255).round().astype(np.uint8)
        im = Image.fromarray(pair)
        ImageDraw.Draw(im).text((3, 3), str(n), fill=(255, 255, 0))
        sheet.paste(im, (i % cols * (2 * w + 8), i // cols * h))
    sheet.save(sys.argv[4])


if __name__ == '__main__':
    main()
