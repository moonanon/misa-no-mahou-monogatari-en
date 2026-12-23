"""Write into a raw MODE2/2352 image: replace a file (moving it to the end of the disc if it grew) and keep the ISO 9660
directory, volume size and each sector's EDC/ECC right."""

import struct
from pathlib import Path

from iso import Disc
from sector import fix_mode2_form1

RAW = 2352


def bcd(n: int) -> int:
    return n // 10 * 16 + n % 10


class Writer(Disc):
    def __init__(self, path: Path):
        self.f = open(path, 'r+b')

    def put_sector(self, lba: int, data: bytes, last: bool = False) -> None:
        """Write 2048 bytes of form 1 data; sectors past the end of the image are created."""
        self.f.seek(lba * RAW)
        s = bytearray(self.f.read(RAW))
        if len(s) < RAW:
            n = lba + 150
            submode = 0x89 if last else 0x08
            s = bytearray(RAW)
            s[:16] = bytes([0] + [0xFF] * 10 + [0, bcd(n // 4500), bcd(n // 75 % 60), bcd(n % 75), 2])
            s[16:24] = bytes([0, 0, submode, 0]) * 2
        s[24:24 + 2048] = data.ljust(2048, b'\0')
        fix_mode2_form1(s)
        self.f.seek(lba * RAW)
        self.f.write(s)

    def records(self, lba: int | None = None, size: int | None = None, prefix: str = ''):
        """(path, lba, size, directory sector, offset in it) for every file."""
        if lba is None:
            root = self.sector(16)[156:190]
            lba, size = struct.unpack_from('<I', root, 2)[0], struct.unpack_from('<I', root, 10)[0]
        for k in range((size + 2047) // 2048):
            data = self.sector(lba + k)
            i = 0
            while i < 2048 and data[i]:
                elba, esize = struct.unpack_from('<I', data, i + 2)[0], struct.unpack_from('<I', data, i + 10)[0]
                name = data[i + 33:i + 33 + data[i + 32]]
                if name not in (b'\0', b'\1'):
                    path = prefix + name.decode('ascii', 'replace').split(';')[0]
                    if data[i + 25] & 2:
                        yield from self.records(elba, esize, path + '/')
                    else:
                        yield path, elba, esize, lba + k, i
                i += data[i]

    def replace(self, path: str, data: bytes) -> None:
        for name, lba, size, dsec, off in self.records():
            if name == path:
                break
        else:
            raise SystemExit(f'no {path} on the disc')
        need = (len(data) + 2047) // 2048
        moved = need > (size + 2047) // 2048
        if moved:
            self.f.seek(0, 2)
            lba = self.f.tell() // RAW
        for i in range(need):
            self.put_sector(lba + i, data[i * 2048:(i + 1) * 2048], i == need - 1)
        record = bytearray(self.sector(dsec))
        struct.pack_into('<I', record, off + 2, lba)
        struct.pack_into('>I', record, off + 6, lba)
        struct.pack_into('<I', record, off + 10, len(data))
        struct.pack_into('>I', record, off + 14, len(data))
        self.put_sector(dsec, bytes(record))
        if moved:
            pvd = bytearray(self.sector(16))
            struct.pack_into('<I', pvd, 80, lba + need)
            struct.pack_into('>I', pvd, 84, lba + need)
            self.put_sector(16, bytes(pvd))

    def close(self) -> None:
        self.f.close()
