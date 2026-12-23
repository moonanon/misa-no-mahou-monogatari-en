#!/usr/bin/python3 -I
"""Read the built disc back as the game would, and print every English string through a model of the drawer.

Written apart from the inserter (tools/text/english.py): it takes letter widths from the built extension, finds each
event block through its WCW header entry, follows each string offset to its terminator, and lays out the
codes as pairs.s and the dialogue row copy do. Only the character list (`english.CHARS`) is shared, to name letters.

Faults go to the build's report (tools/text/checks.py):
  walk     the bytes on disc do not say what src/text says (lost, cut, unterminated, wrong block)
  print    the drawer would show it wrong: more rows than the box, a row over its pixels or its buffer
"""
import re
import struct

import english
import limits
import roll

PAIR, NARROW, NEWLINE, PAD = 0x8000, 0x4000, 0xFFFE, 0xFFFF


class Printer:
    """The drawer at 0x80025F8C with the extension's glyph hook, reading the built executable's widths."""

    def __init__(self, ext: bytes):
        self.normal, self.narrow = ext[0x300:0x300 + 96], ext[0x360:0x360 + 64]

    def advance(self, code: int) -> int:
        if code in (NEWLINE, PAD):
            return 0
        if not code & PAIR:
            return limits.JP_CELL
        w = self.narrow if code & NARROW else self.normal
        return w[code >> 7 & 0x7F] + w[code & 0x7F]

    def text(self, codes: list[int]) -> str:
        out = []
        for c in codes:
            if c == NEWLINE:
                out.append('\n')
            elif c == PAD:
                pass
            elif c == roll.BLANK:
                out.append(' ')
            elif c & PAIR:
                for i in (c >> 7 & 0x7F, c & 0x7F):
                    cs = english.NARROW_CHARS if c & NARROW else english.CHARS + english.SANS_MARKS
                    out.append(cs[i] if i < len(cs) else '')
            else:
                out.append('\ufffd')
        return ''.join(out)

    def rows(self, codes: list[int]) -> list[tuple[int, int]]:
        """(pixels, codes) of each row."""
        rows, px, n = [], 0, 0
        for c in codes:
            if c == NEWLINE:
                rows.append((px, n))
                px = n = 0
            else:
                px, n = px + self.advance(c), n + 1
        return rows + [(px, n)]


def squash(text: str) -> str:
    return re.sub(r'\s+', ' ', english.normalise(text)).strip()


def codes_at(data: bytes, at: int, limit: int | None = None) -> list[int] | None:
    """u16 codes from `at` to the 0x0000 terminator, or None if none comes before `limit`."""
    out, end = [], len(data) if limit is None else limit
    while at + 2 <= end:
        (c,) = struct.unpack_from('<H', data, at)
        if c == 0:
            return out
        out.append(c)
        at += 2
    return None


def events(report, printer: Printer, exe: bytes, file_index: int, data: bytes, file: dict, en: dict, exe_load: int,
           sector_tables: list) -> None:
    name = file['file'].split('/')[-1].split('_')[0]
    table, n = sector_tables[file_index]
    at = table - exe_load + 0x800
    used = [i for i in range(n) if struct.unpack_from('<HH', exe, at + 4 * i) != (0, 0)]
    d = limits.DIALOGUE
    for block in file['blocks']:
        keys = [f'{name}:{block["block_index"]}:{s["string_index"]}' for s in block['strings']]
        if not any(en.get(k) for k in keys):
            continue
        if any(f'space {k}' in report.found for k in keys):
            continue                        # left Japanese for want of room; already a fault
        _, start, count = struct.unpack_from('<IHH', data, 8 + block['block_index'] * 24 + 16)
        payload = data[start * 2048:(start + count) * 2048]
        if len(payload) < count * 2048:
            report.fail('walk', keys[0], f'block {name}:{block["block_index"]} points past the end of {file["file"]}')
            continue
        for i, key in enumerate(keys):
            if not en.get(key):
                continue
            (off,) = struct.unpack_from('<I', payload, block['table_offset'] + 4 * i)
            if off >= d['block_bytes'] or off >= 0x8000:
                report.fail('walk', key, f'string offset {off:#x} is out of the game\'s reach')
                continue
            codes = codes_at(payload, off, d['block_bytes'])
            if codes is None:
                report.fail('walk', key, 'no terminator inside the 8 kB block')
                continue
            got = printer.text(codes)
            if squash(got) != squash(en[key]):
                report.fail('walk', key, f'the disc says {got!r}')
                continue
            rows = printer.rows(codes)
            if len(rows) > d['rows']:
                report.fail('print', key, f'{len(rows)} rows on screen, the box has {d["rows"]}')
            for r, (px, nc) in enumerate(rows):
                if px > d['row_pixels']:
                    report.fail('print', key, f'row {r + 1} is {px} px, the box {d["row_pixels"]}')
                if nc > d['row_codes']:
                    report.fail('print', key, f'row {r + 1} has {nc} codes, the row buffer {d["row_codes"]}')


def executable(report, printer: Printer, exe: bytes, dump: dict, en: dict, ext_ram: int, exe_load: int,
               ext_size: int) -> None:
    ext = exe[0x800:0x800 + ext_size]
    (n,) = struct.unpack_from('<I', ext, 0x400)
    redirect = {exe_load + (e >> 14) * 2: ext_ram + (e & 0x3FFF) * 2
                for e in struct.unpack_from(f'<{n}I', ext, 0x404)}
    for t in dump['exe']['tables']:
        rolled = roll.placed(exe, ext_size, t['strings']) if t['name'] == 'staff_credits' else {}
        for s in t['strings']:
            key = f'exe:{s["offset"]:06x}'
            if not en.get(key) or any(f'{g} {key}' in report.found for g in ('space', 'glyph')):
                continue
            if t['name'] == 'staff_credits' and key not in rolled:
                report.fail('walk', key, 'the staff roll cannot be walked to this line')
                continue
            start = rolled.get(key, s['codes_offset'])
            ram = exe_load + start - 0x800
            if ram in redirect:
                codes = codes_at(ext, redirect[ram] - ext_ram, 0x2E80)
            else:
                at = start + ext_size
                codes = codes_at(exe, at, roll.END + ext_size if rolled else at + 2 * len(s['codes']) + 2)
            if codes is None:
                report.fail('walk', key, 'no terminator where the drawer reads it')
                continue
            got = printer.text(codes)
            if squash(got) != squash(english.plate(en[key]) if t['name'] == 'character_names' else en[key]):
                report.fail('walk', key, f'the executable says {got!r}' + ('' if ram in redirect else ' (no redirect)'))
