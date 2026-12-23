#!/usr/bin/python3 -I
"""Play the movies with English lettering in Beetle and ReARMed, which decode movies more strictly than PCSX-Redux.

    /usr/bin/python3 -I tools/emu/movies.py        # sheets -> build/second/movies-<core>-<movie>.png; look at them

The opening (MISA04 and MISAOP) plays from power-on; movies 7 and 8 from the movie test (debug flag, Square on the title,
MOVE, the file's number). At most four emulators at once.
"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE)]
from drive import buttons  # noqa: E402
from second import CORES, FOLDER, STARTS  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

D1, D2 = (next((REPO / 'build').glob(f'*(Disc {n})*(English).cue')) for n in (1, 2))


def test(number: int) -> str:
    return (',4100:square,' + ','.join(f'{4260 + 60 * i}:down' for i in range(7)) + ',4800:confirm,'
            + ','.join(f'{4920 + 60 * i}:up' for i in range(number)) + f',{5000 + 60 * number}:confirm')


RUNS = [('opening', D1, None, range(3000, 5700, 40)), ('7', D1, test(7), range(5900, 8800, 50)), ('8', D2, test(8), range(5550, 7100, 30))]


def play(job: tuple) -> str:
    core, (name, disc, script, shots) = job
    out = REPO / 'build' / 'second' / f'movies-{core}-{name}'
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob('f*.png'):
        old.unlink()
    starts = STARTS[core] if disc == D1 else STARTS[core].rsplit(',', 1)[0]         # Disc 2 has one opening movie fewer
    presses = [buttons(starts + script, disc)] if script else []
    r = subprocess.run(['nice', '/usr/bin/python3', '-I', str(HERE / 'lrhost.py'), str(FOLDER / f'{CORES[core]}_libretro.so'), str(disc),
                        str(out), str(shots[-1] + 10), ','.join([*presses, *(f'{n}:shot' for n in shots)])],
                       env={**os.environ, 'POKE': '800937C4=1'}, capture_output=True, text=True, timeout=300)
    files = sorted(out.glob('f*.png'))
    sheet = Image.new('RGB', (12 * 160, -(-len(files) // 12) * 120))
    for i, p in enumerate(files):
        im = Image.open(p).convert('RGB').resize((160, 120))
        ImageDraw.Draw(im).text((2, 2), p.stem, fill=(255, 255, 0))
        sheet.paste(im, (i % 12 * 160, i // 12 * 120))
    sheet.save(out.with_suffix('.png'))
    ok = r.returncode == 0 and len(files) == len(shots)
    return f'{"ok  " if ok else "FAIL"} {core} movie {name}: {len(files)} of {len(shots)} shots -> {out.with_suffix(".png").relative_to(REPO)}'


def main() -> int:
    with ThreadPoolExecutor(4) as pool:
        lines = list(pool.map(play, [(core, run) for run in RUNS for core in ('beetle', 'rearmed')]))
    print('\n'.join(lines))
    return any(line.startswith('FAIL') for line in lines)


if __name__ == '__main__':
    sys.exit(main())
