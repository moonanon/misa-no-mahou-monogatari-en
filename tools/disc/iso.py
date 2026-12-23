#!/usr/bin/env python3
"""Read the ISO 9660 file system of a raw MODE2/2352 PlayStation disc image.

    python3 -I tools/disc/iso.py ls  [bin]                 # every file: LBA, size, path
    python3 -I tools/disc/iso.py get [bin] PATH OUT         # extract one file (form 1 data)
    python3 -I tools/disc/iso.py all [bin] OUTDIR           # extract every file

bin defaults to the original Track 1 in roms/. Files that hold XA streams (form 2 sectors, STR movies / XA audio) are
extracted as their 2048-byte user data only; use `--raw` to get the full 2336-byte subheader+data per sector.
"""

import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BIN = REPO / 'roms' / 'Misa no Mahou Monogatari (Japan) (Disc 1) (Shokai Genteiban).bin'  # disc 1; pass the other disc's bin as the second argument
RAW = 2352


class Disc:
    def __init__(self, path: Path):
        self.f = open(path, 'rb')

    def sector(self, lba: int, raw: bool = False) -> bytes:
        self.f.seek(lba * RAW)
        s = self.f.read(RAW)
        return s[16:16 + 2336] if raw else s[24:24 + 2048]

    def read(self, lba: int, size: int, raw: bool = False) -> bytes:
        step = 2336 if raw else 2048
        n = (size + 2047) // 2048
        data = b''.join(self.sector(lba + i, raw) for i in range(n))
        return data if raw else data[:size]

    def walk(self, lba: int | None = None, size: int | None = None, prefix: str = ''):
        if lba is None:
            pvd = self.sector(16)
            assert pvd[1:6] == b'CD001', 'no ISO 9660 volume descriptor'
            root = pvd[156:156 + 34]
            lba, size = struct.unpack_from('<I', root, 2)[0], struct.unpack_from('<I', root, 10)[0]
        data = self.read(lba, size)
        i = 0
        while i < len(data):
            n = data[i]
            if n == 0:
                i = (i // 2048 + 1) * 2048
                continue
            rec = data[i:i + n]
            elba, esize, flags, nlen = struct.unpack_from('<I', rec, 2)[0], struct.unpack_from('<I', rec, 10)[0], rec[25], rec[32]
            name = rec[33:33 + nlen]
            i += n
            if name in (b'\0', b'\1'):
                continue
            path = prefix + name.decode('ascii', 'replace').split(';')[0]
            if flags & 2:
                yield from self.walk(elba, esize, path + '/')
            else:
                yield elba, esize, path


def main() -> None:
    args = [a for a in sys.argv[1:] if a != '--raw']
    raw = '--raw' in sys.argv
    if not args:
        print(__doc__)
        return
    cmd, *rest = args
    if rest and rest[0].endswith('.bin'):
        disc, rest = Disc(Path(rest[0])), rest[1:]
    else:
        disc = Disc(BIN)
    if cmd == 'ls':
        for lba, size, path in disc.walk():
            print(f'{lba:7d} {size:10d} {path}')
    elif cmd == 'get':
        want = rest[0].upper().lstrip('/')
        for lba, size, path in disc.walk():
            if path.upper() == want:
                Path(rest[1]).write_bytes(disc.read(lba, size, raw))
                return
        raise SystemExit(f'no {rest[0]}')
    elif cmd == 'all':
        out = Path(rest[0])
        for lba, size, path in disc.walk():
            p = out / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(disc.read(lba, size, raw))
            print(f'{size:10d} {path}')


if __name__ == '__main__':
    main()
