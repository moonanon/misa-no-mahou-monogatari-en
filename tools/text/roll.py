#!/usr/bin/python3 -I
"""The staff roll: one list the game walks from start to end, so English longer than the Japanese is made room for by
packing the whole list again in the same bytes.

An entry is u16 frames to wait, u16 colour (0), the codes, 0; the list ends with 0xFFFF. 0x8003F844 reads it by a running
index and nothing else points into it, so entries may move. A line that does not fit even so is left as an empty one and
its text goes to the extension, like any other long string.
"""
import re
import struct

import english

START, END = 0x5A3F0, 0x5BA20          # file offsets; END holds 0xFFFF
BLANK = 0x10F                          # the game's own 16 px blank: one code, where letters need three
SECOND = 160                           # pixels from the first name of a row to the second


def entries(strings: list[dict]) -> list[tuple[int, dict | None]]:
    """(wait, the dump's string or None for an empty line) for every entry of the Japanese list."""
    by, out, at = {s['offset']: s for s in strings}, [], START
    while at < END:
        s = by.get(at + 4)
        out.append((by[at]['codes'][0], s))
        at += 6 + 2 * (len(s['codes']) if s else 0)
    assert at == END
    return out


def line(text: str, jp: list[int]) -> list[int]:
    """The codes of one line: a slimmer indent than the Japanese, whose short names stay clear of the picture (from x 228), and
    a second name (after two or more spaces) in its own column."""
    lead = next((i for i, c in enumerate(jp) if c != BLANK), 0)
    out, x = [BLANK] * max(0, lead // 2 - 1), 0
    for i, part in enumerate(re.split(r' {2,}', text.strip())):
        if i:
            gap = max(12, SECOND * i - x)
            out += [BLANK] * (gap // 16) + english.encode(' ' * (gap % 16 // english.width(' ', True)), True)
            x += gap
        out += english.encode(part, True)
        x += english.width(part, True)
    return out


def pack(strings: list[dict], en: dict[str, str]) -> tuple[bytes, list[tuple[int, list[int], str]]]:
    """The list's new bytes, and (file offset, codes, key) of the lines kept in the extension."""
    rows = []
    for wait, s in entries(strings):
        key = f'exe:{s["offset"]:06x}' if s else ''
        rows.append([wait, line(en[key], s['codes']) if en.get(key) else s['codes'] if s else [], key])
    over = sum(6 + 2 * len(r[1]) for r in rows) - (END - START)
    away: dict[str, list[int]] = {}
    for r in sorted((r for r in rows if en.get(r[2])), key=lambda r: -len(r[1])):
        if over <= 0:
            break
        away[r[2]], r[1] = r[1], [english.PAD]
        over -= 2 * (len(away[r[2]]) - 1)
    data, moved = bytearray(), []
    for wait, codes, key in rows:
        if key in away:
            moved.append((START + len(data) + 4, away[key], key))
        data += struct.pack(f'<{len(codes) + 3}H', wait, 0, *codes, 0)
    assert len(data) <= END - START
    return bytes(data + b'\xff\xff').ljust(END + 2 - START, b'\0'), moved


def placed(exe: bytes, shift: int, strings: list[dict]) -> dict[str, int]:
    """Where a built executable holds each line (file offset less `shift`), found by walking its list as the game does."""
    out, at = {}, START
    for wait, s in entries(strings):
        if struct.unpack_from('<2H', exe, at + shift) != (wait, 0):
            return out
        at += 4
        if s:
            out[f'exe:{s["offset"]:06x}'] = at
        while struct.unpack_from('<H', exe, at + shift)[0]:
            at += 2
        at += 2
    return out if struct.unpack_from('<H', exe, at + shift)[0] == 0xFFFF else {}
