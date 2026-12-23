#!/usr/bin/python3 -I
"""Make the patch files players apply to the original discs, and prove each one.

    /usr/bin/python3 -I tools/patch.py [--mode MODE] [--disc 1|2]     # default: every mode in build.py MODES, both discs
    /usr/bin/python3 -I tools/patch.py --no-build                                    # from the discs already in build/

Runs tools/build.py for each mode, then writes dist/<disc> (<mode>).xdelta (gitignored). Each patch is applied to the
original again and the result compared with the built disc. They are separate patches on the original disc: a player
who wants the English and the fixes uses "English + Bugfix"; "Localized Spells" is the same with
src/names/localized.tsv for the spell names. When all modes are made, that disc is also checked to be the
English disc plus the bugfix words and nothing else. Patch headers carry no file names or paths.
"""
import argparse
import concurrent.futures
import hashlib
import struct
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / 'tools'), str(REPO / 'tools' / 'disc')]
import bugfix  # noqa: E402
import iso  # noqa: E402
from build import BUILD, DISCS, EXT, MODES, md5  # noqa: E402

DIST = REPO / 'dist'


def make(index: int, mode: str) -> str:
    name, orig_md5, _, _ = DISCS[index]
    built, patch = BUILD / f'{name} ({MODES[mode]}).bin', DIST / f'{name} ({MODES[mode]}).xdelta'
    original = REPO / 'roms' / f'{name}.bin'
    if md5(original) != orig_md5:
        raise SystemExit(f'{original.name}: not the expected dump')
    subprocess.run(['xdelta3', '-e', '-9', '-f', '-A=', '-B', '67108864', '-s', str(original), str(built), str(patch)], check=True)
    want, got = md5(built), hashlib.md5()
    with subprocess.Popen(['xdelta3', '-d', '-c', '-B', '67108864', '-s', str(original), str(patch)], stdout=subprocess.PIPE) as p:
        for chunk in iter(lambda: p.stdout.read(1 << 20), b''):
            got.update(chunk)
    if p.returncode or got.hexdigest() != want:
        patch.unlink()
        raise SystemExit(f'{patch.name}: applying it does not give the built disc')
    header = subprocess.run(['xdelta3', 'printhdr', str(patch)], capture_output=True, text=True).stdout
    if '/home' in header or 'application header' in header.lower() and '.bin' in header:
        raise SystemExit(f'{patch.name}: the header names a file or path')
    return f'OK  {patch.relative_to(REPO)}: {patch.stat().st_size:,} bytes, applies -> md5 {want}'


def files(index: int, mode: str) -> dict[str, bytes]:
    image = iso.Disc(BUILD / f'{DISCS[index][0]} ({MODES[mode]}).bin')
    return {path: image.read(lba, size) for lba, size, path in image.walk() if path.endswith('.WCW') or 'SLPS' in path}


def combined(index: int, plain: str, fixed: str) -> str:
    """The disc with fixes must be the one without with the bugfix words and no other difference."""
    english, both = files(index, plain), files(index, fixed)
    exe = bytearray(english[DISCS[index][3]])
    for addr, old, new, what in bugfix.FIXES:
        at = addr - EXT + 0x800
        if struct.unpack_from('<I', exe, at)[0] != old:
            raise SystemExit(f'disc {index + 1}: the English build changed the word at {addr:08X} ({what})')
        struct.pack_into('<I', exe, at, new)
    english[DISCS[index][3]] = bytes(exe)
    if english != both:
        raise SystemExit(f'disc {index + 1}: {MODES[fixed]} differs from {MODES[plain]} in more than the fixes: '
                         + ', '.join(k for k in english if english[k] != both.get(k)))
    return f'OK  disc {index + 1}: {MODES[fixed]} = {MODES[plain]} + {len(bugfix.FIXES)} fixed words'


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--mode', choices=MODES)
    ap.add_argument('--disc', type=int, choices=(1, 2))
    ap.add_argument('--no-build', action='store_true')
    a = ap.parse_args()
    modes = [a.mode] if a.mode else list(MODES)
    discs = [a.disc - 1] if a.disc else [0, 1]
    if not a.no_build:
        for m in modes:
            cmd = ['/usr/bin/python3', '-I', str(REPO / 'tools' / 'build.py'), f'--{m}', *(['--disc', str(a.disc)] if a.disc else [])]
            subprocess.run(cmd, check=True)
    DIST.mkdir(exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        for line in pool.map(lambda job: make(*job), [(d, m) for d in discs for m in modes]):
            print(line, flush=True)
    if len(modes) == len(MODES):
        for d in discs:
            print(combined(d, 'english', 'both'))
            print(combined(d, 'english-names', 'both-names'))


if __name__ == '__main__':
    main()
