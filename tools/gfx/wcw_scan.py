#!/usr/bin/env python3
"""List the entries of WCW archives and find PlayStation TIM images inside them (entries may be packed).

    /usr/bin/python3 -I tools/gfx/wcw_scan.py reference/gfx/wcw/GRP.WCW [...]
"""

import struct
import sys
from pathlib import Path


def entries(data: bytes):
    assert data[:4] == b'WCW:'
    n = struct.unpack_from('<H', data, 4)[0]
    for i in range(n):
        o = 8 + i * 24
        length, start, count = struct.unpack_from('<IHH', data, o + 16)
        yield i, data[o:o + 16], length, start, count


def tims(blob: bytes):
    """Offsets of plausible TIM headers (magic 0x10, version 0, flags with bpp 0..3) with a size that fits."""
    pos = 0
    while True:
        pos = blob.find(b'\x10\x00\x00\x00', pos)
        if pos < 0:
            return
        flags = struct.unpack_from('<I', blob, pos + 4)[0] if pos + 8 <= len(blob) else 99
        if flags & ~0xF == 0 and flags & 7 <= 3:
            yield pos, flags
        pos += 4


def main() -> None:
    for name in sys.argv[1:]:
        data = Path(name).read_bytes()
        print(f'== {name}: {len(data)} bytes')
        for i, prefix, length, start, count in entries(data):
            blob = data[start * 2048:start * 2048 + count * 2048]
            found = list(tims(blob))
            print(f'{i:3d} sector {start:6d} x{count:5d} length {length:8d} prefix {prefix.hex()} first {blob[:8].hex()} tims {len(found)}')


if __name__ == '__main__':
    main()
