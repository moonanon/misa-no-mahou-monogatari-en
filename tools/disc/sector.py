"""CD-ROM sector error codes: EDC (CRC) and ECC (P/Q Reed-Solomon) for Mode 2 Form 1 sectors, so a raw 2352-byte
sector stays valid after its user data changes."""

def _edc_table() -> list[int]:
    t = []
    for i in range(256):
        e = i
        for _ in range(8):
            e = (e >> 1) ^ (0xD8018001 if e & 1 else 0)
        t.append(e)
    return t


EDC = _edc_table()
F_LUT = [0] * 256
B_LUT = [0] * 256
for i in range(256):
    j = (i << 1) ^ (0x11D if i & 0x80 else 0)
    F_LUT[i] = j
    B_LUT[i ^ j] = i


def edc(data: bytes) -> int:
    e = 0
    for b in data:
        e = (e >> 8) ^ EDC[(e ^ b) & 0xFF]
    return e


def _ecc_pq(buf: bytearray, major: int, minor: int, mmult: int, imult: int, dst: int) -> None:
    """ECC over buf[12:] (header+data), writing major*2 bytes at buf[dst]."""
    size = major * minor
    for m in range(major):
        index = (m >> 1) * mmult + (m & 1)
        a = b = 0
        for _ in range(minor):
            t = buf[12 + index]
            index += imult
            if index >= size:
                index -= size
            a ^= t
            b ^= t
            a = F_LUT[a]
        a = B_LUT[F_LUT[a] ^ b]
        buf[dst + m] = a
        buf[dst + m + major] = a ^ b


def fix_mode2_form1(sector: bytearray) -> None:
    """Recompute EDC and ECC of a raw Mode 2 Form 1 sector in place."""
    e = edc(sector[16:16 + 8 + 2048])
    sector[0x818:0x81C] = e.to_bytes(4, 'little')
    hdr = bytes(sector[12:16])
    sector[12:16] = b'\0\0\0\0'  # Mode 2: the ECC is computed with a zero header
    _ecc_pq(sector, 86, 24, 2, 86, 0x81C)
    _ecc_pq(sector, 52, 43, 86, 88, 0x81C + 0xAC)
    sector[12:16] = hdr
