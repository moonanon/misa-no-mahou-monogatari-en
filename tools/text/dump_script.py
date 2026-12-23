#!/usr/bin/env python3
"""Dump the glyph-coded EVDT script and executable text tables to reference/text/.

    python3 -I tools/text/dump_script.py [--disc PATH] [--out DIR]
    python3 -I tools/text/dump_script.py --check

Reads the original disc image through tools/disc/iso.py, decodes the WCW/I00..I06_EVD.WCW EVDT strings and the
executable's glyph-code tables with tools/text/charmap.json, records the four Shift-JIS strings, and verifies
that every record re-encodes byte-for-byte to the source bytes. Unknown glyph codes stay in the structured
codes and render as <0xNNN> in text. --check performs extraction and verification without writing files.
"""

import argparse
import json
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'tools' / 'disc'))
sys.path.insert(0, str(REPO / 'tools' / 'text'))
from iso import Disc  # noqa: E402
from jp_font import GLYPH_SIZE, GRP_PATH, font_from_grp  # noqa: E402

DEFAULT_DISC = REPO / 'roms' / 'Misa no Mahou Monogatari (Japan) (Disc 1) (Shokai Genteiban).bin'
DEFAULT_OUT = REPO / 'reference' / 'text'
CHARMAP_PATH = REPO / 'tools' / 'text' / 'charmap.json'

EVD_FILES = tuple(f'WCW/I{i:02d}_EVD.WCW' for i in range(7))
EXE_NAMES = ('SLPS_012.74', 'SLPS_012.77')

# (name, start, end exclusive, format); offsets are file offsets in the executable.
EXE_TABLES: tuple[tuple[str, int, int, str], ...] = (
    ('activity', 0x000d9c, 0x00106c, 'lenpref'),
    ('activity_birthday', 0x00106c, 0x001078, 'nul'),
    ('activity_new_year', 0x001078, 0x0010a6, 'lenpref'),
    ('scenario_debug_a', 0x03fedc, 0x03ff4c, 'nul'),
    ('scenario_debug_b', 0x03ff70, 0x0400f2, 'nul'),
    ('scenario_debug_c', 0x040100, 0x040262, 'nul'),
    ('choice_replies', 0x04353c, 0x043800, 'nul'),
    ('character_names', 0x043898, 0x043b58, 'nul'),
    ('error_tarot', 0x0446a0, 0x044d00, 'nul'),
    ('memory_system', 0x050ac8, 0x050f28, 'nul'),
    ('schedule_prompts_a', 0x051130, 0x051188, 'nul'),
    ('schedule_prompts_b', 0x051190, 0x051710, 'nul'),
    ('system_menu', 0x051b1c, 0x051d7c, 'nul'),
    ('popup_stat', 0x051ee8, 0x051f78, 'nul'),
    ('scenario_titles', 0x0547e8, 0x054860, 'nul'),
    ('birthday_zodiac', 0x058e68, 0x058f30, 'nul'),
    ('stat_labels', 0x0592e0, 0x059348, 'nul'),
    ('money_unit', 0x05936c, 0x059370, 'nul'),          # 円 after the money on the status panel
    ('settings_a', 0x059450, 0x059588, 'nul'),
    ('settings_b', 0x0595a0, 0x05966e, 'nul'),
    ('controller_omake', 0x059750, 0x05996c, 'nul'),
    ('mode_cutscene_a', 0x059a80, 0x059b48, 'nul'),
    ('mode_cutscene_b', 0x059b74, 0x059b8c, 'nul'),
    ('play_stop', 0x059c58, 0x059c7a, 'nul'),
    ('staff_credits', 0x059f44, 0x05ba20, 'nul'),
    ('battle_ui', 0x05bbf8, 0x05c026, 'nul'),
    ('spell_names_a', 0x05c088, 0x05c1ac, 'nul'),
    ('spell_names_b', 0x05c1dc, 0x05c4e0, 'nul'),
    ('title_menu', 0x05caa8, 0x05cae8, 'nul'),
)

SJIS_OFFSETS = (0x0402cc, 0x0402e0, 0x0402fc, 0x050f28)


def load_charmap(path: Path = CHARMAP_PATH) -> dict[int, str]:
    raw = json.loads(path.read_text(encoding='utf-8'))
    return {int(key, 16): value for key, value in raw.items()}


def decode_codes(codes: list[int], charmap: dict[int, str]) -> str:
    return ''.join(charmap.get(code, f'<0x{code:03X}>') for code in codes)


def read_disc_inputs(disc_path: Path) -> tuple[str, bytes, list[tuple[str, bytes]], bytes]:
    if not disc_path.exists():
        raise SystemExit(f'disc image not found: {disc_path}')
    disc = Disc(disc_path)
    try:
        files = {path.upper(): (lba, size, path) for lba, size, path in disc.walk()}

        def read(rel: str) -> tuple[str, bytes]:
            entry = files.get(rel.upper())
            if entry is None:
                raise SystemExit(f'{rel} not found on disc {disc_path}')
            lba, size, actual = entry
            return actual, disc.read(lba, size)

        exe_name = next((name for name in EXE_NAMES if name.upper() in files), None)
        if exe_name is None:
            raise SystemExit(f'no executable ({", ".join(EXE_NAMES)}) on disc {disc_path}')
        actual_exe, exe_data = read(exe_name)
        evd = []
        for name in EVD_FILES:
            actual_name, evd_data = read(name)
            evd.append((actual_name, evd_data))
        _, grp_data = read(GRP_PATH)
    finally:
        disc.f.close()
    return actual_exe, exe_data, evd, font_from_grp(grp_data)


def valid_glyph_codes(font: bytes) -> set[int]:
    slots = len(font) // GLYPH_SIZE
    valid = {
        code
        for code in range(0x10, min(0x810, slots))
        if any(font[code * GLYPH_SIZE:(code + 1) * GLYPH_SIZE])
    }
    # 0x0001/0x0002 are in-string punctuation; 0x10/0x10f are blank glyph slots.
    # 0x0000 is the terminator and 0x0003..0x000f are block/UI tiles, not text.
    valid.update((0x0001, 0x0002, 0x10, 0x10f))
    return valid


def parse_evd_file(filename: str, data: bytes, charmap: dict[int, str]) -> dict:
    if len(data) < 8 or data[:4] != b'WCW:':
        raise ValueError(f'{filename}: bad WCW header')
    entry_count = struct.unpack_from('<H', data, 4)[0]
    blocks = []
    for block_index in range(entry_count):
        entry = 8 + block_index * 24
        if entry + 24 > len(data):
            raise ValueError(f'{filename}: WCW entry {block_index} header out of range')
        payload_length, sector, sector_count = struct.unpack_from('<IHH', data, entry + 16)
        block_offset = sector * 2048
        block_end = block_offset + sector_count * 2048
        if block_end > len(data):
            raise ValueError(f'{filename}: block {block_index} payload out of range')
        payload = data[block_offset:block_end]
        if payload_length > len(payload):
            raise ValueError(f'{filename}: block {block_index} length {payload_length} exceeds sector payload')
        if payload_length < 0x10 or len(payload) < 0x10:
            raise ValueError(f'{filename}: block {block_index} too short for EVDT header')
        if payload[:4] != b'EVDT':
            raise ValueError(f'{filename}: block {block_index} at sector {sector} lacks EVDT magic')
        table_offset = struct.unpack_from('<I', payload, 4)[0]
        if table_offset < 0x10 or table_offset + 4 > payload_length:
            raise ValueError(f'{filename}: block {block_index} bad string table offset 0x{table_offset:x}')
        first_string_offset = struct.unpack_from('<I', payload, table_offset)[0]
        if first_string_offset < table_offset or first_string_offset > payload_length or (first_string_offset - table_offset) % 4:
            raise ValueError(f'{filename}: block {block_index} bad first string offset 0x{first_string_offset:x}')
        string_count = (first_string_offset - table_offset) // 4
        strings = []
        for string_index in range(string_count):
            table_entry = table_offset + string_index * 4
            if table_entry + 4 > payload_length:
                raise ValueError(f'{filename}: block {block_index} string table entry {string_index} out of range')
            offset = struct.unpack_from('<I', payload, table_entry)[0]
            if offset + 2 > payload_length:
                raise ValueError(f'{filename}: block {block_index} string {string_index} offset out of range')
            pos = offset
            codes: list[int] = []
            while True:
                if pos + 2 > payload_length:
                    raise ValueError(f'{filename}: block {block_index} string {string_index} has no terminator')
                code = struct.unpack_from('<H', payload, pos)[0]
                pos += 2
                if code == 0:
                    break
                codes.append(code)
            terminator_offset = pos - 2
            strings.append({
                'source': 'evd',
                'file': filename,
                'block_index': block_index,
                'sector': sector,
                'table_offset': table_offset,
                'string_index': string_index,
                'offset': offset,
                'file_offset': block_offset + offset,
                'terminator_offset': terminator_offset,
                'terminator': '0000',
                'codes': codes,
                'text': decode_codes(codes, charmap),
            })
        blocks.append({
            'source': 'evd',
            'file': filename,
            'block_index': block_index,
            'sector': sector,
            'sector_count': sector_count,
            'payload_length': payload_length,
            'block_offset': block_offset,
            'table_offset': table_offset,
            'first_string_offset': first_string_offset,
            'strings': strings,
        })
    return {'file': filename, 'blocks': blocks}


def parse_activity_table(name: str, data: bytes, start: int, end: int, charmap: dict[int, str],
                         valid: set[int]) -> list[dict]:
    strings = []
    pos = start
    while pos < end:
        if pos + 2 > end:
            raise ValueError(f'{name}: truncated length prefix at 0x{pos:x}')
        prefix = struct.unpack_from('<H', data, pos)[0]
        codes_offset = pos + 2
        cursor = codes_offset
        codes: list[int] = []
        while True:
            if cursor + 2 > end:
                raise ValueError(f'{name}: unterminated string at 0x{pos:x}')
            code = struct.unpack_from('<H', data, cursor)[0]
            if code == 0:
                terminator_offset = cursor
                cursor += 2
                break
            if code not in valid:
                raise ValueError(f'{name}: invalid glyph code 0x{code:x} in string at 0x{pos:x}')
            codes.append(code)
            cursor += 2
        strings.append({
            'source': 'exe',
            'table': name,
            'offset': pos,
            'prefix': prefix,
            'prefix_offset': pos,
            'codes_offset': codes_offset,
            'terminator_offset': terminator_offset,
            'terminator': '0000',
            'codes': codes,
            'text': decode_codes(codes, charmap),
        })
        pos = cursor
    return strings


def parse_nul_table(name: str, data: bytes, start: int, end: int, charmap: dict[int, str],
                    valid: set[int]) -> list[dict]:
    if start % 2 or end % 2 or start > end or end > len(data):
        raise ValueError(f'{name}: invalid range 0x{start:x}..0x{end:x}')
    strings = []
    pos = start
    while pos < end:
        code = struct.unpack_from('<H', data, pos)[0]
        if code == 0:
            pos += 2
            continue
        if code not in valid:
            raise ValueError(f'{name}: invalid glyph code 0x{code:x} at 0x{pos:x}')
        codes_offset = pos
        codes: list[int] = []
        while True:
            if pos >= end:
                raise ValueError(f'{name}: unterminated string at 0x{codes_offset:x}')
            code = struct.unpack_from('<H', data, pos)[0]
            if code == 0:
                terminator_offset = pos
                pos += 2
                break
            if code not in valid:
                raise ValueError(f'{name}: invalid glyph code 0x{code:x} at 0x{pos:x} in string at 0x{codes_offset:x}')
            codes.append(code)
            pos += 2
        strings.append({
            'source': 'exe',
            'table': name,
            'offset': codes_offset,
            'prefix': None,
            'prefix_offset': None,
            'codes_offset': codes_offset,
            'terminator_offset': terminator_offset,
            'terminator': '0000',
            'codes': codes,
            'text': decode_codes(codes, charmap),
        })
    return strings


def parse_exe_tables(exe_name: str, data: bytes, charmap: dict[int, str],
                     valid: set[int]) -> list[dict]:
    tables = []
    for name, start, end, fmt in EXE_TABLES:
        if end > len(data):
            raise ValueError(f'{name}: table range 0x{start:x}..0x{end:x} exceeds executable')
        if fmt == 'lenpref':
            strings = parse_activity_table(name, data, start, end, charmap, valid)
        elif fmt == 'nul':
            strings = parse_nul_table(name, data, start, end, charmap, valid)
        else:
            raise ValueError(f'{name}: unknown table format {fmt}')
        for rec in strings:
            rec['file'] = exe_name
        tables.append({
            'source': 'exe',
            'file': exe_name,
            'name': name,
            'start': start,
            'end': end,
            'format': fmt,
            'strings': strings,
        })
    return tables


def parse_sjis_strings(exe_name: str, data: bytes) -> list[dict]:
    strings = []
    for offset in SJIS_OFFSETS:
        if offset >= len(data):
            raise ValueError(f'{exe_name}: SJIS offset 0x{offset:x} out of range')
        end = data.find(b'\x00', offset)
        if end < 0:
            raise ValueError(f'{exe_name}: SJIS string at 0x{offset:x} has no NUL terminator')
        raw = data[offset:end]
        try:
            text = raw.decode('cp932')
        except UnicodeDecodeError as exc:
            raise ValueError(f'{exe_name}: invalid cp932 at 0x{offset:x}: {exc}') from exc
        strings.append({
            'source': 'sjis',
            'file': exe_name,
            'offset': offset,
            'length': len(raw),
            'terminator_offset': end,
            'terminator': '00',
            'encoding': 'cp932',
            'text': text,
        })
    return strings


def verify_records(evd_files: list[dict], exe_tables: list[dict], sjis_strings: list[dict],
                   evd_sources: dict[str, bytes], exe_data: bytes, exe_name: str) -> list[str]:
    errors: list[str] = []
    expected_evd = [name.upper() for name in EVD_FILES]
    actual_evd = [rec['file'].upper() for rec in evd_files]
    if actual_evd != expected_evd:
        errors.append(f'EVD files mismatch: {actual_evd} != {expected_evd}')
    for file_rec in evd_files:
        filename = file_rec['file']
        data = evd_sources.get(filename)
        if data is None:
            errors.append(f'{filename}: source bytes missing')
            continue
        if len(data) < 8 or data[:4] != b'WCW:':
            errors.append(f'{filename}: bad WCW header')
            continue
        entry_count = struct.unpack_from('<H', data, 4)[0]
        blocks = file_rec['blocks']
        if len(blocks) != entry_count:
            errors.append(f'{filename}: block count {len(blocks)} != WCW entry count {entry_count}')
        for block_pos, block in enumerate(blocks):
            block_index = block['block_index']
            if block_index != block_pos:
                errors.append(f'{filename}: block order/index mismatch at position {block_pos}: {block_index}')
            entry = 8 + block_index * 24
            if block_index < 0 or entry + 24 > len(data):
                errors.append(f'{filename} block {block_index}: WCW entry out of range')
                continue
            payload_length, sector, sector_count = struct.unpack_from('<IHH', data, entry + 16)
            block_offset = sector * 2048
            block_end = block_offset + sector_count * 2048
            if block_end > len(data):
                errors.append(f'{filename} block {block_index}: block payload out of range')
                continue
            payload = data[block_offset:block_end]
            if payload_length > len(payload):
                errors.append(f'{filename} block {block_index}: payload length {payload_length} exceeds sector payload')
                continue
            if block['sector'] != sector:
                errors.append(f'{filename} block {block_index}: sector mismatch')
            if block['sector_count'] != sector_count:
                errors.append(f'{filename} block {block_index}: sector count mismatch')
            if block['payload_length'] != payload_length:
                errors.append(f'{filename} block {block_index}: payload length mismatch')
            if block['block_offset'] != block_offset:
                errors.append(f'{filename} block {block_index}: block offset mismatch')
            if payload_length < 0x10 or len(payload) < 0x10:
                errors.append(f'{filename} block {block_index}: payload too short for EVDT header')
                continue
            if payload[:4] != b'EVDT':
                errors.append(f'{filename} block {block_index}: lacks EVDT magic')
                continue
            table_offset = block['table_offset']
            first_string_offset = block['first_string_offset']
            raw_table_offset = struct.unpack_from('<I', payload, 4)[0]
            if table_offset != raw_table_offset:
                errors.append(f'{filename} block {block_index}: table offset 0x{table_offset:x} != raw 0x{raw_table_offset:x}')
            if table_offset < 0x10 or table_offset + 4 > payload_length:
                errors.append(f'{filename} block {block_index}: table offset 0x{table_offset:x} outside payload_length 0x{payload_length:x}')
                continue
            raw_first = struct.unpack_from('<I', payload, table_offset)[0]
            if first_string_offset != raw_first:
                errors.append(f'{filename} block {block_index}: first string offset 0x{first_string_offset:x} != raw 0x{raw_first:x}')
            if first_string_offset < table_offset or first_string_offset > payload_length or (first_string_offset - table_offset) % 4:
                errors.append(f'{filename} block {block_index}: first string offset 0x{first_string_offset:x} invalid for payload_length 0x{payload_length:x}')
                continue
            expected_strings = (first_string_offset - table_offset) // 4
            strings = block['strings']
            if len(strings) != expected_strings:
                errors.append(f'{filename} block {block_index}: string count {len(strings)} != {expected_strings}')
            for string_pos, rec in enumerate(strings):
                string_index = rec['string_index']
                if string_index != string_pos:
                    errors.append(f'{filename} block {block_index}: string order/index mismatch at position {string_pos}: {string_index}')
                if string_index < 0 or table_offset + string_index * 4 + 4 > payload_length:
                    errors.append(f'{filename} block {block_index} string {string_index}: string table entry out of range')
                    continue
                expected_offset = struct.unpack_from('<I', payload, table_offset + string_index * 4)[0]
                if rec['offset'] != expected_offset:
                    errors.append(f'{filename} block {block_index} string {string_index}: offset 0x{rec["offset"]:x} != string table entry 0x{expected_offset:x}')
                encoded = struct.pack(f'<{len(rec["codes"])}H', *rec['codes']) + b'\x00\x00'
                if rec['offset'] < 0 or rec['offset'] + len(encoded) > payload_length:
                    errors.append(f'{filename} block {block_index} string {string_index}: string exceeds payload_length')
                if rec['terminator_offset'] != rec['offset'] + len(encoded) - 2:
                    errors.append(f'{filename} block {block_index} string {string_index}: terminator offset mismatch')
                if rec['terminator_offset'] < 0 or rec['terminator_offset'] + 2 > payload_length:
                    errors.append(f'{filename} block {block_index} string {string_index}: terminator exceeds payload_length')
                offset = block_offset + rec['offset']
                if rec['file_offset'] != offset:
                    errors.append(f'{filename} block {block_index} string {string_index}: file offset mismatch')
                if offset < 0 or offset + len(encoded) > len(data) or data[offset:offset + len(encoded)] != encoded:
                    errors.append(f'{filename} block {block_index} string {string_index}: EVD bytes differ')
    expected_names = [name for name, _, _, _ in EXE_TABLES]
    actual_names = [table['name'] for table in exe_tables]
    if actual_names != expected_names:
        errors.append(f'{exe_name}: EXE table names/order mismatch: {actual_names} != {expected_names}')
    expected_defs = {name: (start, end, fmt) for name, start, end, fmt in EXE_TABLES}
    for table in exe_tables:
        name = table['name']
        start = table['start']
        end = table['end']
        expected_def = expected_defs.get(name)
        if expected_def is not None and (start, end, table['format']) != expected_def:
            errors.append(f'{exe_name} {name}: table definition mismatch')
        if start < 0 or end < start or end > len(exe_data) or start % 2 or end % 2:
            errors.append(f'{exe_name} {name}: invalid table range 0x{start:x}..0x{end:x}')
            continue
        covered = bytearray(end - start)
        for i, rec in enumerate(table['strings']):
            if rec['prefix'] is not None:
                prefix_offset = rec['prefix_offset']
                if prefix_offset != rec['offset'] or rec['codes_offset'] != rec['offset'] + 2:
                    errors.append(f'{exe_name} {name} string {i}: prefix offset mismatch')
                if (
                    prefix_offset is None or prefix_offset < 0 or prefix_offset + 2 > len(exe_data)
                    or exe_data[prefix_offset:prefix_offset + 2] != struct.pack('<H', rec['prefix'])
                ):
                    errors.append(f'{exe_name} {name} string {i}: prefix bytes differ')
                codes_offset = rec['codes_offset']
            else:
                codes_offset = rec['offset']
                if rec['codes_offset'] != codes_offset or rec['prefix_offset'] is not None:
                    errors.append(f'{exe_name} {name} string {i}: plain offset mismatch')
            encoded = struct.pack(f'<{len(rec["codes"])}H', *rec['codes']) + b'\x00\x00'
            if rec['terminator_offset'] != codes_offset + len(encoded) - 2:
                errors.append(f'{exe_name} {name} string {i}: terminator offset mismatch')
            if codes_offset < 0 or codes_offset + len(encoded) > len(exe_data) or exe_data[codes_offset:codes_offset + len(encoded)] != encoded:
                errors.append(f'{exe_name} {name} string {i}: glyph bytes differ')
            rec_start = rec['offset']
            terminator_offset = rec['terminator_offset']
            rec_end = terminator_offset + 2
            prefix_in_range = (
                rec['prefix'] is None
                or (rec['prefix_offset'] is not None and start <= rec['prefix_offset'] < end)
            )
            if (
                not prefix_in_range
                or rec_start < start or rec_start >= end
                or codes_offset < start or codes_offset >= end
                or terminator_offset < start or terminator_offset >= end
                or rec_end > end
            ):
                errors.append(f'{exe_name} {name} string {i}: record outside table range')
                continue
            overlap = False
            for byte_index in range(rec_start - start, rec_end - start):
                if covered[byte_index]:
                    overlap = True
                covered[byte_index] = 1
            if overlap:
                errors.append(f'{exe_name} {name} string {i}: bytes overlap previous record')
        for offset in range(start, end, 2):
            if not (covered[offset - start] and covered[offset - start + 1]):
                value = struct.unpack_from('<H', exe_data, offset)[0]
                if value != 0:
                    errors.append(f'{exe_name} {name}: unaccounted non-text bytes at 0x{offset:x} (0x{value:04x})')
    sjis_offsets = [rec['offset'] for rec in sjis_strings]
    if sjis_offsets != list(SJIS_OFFSETS):
        errors.append(f'{exe_name}: SJIS offsets mismatch: {sjis_offsets} != {list(SJIS_OFFSETS)}')
    for rec in sjis_strings:
        encoded = rec['text'].encode('cp932')
        if len(encoded) != rec['length']:
            errors.append(f'{exe_name} SJIS 0x{rec["offset"]:06x}: length mismatch')
        if exe_data[rec['offset']:rec['offset'] + rec['length']] != encoded:
            errors.append(f'{exe_name} SJIS 0x{rec["offset"]:06x}: bytes differ')
        if rec['terminator_offset'] != rec['offset'] + rec['length']:
            errors.append(f'{exe_name} SJIS 0x{rec["offset"]:06x}: terminator offset mismatch')
        if exe_data[rec['terminator_offset']:rec['terminator_offset'] + 1] != b'\x00':
            errors.append(f'{exe_name} SJIS 0x{rec["offset"]:06x}: missing NUL terminator')
    return errors


def write_evd_text(path: Path, evd_files: list[dict]) -> None:
    lines: list[str] = []
    for file_rec in evd_files:
        for block in file_rec['blocks']:
            for rec in block['strings']:
                lines.append(
                    f'[{rec["file"]} block={rec["block_index"]} sector={rec["sector"]} '
                    f'string={rec["string_index"]} offset=0x{rec["offset"]:04x} '
                    f'file_offset=0x{rec["file_offset"]:06x}]'
                )
                lines.append(rec['text'])
                lines.append('')
    path.write_text('\n'.join(lines), encoding='utf-8')


def write_exe_text(path: Path, exe_name: str, tables: list[dict], sjis_strings: list[dict]) -> None:
    lines: list[str] = [f'# executable glyph tables: {exe_name}', '']
    for table in tables:
        lines.append(
            f'== {table["name"]} 0x{table["start"]:06x}..0x{table["end"]:06x} '
            f'({table["format"]}) =='
        )
        for rec in table['strings']:
            prefix = f' prefix={rec["prefix"]}' if rec['prefix'] is not None else ''
            lines.append(
                f'0x{rec["offset"]:06x}{prefix} len={len(rec["codes"])} {rec["text"]}'
            )
        lines.append('')
    lines.append(f'# Shift-JIS strings: {exe_name}')
    for rec in sjis_strings:
        lines.append(
            f'0x{rec["offset"]:06x} len={rec["length"]} [{rec["encoding"]}] {rec["text"]}'
        )
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--disc', type=Path, default=DEFAULT_DISC, help='disc image (.bin)')
    ap.add_argument('--out', type=Path, default=DEFAULT_OUT, help='output directory')
    ap.add_argument('--check', action='store_true', help='extract and verify without writing output files')
    a = ap.parse_args()

    charmap = load_charmap()
    exe_name, exe_data, evd_inputs, font = read_disc_inputs(a.disc)
    valid = valid_glyph_codes(font)

    evd_files: list[dict] = []
    evd_sources: dict[str, bytes] = {}
    for filename, data in evd_inputs:
        evd_sources[filename] = data
        evd_files.append(parse_evd_file(filename, data, charmap))
    tables = parse_exe_tables(exe_name, exe_data, charmap, valid)
    sjis_strings = parse_sjis_strings(exe_name, exe_data)

    evd_blocks = sum(len(file_rec['blocks']) for file_rec in evd_files)
    evd_strings = sum(len(block['strings']) for file_rec in evd_files for block in file_rec['blocks'])
    evd_codes = sum(
        len(rec['codes'])
        for file_rec in evd_files
        for block in file_rec['blocks']
        for rec in block['strings']
    )
    exe_strings = sum(len(table['strings']) for table in tables)
    exe_codes = sum(len(rec['codes']) for table in tables for rec in table['strings'])

    evd_record = {
        'files': evd_files,
        'totals': {
            'files': len(evd_files),
            'blocks': evd_blocks,
            'strings': evd_strings,
            'glyph_codes': evd_codes,
        },
    }
    exe_record = {
        'file': exe_name,
        'tables': tables,
        'totals': {
            'tables': len(tables),
            'strings': exe_strings,
            'glyph_codes': exe_codes,
        },
    }
    sjis_record = {
        'file': exe_name,
        'strings': sjis_strings,
        'totals': {'strings': len(sjis_strings)},
    }
    dump = {'evd': evd_record, 'exe': exe_record, 'sjis': sjis_record}

    print(f'EVD: {len(evd_files)} files, {evd_blocks} blocks, {evd_strings} strings, {evd_codes} glyph codes')
    print(f'EXE: {exe_name}, {len(tables)} tables, {exe_strings} glyph strings, {exe_codes} glyph codes')
    print(f'SJIS: {exe_name}, {len(sjis_strings)} strings')

    errors = verify_records(evd_files, tables, sjis_strings, evd_sources, exe_data, exe_name)
    if errors:
        for err in errors[:20]:
            print(f'ERROR: {err}', file=sys.stderr)
        if len(errors) > 20:
            print(f'ERROR: ... and {len(errors) - 20} more', file=sys.stderr)
        raise SystemExit(f'round-trip verification failed: {len(errors)} mismatch(es)')
    print(f'round-trip verified: {evd_strings} EVD strings, {exe_strings} exe glyph strings, {len(sjis_strings)} SJIS strings')

    if a.check:
        print('check OK; no output written')
        return

    a.out.mkdir(parents=True, exist_ok=True)
    write_evd_text(a.out / 'evd_script.txt', evd_files)
    write_exe_text(a.out / 'exe_strings.txt', exe_name, tables, sjis_strings)
    (a.out / 'dump.json').write_text(
        json.dumps(dump, ensure_ascii=False, indent=1) + '\n',
        encoding='utf-8',
    )
    print(f'wrote {a.out / "evd_script.txt"}, {a.out / "exe_strings.txt"}, {a.out / "dump.json"}')


if __name__ == '__main__':
    main()
