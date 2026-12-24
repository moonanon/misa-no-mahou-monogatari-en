#!/usr/bin/python3 -I
"""Check that the discs in build/ made with the fixes are the ones without, plus the bugfix words and nothing else.

    /usr/bin/python3 -I tools/compare.py        # needs --english, --both, --english-names and --both-names built
"""
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / 'tools'), str(REPO / 'tools' / 'disc')]
import bugfix  # noqa: E402
import iso  # noqa: E402
from build import BUILD, DISCS, EXT, MODES  # noqa: E402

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
    for d in range(len(DISCS)):
        print(combined(d, 'english', 'both'))
        print(combined(d, 'english-names', 'both-names'))


if __name__ == '__main__':
    main()
