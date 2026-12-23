#!/usr/bin/python3 -I
"""Play the built Disc 1 from power-on in the other emulators, which time DMA and the MIPS load delay as a console does.

    /usr/bin/python3 -I tools/emu/second.py [--core beetle|rearmed|swan] [--disc CUE]

PCSX-Redux hides both kinds of bug. Route: both opening movies skipped, title
menu, debug menu, back, New Game, birthday setup, the first story lines. The cores come from RetroArch's folder
($LIBRETRO overrides it), the BIOS from reference/emu/system/. Look at build/second/<core>.png: letters must be whole
and in order, and the screens must be the same ones in every core.
"""
import argparse
import concurrent.futures
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(HERE)]
from drive import DISCS, buttons  # noqa: E402

CORES = {'beetle': 'mednafen_psx', 'rearmed': 'pcsx_rearmed', 'swan': 'swanstation'}
FOLDER = Path(os.environ.get('LIBRETRO', Path.home() / '.var/app/org.libretro.RetroArch/config/retroarch/cores'))
STARTS = {'beetle': '1900:start,2700:start,3400:start', 'rearmed': '1900:start,2700:start', 'swan': '1700:start,3400:start'}   # skip the movies
SCRIPT = ',4100:select,4300:cancel,4500:start,5000-7800/90:confirm'
SHOTS = [4000, 4200, 4450, 5000, 5300, 5600, 5900, 6200, 6500, 6800, 7100, 7400]


def play(core: str, disc: Path) -> str:
    out = REPO / 'build' / 'second' / core
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob('f*.png'):
        old.unlink()
    env = {**os.environ, 'POKE': '800937C4=1', 'OPTS': 'swanstation_GPU_Renderer=Software'}
    r = subprocess.run(['/usr/bin/python3', '-I', str(HERE / 'lrhost.py'), str(FOLDER / f'{CORES[core]}_libretro.so'), str(disc),
                        str(out), str(SHOTS[-1] + 10), ','.join([buttons(STARTS[core] + SCRIPT, disc), *(f'{n}:shot' for n in SHOTS)])],
                       env=env, capture_output=True, text=True, timeout=600)
    shots = sorted(out.glob('f*.png'))
    sheet = Image.new('RGB', (4 * 400, 240 * 3))
    for i, p in enumerate(shots):
        sheet.paste(Image.open(p).convert('RGB').resize((400, 240)), (i % 4 * 400, i // 4 * 240))
    sheet.save(out.with_suffix('.png'))
    ok = r.returncode == 0 and len(shots) == len(SHOTS)
    return f'{"ok  " if ok else "FAIL"} {core}: {len(shots)} of {len(SHOTS)} shots -> build/second/{core}.png' + ('' if ok else f'\n{r.stderr[-400:]}')


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--core', choices=CORES)
    ap.add_argument('--disc', type=Path, default=DISCS['b1'])
    a = ap.parse_args()
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        lines = list(pool.map(lambda c: play(c, a.disc.resolve()), [a.core] if a.core else ['beetle', 'rearmed']))
    print('\n'.join(lines))
    return any(line.startswith('FAIL') for line in lines)


if __name__ == '__main__':
    sys.exit(main())
