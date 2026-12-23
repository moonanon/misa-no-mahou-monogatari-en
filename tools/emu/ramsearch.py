#!/usr/bin/env python3
"""Find game state in RAM dumps (drive.py --dump writes build/drive/<run>/ram.bin, 2 MiB from 80000000).

    python3 -I tools/emu/ramsearch.py find RUN 3000                 # every 16/32-bit word equal to 3000
    python3 -I tools/emu/ramsearch.py find RUN 3000 RUN2 2500       # ...that is 2500 in the second dump
    python3 -I tools/emu/ramsearch.py diff RUN RUN2 [--near 8010A000:0x400]   # every byte that changed
    python3 -I tools/emu/ramsearch.py show RUN 8010A000 [64]        # hex dump

RUN is a run directory name under build/drive/ or a path to a ram.bin. Addresses print as KSEG0 (80xxxxxx), the form
drive.py --set takes.
"""

import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BASE = 0x80000000


def load(run: str) -> bytes:
    p = Path(run)
    if not p.is_file():
        p = REPO / 'build' / 'drive' / run / 'ram.bin'
    return p.read_bytes()


def find(pairs: list[tuple[bytes, int]]) -> None:
    for size, fmt in ((2, '<H'), (4, '<I')):
        hits = None
        for ram, v in pairs:
            if v >= 1 << (8 * size):
                hits = set()
                break
            needle = struct.pack(fmt, v)
            found, i = set(), ram.find(needle)
            while i >= 0:
                if i % 2 == 0:
                    found.add(i)
                i = ram.find(needle, i + 1)
            hits = found if hits is None else hits & found
        for a in sorted(hits or ())[:200]:
            print(f'{BASE + a:08X} {size * 8}-bit')
        print(f'{len(hits or ())} {size * 8}-bit hits')


def main() -> None:
    cmd, *args = sys.argv[1:] or ['-h']
    if cmd == 'find':
        find([(load(args[i]), int(args[i + 1], 0)) for i in range(0, len(args), 2)])
    elif cmd == 'diff':
        a, b = load(args[0]), load(args[1])
        lo, hi = 0, len(a)
        if '--near' in args:
            s, n = args[args.index('--near') + 1].split(':')
            lo = int(s, 16) - BASE
            hi = lo + int(n, 0)
        n = 0
        for i in range(lo, hi):
            if a[i] != b[i]:
                n += 1
                if n <= 300:
                    print(f'{BASE + i:08X} {a[i]:02X} -> {b[i]:02X}')
        print(f'{n} bytes changed')
    elif cmd == 'show':
        ram, start = load(args[0]), int(args[1], 16) - BASE
        for o in range(start, start + int(args[2], 0) if len(args) > 2 else start + 64, 16):
            print(f'{BASE + o:08X} ' + ' '.join(f'{x:02X}' for x in ram[o:o + 16]))
    else:
        print(__doc__)


if __name__ == '__main__':
    main()
