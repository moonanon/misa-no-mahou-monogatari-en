#!/usr/bin/env python3
"""Find text in a binary: Shift-JIS, ASCII and UTF-16 runs, with file offsets.

    python3 -I tools/text/strings.py build/disc/SLPS_012.74
    python3 -I tools/text/strings.py build/disc/SLPS_012.74 --min 8

This is a reconnaissance tool, not a dump: a run is printed when it has at least --min characters and at least
--jp Japanese characters (two for Shift-JIS, one for UTF-16).
"""

import argparse
import re
from pathlib import Path


def is_jp(ch: str) -> bool:
    return '\u3040' <= ch <= '\u30ff' or '\u4e00' <= ch <= '\u9fff'


def sjis(data: bytes, minimum: int) -> list[tuple[int, str]]:
    out = []
    i, n = 0, len(data)
    while i < n - 1:
        b = data[i]
        if 0x20 <= b <= 0x7e or 0x81 <= b <= 0x9f or 0xe0 <= b <= 0xef:
            j = i
            buf = bytearray()
            while j < n - 1:
                c = data[j]
                if 0x20 <= c <= 0x7e:
                    buf.append(c)
                    j += 1
                elif (0x81 <= c <= 0x9f or 0xe0 <= c <= 0xef) and 0x40 <= data[j + 1] <= 0xfc and data[j + 1] != 0x7f:
                    buf += data[j:j + 2]
                    j += 2
                else:
                    break
            if len(buf) >= minimum:
                try:
                    text = buf.decode('cp932')
                except UnicodeDecodeError:
                    text = ''
                if sum(map(is_jp, text)) >= 2:
                    out.append((i, text))
            i = j if j > i else i + 1
        else:
            i += 1
    return out


def utf16(data: bytes, minimum: int, endian: str) -> list[tuple[int, str]]:
    out = []
    step = 2
    for i in range(0, len(data) - 1, step):
        j = i
        text = []
        while j < len(data) - 1:
            v = int.from_bytes(data[j:j + 2], endian)
            if 0x20 <= v <= 0x7e or 0x3000 <= v <= 0x30ff or 0x4e00 <= v <= 0x9fff or v in (0x0a, 0x0d):
                text.append(chr(v))
                j += 2
            else:
                break
        if len(text) >= minimum and any(is_jp(c) for c in text):
            out.append((i, ''.join(text)))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('file', type=Path)
    ap.add_argument('--min', type=int, default=6)
    ap.add_argument('--utf16', action='store_true', help='also scan UTF-16LE/BE (noisy on code)')
    a = ap.parse_args()
    data = a.file.read_bytes()
    found = [('sjis', off, text) for off, text in sjis(data, a.min)]
    if a.utf16:
        found += [('utf16le', off, text) for off, text in utf16(data, a.min, 'little')]
        found += [('utf16be', off, text) for off, text in utf16(data, a.min, 'big')]
    try:
        for enc, off, text in sorted(found, key=lambda r: r[1]):
            print(f'{off:08x} {enc:7s} {text!r}')
    except BrokenPipeError:
        pass


if __name__ == '__main__':
    main()
