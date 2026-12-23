#!/usr/bin/env python3
"""Patch B: fixes to the original game's code. Every fix names the instruction it replaces, and is refused if the
executable holds anything else there. The Japanese text is untouched, so the fixes work alone or with the English.

    /usr/bin/python3 -I tools/bugfix.py [exe]      # list the fixes and check them against an executable

The README's "The bugfix" section tells what the bug does to a player.
"""

import struct
import sys
from pathlib import Path

EXE_LOAD = 0x80020000

# (RAM address, original word, fixed word, what)
FIXES = [
    # Justice Heroine ending check (function at 0x800395E0, scenario 0x80093EB8 == 1). 正義感 (0x80093F48) only comes
    # from the eight battle rewards in I02 (+10 +10 +20 +20 +20 +30 +40 +50 = 200 at most; no command raises it), but the
    # check wanted 401 for the true ending (event 0xA2) and 300 for the good one (0xA3), so every game got the bad
    # ending (0xA4). Halved, on the scale of the story: all eight wins for the true ending, 150 for the good one.
    (0x80039618, 0x28620191, 0x286200C8, 'Justice Heroine true ending: 正義感 401 -> 200 (slti v0, v1, 200)'),
    (0x8003963C, 0x2862012C, 0x28620096, 'Justice Heroine good ending: 正義感 300 -> 150 (slti v0, v1, 150)'),
]


def offset(addr: int) -> int:
    """File offset of a RAM address in the original executable."""
    return addr - EXE_LOAD + 0x800


def apply(exe: bytes) -> bytes:
    out = bytearray(exe)
    for addr, old, new, what in FIXES:
        have = struct.unpack_from('<I', out, offset(addr))[0]
        if have not in (old, new):
            raise SystemExit(f'bugfix {addr:08X} ({what}): found {have:08X}, expected {old:08X}')
        struct.pack_into('<I', out, offset(addr), new)
    return bytes(out)


def main() -> None:
    exe = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / 'build/disc/d1/SLPS_012.74'
    data = exe.read_bytes()
    for addr, old, new, what in FIXES:
        have = struct.unpack_from('<I', data, offset(addr))[0]
        state = 'original' if have == old else 'fixed' if have == new else f'UNEXPECTED {have:08X}'
        print(f'{addr:08X}  {state:10s} {what}')


if __name__ == '__main__':
    main()
