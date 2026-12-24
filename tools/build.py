#!/usr/bin/env python3
"""Build the patched disc(s) from the originals in roms/.

    /usr/bin/python3 -I tools/build.py [--english | --bugfix | --both] [--no-movies] [--text DIR] [--fallback FILE.json] [--disc 1]

--english (the default) inserts the translation; --bugfix applies only Patch B (tools/bugfix.py) and keeps the
Japanese; --both does both. --no-movies leaves the original movies on the disc (for a patch file, which must not carry them).

Text comes from the fill-in files in src/text/ (tools/text/sheets.py); an empty `en` stays Japanese. --text reads
another folder of the same files; --fallback fills empty rows from a JSON file {id: {"en": ...}} for test builds
(the checks then report but do not stop the build). Needs
reference/text/dump.json (tools/text/dump_script.py) and llvm-mc.

Every fault in the text (too many rows, a lone last word, no room, a glyph the font lacks, house style) goes to one
report (tools/text/checks.py); the build stops at the end with the whole list and leaves no disc image, unless each is
listed with a reason in src/text/known-problems.json. --accept REASON writes the current list there (a baseline only).

No game files are committed; roms/ and build/ are gitignored.
"""

import argparse
import hashlib
import copy
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for sub in ('disc', 'text'):
    sys.path.insert(0, str(REPO / 'tools' / sub))
import checks  # noqa: E402
import english  # noqa: E402
import limits  # noqa: E402
import roll  # noqa: E402
import walk  # noqa: E402
sys.path.insert(0, str(REPO / 'tools'))
import bugfix  # noqa: E402
import layout  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent / 'gfx'))
import english_gfx  # noqa: E402
from sheets import read_en  # noqa: E402
from write import Writer  # noqa: E402
sys.path.append(str(REPO / 'tools' / 'movie'))
import make as movie  # noqa: E402  (tools/movie)

# (name, original track-1 md5, size, executable)
DISCS = [('Misa no Mahou Monogatari (Japan) (Disc 1) (Shokai Genteiban)', 'de4b88c964e98fe83c6b492e9027fcf2',
          661168368, 'SLPS_012.74'),
         ('Misa no Mahou Monogatari (Japan) (Disc 2)', '29fdc571665928afc321f3c02bdbdf58', 681452016, 'SLPS_012.77')]
BUILD = REPO / 'build'
REPORT = BUILD / 'reword.tsv'   # dialogue that does not fit its box, or leaves one word on the last row

# extension of the executable, in RAM the game leaves unused (see src/patches/pairs.s)
EXT, EXT_SIZE = 0x80010000, 0x10000
REDIRECT_AT, ROW_AT, WIDTHS_AT, TABLE_AT, LETTERS_AT = 0x180, 0x200, 0x300, 0x400, 0x5000
NARROW_WIDTHS_AT, NARROW_AT = 0x360, 0x3000     # the 64 narrow letters (labels) end where the normal ones start
MONTHS_AT, MONTH_STRIDE = 0x2E80, 32            # calendar caption: 12 narrow month names, 16 codes each; the long strings stop here
MONTH_AT = 0x2C0                         # `month` routine in pairs.s
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
# Executable string tables drawn in the narrow set: a label next to other text on a fixed screen. Add a table when a
# screen shows it running into its neighbour.
NARROW_TABLES = {'birthday_zodiac', 'money_unit', 'stat_labels', 'system_menu', 'settings_a', 'settings_b', 'title_menu', 'popup_stat',
                 'activity', 'activity_birthday', 'activity_new_year', 'character_names', 'play_stop', 'mode_cutscene_a', 'mode_cutscene_b', 'controller_omake',
                 'memory_system', 'battle_ui', 'spell_names_a', 'spell_names_b'}      # everything in a battle, so that no line mixes two fonts
# The enemies' names. The battle counts the codes in one to place the text after it, so they are stored without padding.
NAME_KEYS = {'exe:' + k for k in '05c1dc 05c240 05c28c 05c2ec 05c354 05c3d4 05c42c 05c4a4'.split()}
# Rows of options the game marks with bars at fixed places (Settings). In src/text the options are separated by two or
# more spaces; each is centred on the Japanese option it replaces.
# Tables the game copies row by row into the dialogue window (`row` and `prompt` in pairs.s): wrapped like dialogue.
ROW_TABLES = {'schedule_prompts_b', 'choice_replies'}
# Shown only by the debug menus: their widths are not counted.
DEBUG_TABLES = {'scenario_debug_a', 'scenario_debug_b', 'scenario_debug_c'}
COLUMN_KEYS = {'exe:05960c', 'exe:059620', 'exe:059634', 'exe:059648'}
HOOK_GLYPH, HOOK_STRING, HOOK_ROW = 0x8002602C, 0x80026010, 0x8002C0A8
# Battle: 0x800407CC and 0x80040900 count the codes of the enemy's name and put the text after it 16 px a code further.
# English reads the name's width in pixels from a table instead (enemy records: 24 bytes, the name's address first).
NAME_WIDTHS_AT, ENEMIES, ENEMY_COUNT, ENEMY_SIZE = 0x2F0, 0x8007BCF4, 9, 24
NAME_LENGTH = [(0x800407CC, 0x10400000 | 10, 0x80040800), (0x80040900, 0x10400000 | 10, 0x80040934)]
HOOK_YEN, YEN_AT = 0x8003ADE8, 0x3BC          # status panel: the yen sprite goes before the number
HOOK_PAD, BUTTONS_AT = 0x80028A84, 0x280       # the only pad read: Cross confirms, Circle cancels (English builds only)
BUTTON_GLYPHS = {0xF0: 0xF1, 0xF1: 0xF0}       # ○ and ×, alone in a string: the Screen Position page's list of buttons
HOOK_PROMPT, PROMPT_AT = 0x80034CE0, 0x3A0     # the weekly prompt box has its own copy of the row loop
EXE_LOAD = 0x80020000
EVENT_NAME, EVENT_NAME_END = 0x80038570, 0x800389EC    # the calendar's event name: replaced by src/patches/event.s
# The game finds an event block through these tables, not the WCW header: per I0n_EVD.WCW, (start sector, count) u16
# pairs indexed by event id % 64, with (0, 0) for unused ids; the others are the WCW header's entries in order
# (0x80028570).
SECTOR_TABLES = [(0x800625A0, 0x2E), (0x80062658, 0x2F), (0x80062714, 0x26), (0x800627AC, 0x1A), (0x80062814, 0x38),
                 (0x800628F4, 0x2E), (0x800629AC, 0x1A)]
MODES = {'english': 'English', 'bugfix': 'Bugfix', 'both': 'English + Bugfix',
         'english-names': 'English, Localized Spells', 'both-names': 'English + Bugfix, Localized Spells'}
NAMES = REPO / 'src' / 'names' / 'localized.tsv'     # laid over src/text for the `-names` modes


def md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 22), b''):
            h.update(chunk)
    return h.hexdigest()


def assemble(name: str = 'pairs', **symbols: int) -> bytes:
    obj, out = (BUILD / f'{name}-{os.getpid()}.{kind}' for kind in ('o', 'bin'))       # the discs are built side by side
    subprocess.run(['llvm-mc', '--arch=mipsel', '-mcpu=mips1', '-filetype=obj', *(f'--defsym={k}={v}' for k, v in symbols.items()),
                    str(REPO / 'src' / 'patches' / f'{name}.s'), '-o', str(obj)], check=True)
    subprocess.run(['llvm-objcopy', '-O', 'binary', '--only-section=.text', str(obj), str(out)], check=True)
    data = out.read_bytes()
    obj.unlink()
    out.unlink()
    return data


def glyphs(codes: list[int]) -> bytes:
    return struct.pack(f'<{len(codes)}H', *codes)


def columns(text: str, jp: list[int]) -> str:
    """The options of `text`, spaced so that each is centred on the Japanese option in the same place."""
    spans, x, start = [], 0, None
    for c in [*jp, 0x10]:
        blank = c in (0x10, 0x10F)
        if not blank and start is None:
            start = x
        if blank and start is not None:
            spans.append((start, x))
            start = None
        x += 8 if c < 0xB0 else 16
    parts = re.split(r' {2,}', text.strip())
    if len(parts) != len(spans):
        raise ValueError(f'{len(parts)} options, the Japanese has {len(spans)}')
    out, space = '', english.width(' ', True)
    for part, (a, b) in zip(parts, spans):
        gap = (a + b - english.width(part, True)) / 2 - english.width(out, True)
        out += ' ' * max(1 if out else 0, round(gap / space)) + part
    return out


def patch_exe(exe: bytes, dump: dict, en: dict[str, str], report: checks.Report) -> tuple[bytes, int, int]:
    """Executable strings: written over the original when they fit (padded to the same length, so anything that walks or
    measures the table still works), else kept in the extension and swapped in by the renderer."""
    body = bytearray(exe)
    moved: list[tuple[int, list[int], str]] = []
    done = wider = 0
    for table in dump['exe']['tables']:
        rolled = {}
        if table['name'] == 'staff_credits' and any(en.get(f'exe:{s["offset"]:06x}') for s in table['strings']):
            data, away = roll.pack(table['strings'], en)
            body[roll.START:roll.START + len(data)] = data
            moved += [(EXE_LOAD + at - 0x800, codes, key) for at, codes, key in away]
            rolled = roll.placed(body, 0, table['strings'])
        for s in table['strings']:
            text = en.get(f'exe:{s["offset"]:06x}')
            key = f'exe:{s["offset"]:06x}'
            if s['prefix'] is not None:         # event names: event.s reads a pixel width where the length was
                struct.pack_into('<H', body, s['prefix_offset'], english.width(english.normalise(text), True) if text
                                 else len(s['codes']) * limits.JP_CELL)
            if not text and len(s['codes']) == 1 and s['codes'][0] in BUTTON_GLYPHS:
                struct.pack_into('<H', body, s['codes_offset'], BUTTON_GLYPHS[s['codes'][0]])
            if not text:
                continue
            if table['name'] == 'character_names':
                text = english.plate(text)
            narrow = table['name'] in NARROW_TABLES
            try:
                if key in COLUMN_KEYS:
                    text = columns(text, s['codes'])
                if table['name'] in ROW_TABLES:
                    codes, lines = english.dialogue(text)
                    if len(lines) > english.LINES:
                        report.fail('box', key, f'{len(lines)} rows, the box has {english.LINES}: ' + ' | '.join(lines))
                    elif len(lines) > 1 and ' ' not in lines[-1]:
                        report.fail('orphan', key, 'one word alone on the last row: ' + ' | '.join(lines))
                else:
                    codes = english.encode(text, narrow)
            except ValueError as e:
                report.fail('glyph', key, str(e))
                continue
            slot = len(s['codes'])
            wide, jp_px = english.width(english.normalise(text), narrow), slot * limits.JP_CELL
            if table['name'] in ROW_TABLES or table['name'] in DEBUG_TABLES:
                pass
            elif (room := limits.room(table['name'], key)) is not None:
                if wide > room:
                    report.fail('width', key, f'{text!r} is {wide} px, the room is {room}')
            elif wide > jp_px:
                wider += 1
                report.note(key, f'{text!r} is {wide} px, its Japanese {jp_px} ({table["name"]}, window unmeasured)')
            at = s['codes_offset']
            done += 1
            if key in rolled:
                continue
            if len(codes) <= slot:
                body[at:at + slot * 2] = glyphs(codes + [0 if key in NAME_KEYS else english.PAD] * (slot - len(codes)))
            else:
                moved.append((EXE_LOAD + at - 0x800, codes, key))
    for s in dump['sjis']['strings']:
        text = en.get(f'sjis:{s["offset"]:06x}')
        if not text:
            continue
        wide = ''.join('　' if c == ' ' else chr(ord(c) + 0xFEE0) if '!' <= c <= '~' else c
                       for c in unicodedata.normalize('NFKC', text)).encode('cp932')
        if len(wide) > s['length']:
            report.fail('width', f'sjis:{s["offset"]:06x}', f'{text!r} is longer than {s["length"] // 2} characters')
            continue
        body[s['offset']:s['offset'] + s['length']] = wide.ljust(s['length'], b'\0')
        done += 1

    ext = bytearray(EXT_SIZE)
    code = assemble()
    ext[:len(code)] = code
    for name, at in (('glyph', 0), ('redirect', REDIRECT_AT), ('row', ROW_AT), ('month', MONTH_AT), ('prompt', PROMPT_AT), ('yen', YEN_AT),
                     ('buttons', BUTTONS_AT)):
        if not any(code[at:at + 16]):       # the hooks jump here: an empty routine hangs the game
            raise SystemExit(f'pairs.s: no code for `{name}` at {at:#x}')
    assert len(english.CHARS) <= english.NONE
    for i, c in enumerate(english.CHARS):
        ext[WIDTHS_AT + i] = english.font()[c]['width']
        ext[LETTERS_AT + i * 0x80:LETTERS_AT + (i + 1) * 0x80] = bytes.fromhex(english.font()[c]['rows'])
    assert len(english.CHARS + english.SANS_MARKS) <= english.NONE
    for c, i in english.SANS_INDEX.items():
        ext[WIDTHS_AT + i] = english.narrow_font()[c]['width']
        ext[LETTERS_AT + i * 0x80:LETTERS_AT + (i + 1) * 0x80] = bytes.fromhex(english.narrow_font()[c]['rows'])
    assert len(english.NARROW_CHARS) == english.NARROW_NONE
    for i, c in enumerate(english.NARROW_CHARS):
        ext[NARROW_WIDTHS_AT + i] = english.narrow_font()[c]['width']
        ext[NARROW_AT + i * 0x80:NARROW_AT + (i + 1) * 0x80] = bytes.fromhex(english.narrow_font()[c]['rows'])
    for i, name in enumerate(MONTHS):
        data = glyphs(english.encode(name, True) + [0])
        assert len(data) <= MONTH_STRIDE
        ext[MONTHS_AT + i * MONTH_STRIDE:MONTHS_AT + i * MONTH_STRIDE + len(data)] = data
    moved.sort()
    pos = TABLE_AT + 4 + 4 * len(moved)
    placed = 0
    stored: dict[bytes, int] = {}       # identical strings share one copy
    for old, codes, key in moved:
        data = glyphs(codes + [0])      # 2-byte aligned, as the game's own strings are
        at = stored.get(data)
        if at is None:
            if pos + len(data) > MONTHS_AT:     # the string stays Japanese: its redirect entry is not written
                report.fail('space', key, f'executable extension full ({MONTHS_AT - TABLE_AT} bytes for long strings)')
                continue
            at = stored[data] = pos
            ext[pos:pos + len(data)] = data
            pos += len(data)
        assert old % 2 == 0 and 0 <= old - EXE_LOAD < 1 << 19 and at < 1 << 15
        struct.pack_into('<I', ext, TABLE_AT + 4 + 4 * placed, (old - EXE_LOAD) >> 1 << 14 | at >> 1)
        placed += 1
    struct.pack_into('<I', ext, TABLE_AT, placed)

    out = bytearray(body[:0x800]) + ext + body[0x800:]
    struct.pack_into('<II', out, 0x18, EXT, len(out) - 0x800)

    def word(addr: int, old: int, value: int) -> None:
        if struct.unpack_from('<I', out, 0x800 + addr - EXT)[0] != old:
            raise SystemExit(f'{addr:08X}: not the expected instruction')
        struct.pack_into('<I', out, 0x800 + addr - EXT, value)

    word(HOOK_GLYPH, 0x10400037, 0x10400000 | (((EXT - HOOK_GLYPH - 4) >> 2) & 0xFFFF))          # beqz v0, glyph
    word(HOOK_STRING, 0x24120010, 0x08000000 | (((EXT + REDIRECT_AT) >> 2) & 0x3FFFFFF))        # j redirect
    word(HOOK_STRING + 4, 0x01608821, 0x24120010)                                               # addiu s2, zero, 16
    word(HOOK_ROW, 0x02602021, 0x0C000000 | (((EXT + ROW_AT) >> 2) & 0x3FFFFFF))                # jal row
    word(HOOK_ROW + 4, 0x86220000, 0x02602021)                                                  # move a0, s3
    word(HOOK_ROW + 8, 0x00000000, 0x08000000 | ((0x8002C0E0 >> 2) & 0x3FFFFFF))                # j: draw the row
    word(HOOK_ROW + 12, 0x10400007, 0x00000000)                                                 # nop
    word(HOOK_PROMPT, 0x02602021, 0x0C000000 | (((EXT + PROMPT_AT) >> 2) & 0x3FFFFFF))          # jal prompt
    word(HOOK_PROMPT + 4, 0x86420000, 0x02602021)                                               # move a0, s3
    word(HOOK_PROMPT + 8, 0x00000000, 0x08000000 | ((0x80034D18 >> 2) & 0x3FFFFFF))             # j: draw the row
    word(HOOK_PROMPT + 12, 0x10400007, 0x00000000)                                              # nop
    widths = [english.width(english.normalise(en[k]), True) if en.get(k) else n * limits.JP_CELL
              for k, n in (('exe:00106c', 3), ('exe:001074', 1))]
    event = assemble('event', BIRTHDAY_W=widths[0], SEP_W=widths[1])
    assert 0 < len(event) <= EVENT_NAME_END - EVENT_NAME
    word(EVENT_NAME, 0x27BDF848, 0)
    out[0x800 + EVENT_NAME - EXT:0x800 + EVENT_NAME_END - EXT] = event.ljust(EVENT_NAME_END - EVENT_NAME, b'\0')
    keys = {EXE_LOAD + s['codes_offset'] - 0x800: (f'exe:{s["offset"]:06x}', len(s['codes']))
            for t in dump['exe']['tables'] for s in t['strings']}
    for i in range(ENEMY_COUNT):
        key, n = keys[struct.unpack_from('<I', out, 0x800 + ENEMIES + i * ENEMY_SIZE - EXT)[0]]
        out[0x800 + NAME_WIDTHS_AT + i] = english.width(english.normalise(en[key]), True) if en.get(key) else n * limits.JP_CELL
    for at, first, shift in NAME_LENGTH:
        word(at, first, 0x3C028009)                                     # lui v0, 0x8009
        for i, op in enumerate((0x8C423D60, 0x3C018001, 0x00220821, 0x90300000 | NAME_WIDTHS_AT, *[0] * 6)):
            struct.pack_into('<I', out, 0x800 + at + 4 + 4 * i - EXT, op)   # s0 = widths[enemy]
        word(shift, 0x00108100, 0)                                      # sll s0, s0, 4
    word(HOOK_PAD, 0x00432827, 0x08000000 | (((EXT + BUTTONS_AT) >> 2) & 0x3FFFFFF))            # j buttons
    word(HOOK_PAD + 4, 0x10880005, 0x00432827)                                                  # nor a1, v0, v1
    word(HOOK_YEN, 0x3C048008, 0x0C000000 | (((EXT + YEN_AT) >> 2) & 0x3FFFFFF))               # jal yen
    word(HOOK_YEN + 4, 0x24848AB0, 0)                                                           # nop
    # calendar caption (0x8003C174): the month number and the string 月 become one month name
    for addr, old, new in [(0x8003C174, 0x24040152, 0x24040152), (0x8003C178, 0x24050035, 0x24050035),
                           (0x8003C17C, 0x0C00F1EF, 0x0C000000 | (((EXT + MONTH_AT) >> 2) & 0x3FFFFFF)),
                           (0x8003C180, 0x02203021, 0), (0x8003C184, 0x24040167, 0), (0x8003C188, 0x24050035, 0),
                           (0x8003C18C, 0x3C078008, 0), (0x8003C190, 0x24E78692, 0), (0x8003C194, 0x0C00984F, 0),
                           (0x8003C198, 0x00003021, 0)]:
        word(addr, old, new)
    return bytes(out), done, placed, wider


def menus(payload: bytes, block: dict) -> dict[int, int]:
    """{string: options} for the block's choice commands: 0x70 string a (two options), 0x71 string a b (three). The cursor
    stops on one row per option."""
    n = (block['table_offset'] - 16) // 2
    words = struct.unpack_from(f'<{n}H', payload, 16)
    out = {}
    for i in range(n - 3):
        options = {0x70: 2, 0x71: 3}.get(words[i])
        if options and words[i + 1] < len(block['strings']) and max(words[i + 2:i + 1 + options]) < 0x100:
            codes = block['strings'][words[i + 1]]['codes']
            filled = [r for r in range(0, len(codes), 18) if any(c not in (0x10, 0x10F) for c in codes[r:r + 18])]
            if len(filled) == options:
                out[words[i + 1]] = options
    return out


def patch_block(payload: bytes, block: dict, name: str, en: dict[str, str], faults: dict[str, tuple],
                report: checks.Report) -> bytes:
    table = block['table_offset']
    n = len(block['strings'])
    options = menus(payload, block)
    out = bytearray(payload[:table]) + bytes(4 * n)
    for i, s in enumerate(block['strings']):
        key = f'{name}:{block["block_index"]}:{s["string_index"]}'
        codes = s['codes']
        if en.get(key):
            try:
                new, lines = english.dialogue(en[key])
            except ValueError as e:
                report.fail('glyph', key, str(e))
                new, lines = codes, []
            if i in options and lines and len(lines) != options[i]:
                report.fail('menu', key, f'{len(lines)} rows for {options[i]} options: ' + ' | '.join(lines))
            if len(lines) > english.LINES:
                faults[key] = (f'{len(lines)} rows', lines)
                report.fail('box', key, f'{len(lines)} rows, the box has {english.LINES}: ' + ' | '.join(lines))
            elif i not in options and '\n' not in en[key] and len(lines) > 1 and ' ' not in lines[-1]:
                faults[key] = ('orphan', lines)
                report.fail('orphan', key, 'one word alone on the last row: ' + ' | '.join(lines))
            codes = new
        struct.pack_into('<I', out, table + 4 * i, len(out))
        out += glyphs(codes + [0])
    out += b'\0' * (-len(out) % 4)
    return bytes(out)


def patch_events(data: bytes, file: dict, en: dict[str, str],
                 faults: dict[str, tuple], report: checks.Report) -> tuple[bytes, dict[int, tuple]]:
    """One WCW file of event blocks. A block that outgrows its sectors moves to the end of the file; returns
    {block index: (start, count)} for the moved ones, which the executable's sector table must follow."""
    name = Path(file['file']).stem.split('_')[0]
    out = bytearray(data)
    moved: dict[int, tuple[int, int]] = {}
    for block in file['blocks']:
        keys = [f'{name}:{block["block_index"]}:{s["string_index"]}' for s in block['strings']]
        if not any(en.get(k) for k in keys):
            continue
        start, count = block['sector'], block['sector_count']
        new = patch_block(data[start * 2048:(start + count) * 2048], block, name, en, faults, report)
        need = (len(new) + 2047) // 2048
        if len(new) > limits.DIALOGUE['block_bytes']:
            for k in keys:                  # the whole block stays Japanese
                if en.get(k):
                    report.fail('space', k, f'block {name}:{block["block_index"]} is {len(new)} bytes, the game\'s buffer 8192')
            continue
        if need > count:
            start, count = len(out) // 2048, need
            out += bytes(need * 2048)
            moved[block['block_index']] = (start, count)
        out[start * 2048:(start + count) * 2048] = new.ljust(count * 2048, b'\0')
        struct.pack_into('<IHH', out, 8 + block['block_index'] * 24 + 16, len(new), start, count)
    return bytes(out), moved


def move_sectors(exe: bytes, file_index: int, moved: dict[int, tuple[int, int]]) -> bytes:
    """Point the executable's sector table of one event file at its moved blocks."""
    table, n = SECTOR_TABLES[file_index]
    at = table - EXE_LOAD + 0x800
    used = [i for i in range(n) if struct.unpack_from('<HH', exe, at + 4 * i) != (0, 0)]
    out = bytearray(exe)
    for block, (start, count) in moved.items():
        struct.pack_into('<HH', out, at + 4 * used[block], start, count)
    return bytes(out)


def build_disc(index: int, name: str, want_md5: str, size: int, exe_name: str, dump: dict, en: dict[str, str],
               mode: str, report: checks.Report, movies: bool = True) -> list[Path]:
    orig_bin = REPO / 'roms' / f'{name}.bin'
    orig_cue = REPO / 'roms' / f'{name}.cue'
    if not orig_bin.exists() or not orig_cue.exists():
        raise SystemExit(f'put the original disc in roms/: missing {name}.bin/.cue')
    if orig_bin.stat().st_size != size or md5(orig_bin) != want_md5:
        raise SystemExit(f'{orig_bin.name}: not the expected dump')
    out = f'{name} ({MODES[mode]})'
    shutil.copyfile(orig_bin, BUILD / f'{out}.bin')
    disc = Writer(BUILD / f'{out}.bin')
    where = {p: (lba, sz) for lba, sz, p in disc.walk()}
    exe = disc.read(*where[exe_name])
    dest = BUILD / 'disc' / f'd{index + 1}'
    dest.mkdir(parents=True, exist_ok=True)
    (dest / exe_name).write_bytes(exe)
    (dest / 'SYSTEM.CNF').write_bytes(disc.read(*where['SYSTEM.CNF']))

    faults: dict[str, tuple] = {}
    grown = done = redirected = 0
    ledger = checks.Ledger(exe_name, exe)
    if mode != 'bugfix':
        for i, file in enumerate(dump['evd']['files']):
            data = disc.read(*where[file['file']])
            new, moved = patch_events(data, file, en, faults, report)
            if new != data:
                disc.replace(file['file'], new)
            exe = move_sectors(exe, i, moved)
            grown += len(moved)
    if mode != 'bugfix':
        for arch in sorted({a for a, _, _ in english_gfx.EDITS}):
            data = disc.read(*where[f'WCW/{arch}'])
            new = english_gfx.apply(arch, data)
            if new != data:
                disc.replace(f'WCW/{arch}', new)
        redrawn = movie.sectors(disc) if movies else {}
        for lba, raw in redrawn.items():
            disc.f.seek(lba * 2352)
            disc.f.write(raw)
        print(f'    movies: {len(redrawn)} sectors in English' if movies else '    movies: left as they were')
    ledger.step('event sector tables', exe, report)
    if mode in ('bugfix', 'both', 'both-names'):
        exe = bugfix.apply(exe)
        ledger.step('bugfix', exe, report)
    if mode != 'bugfix':
        ledger.insert(0x800, EXT_SIZE)
        exe, done, redirected, wider = patch_exe(exe, dump, en, report)
        ledger.step('executable text', exe, report)
        exe = layout.apply(exe)
        ledger.step('layout', exe, report)
        if index == 0:
            report.count('executable strings wider than their Japanese, window unmeasured', wider)
    ledger.write(BUILD / f'bytes-d{index + 1}.txt')
    disc.replace(exe_name, exe)
    if mode != 'bugfix':                    # read back what the game will read
        where = {p: (lba, sz) for lba, sz, p in disc.walk()}
        built = disc.read(*where[exe_name])
        printer = walk.Printer(built[0x800:0x800 + EXT_SIZE])
        for i, file in enumerate(dump['evd']['files']):
            walk.events(report, printer, built, i, disc.read(*where[file['file']]), file, en, EXE_LOAD, SECTOR_TABLES)
        walk.executable(report, printer, built, dump, en, EXT, EXE_LOAD, EXT_SIZE)
    disc.close()
    lines = [f'FILE "{out}.bin" BINARY' if l.startswith('FILE ') else l for l in orig_cue.read_text().splitlines()]
    (BUILD / f'{out}.cue').write_text('\n'.join(lines) + '\n')
    outputs = [BUILD / f'{out}.bin', BUILD / f'{out}.cue']
    fixes = f', {len(bugfix.FIXES)} fixes' if mode != 'english' else ''
    print(f'OK  {out}: {done} executable strings ({redirected} longer than their slot), {grown} script blocks moved'
          f'{fixes}')
    if mode != 'bugfix':
        part = REPORT.with_suffix(f'.{os.getpid()}')
        part.write_text('id\tfault\ttext\n' + ''.join(f'{k}\t{f}\t{" | ".join(r)}\n' for k, (f, r) in faults.items()))
        part.replace(REPORT)
        orphans = sum(f == 'orphan' for f, _ in faults.values())
        print(f'    to reword: {len(faults) - orphans} lines need more than {english.LINES} rows and are cut off on '
              f'screen, {orphans} end in a row of one word -> {REPORT.relative_to(REPO)}')
    return outputs


def one_disc(index: int, dump: dict, en: dict[str, str], mode: str, report: checks.Report, movies: bool) -> tuple[list[Path], checks.Report]:
    """A disc in its own process: the text's faults go in with `report`, this disc's own counts come out."""
    report = copy.copy(report)
    report.counts = {}
    return build_disc(index, *DISCS[index], dump, en, mode, report, movies), report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--text', type=Path, default=REPO / 'src' / 'text')
    ap.add_argument('--fallback', type=Path)
    ap.add_argument('--disc', type=int, choices=(1, 2))
    which = ap.add_mutually_exclusive_group()
    for m in MODES:
        which.add_argument(f'--{m}', dest='mode', action='store_const', const=m)
    ap.add_argument('--no-movies', action='store_true', help='leave the original movies on the discs')
    ap.add_argument('--stress', action='store_true', help='build from tools/text/stress.py dummy English; report, never stop')
    ap.add_argument('--accept', metavar='REASON', help='write the current problems and counts to known-problems.json')
    ap.set_defaults(mode='english')
    a = ap.parse_args()
    if a.stress:
        import stress
        a.text = stress.main(BUILD / 'stress-text')
    dump = json.loads((REPO / 'reference' / 'text' / 'dump.json').read_text(encoding='utf-8'))
    en: dict[str, str] = {}
    if a.fallback:
        for key, v in json.loads(a.fallback.read_text(encoding='utf-8')).items():
            # unchecked text: drop what the font lacks rather than stop
            en[key.replace('_EVD:', ':')] = ''.join(c for c in english.normalise(v['en']) if c in english.INDEX or c == '\n')
    for path in sorted(a.text.glob('*.tsv')):
        en.update({k: v.replace('\\n', '\n') for k, v in read_en(path).items()})
    if a.mode.endswith('-names'):
        en.update(read_en(NAMES))
    BUILD.mkdir(exist_ok=True)
    report = checks.Report()
    for have, want, what in [((english.ROW_PIXELS, english.ROW_CODES, english.LINES),
                              tuple(limits.DIALOGUE[k] for k in ('row_pixels', 'row_codes', 'rows')), 'dialogue row'),
                             (MONTHS_AT - TABLE_AT, limits.EXT_STRING_BYTES, 'extension for long strings')]:
        if have != want:
            report.fail('limits', what, f'the build uses {have}, tools/text/limits.py says {want}')
    if a.mode != 'bugfix':
        text_checks(dump, en, report)
    outputs = []
    with ProcessPoolExecutor(len(DISCS)) as pool:
        jobs = [pool.submit(one_disc, i, dump, en, a.mode, report, not a.no_movies) for i in range(len(DISCS)) if a.disc in (None, i + 1)]
        for job in jobs:
            paths, part = job.result()
            outputs += paths
            for key, why in part.found.items():
                report.found.setdefault(key, why)
            for key, why in part.notes.items():
                report.notes.setdefault(key, why)
            for what, n in part.counts.items():
                report.count(what, n)
    if a.accept:
        report.accept(a.accept)
    if not report.finish(stop=not (a.fallback or a.stress)):
        for path in outputs:
            path.unlink(missing_ok=True)
        raise SystemExit('build stopped: fix the problems above or list them with a reason in src/text/known-problems.json')


def text_checks(dump: dict, en: dict[str, str], report: checks.Report) -> None:
    """Gates on the text itself, before it is placed."""
    jp, untranslated = {}, 0
    for f in dump['evd']['files']:
        name = Path(f['file']).stem.split('_')[0]
        for b in f['blocks']:
            for s in b['strings']:
                key = f'{name}:{s["block_index"]}:{s["string_index"]}'
                jp[key] = s['text']
                untranslated += not en.get(key)
    for t in dump['exe']['tables']:
        for s in t['strings']:
            jp[f'exe:{s["offset"]:06x}'] = s['text']
    for s in dump['sjis']['strings']:
        jp[f'sjis:{s["offset"]:06x}'] = s['text']
    for key, text in en.items():
        if key not in jp:
            report.fail('unknown', key, 'English for an id the dump does not have')
            continue
        checks.line(report, key, jp[key], text)
        # 18 blanks are a whole row of the box: left empty on purpose (a tarot card's name is drawn there)
        if key[0] == 'I' and text and jp[key].startswith('\u3000' * 18) and not text.startswith('\n') and len(english.wrap(text)) < english.LINES:
            report.fail('firstrow', key, f'the Japanese leaves the first row empty, start with \\n: {text!r}')
    report.count('script lines without English', untranslated)


if __name__ == '__main__':
    main()
