"""English text -> glyph codes. One code holds two letters, drawn side by side at their own widths in one 16 px cell
(src/patches/pairs.s); a letter whose neighbour does not fit the cell has a code to itself."""

import json
from functools import lru_cache
from pathlib import Path

FONT = Path(__file__).resolve().parents[2] / 'src' / 'font' / 'crimson.json'   # tools/font/mk_font.py
CHARS = ' ' + '0123456789' + 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' + 'abcdefghijklmnopqrstuvwxyz' + '.,?!\'"-:;%#&*$¥()・/+=[]@'
NARROW_FONT = FONT.with_name('crimson_narrow.json')
NARROW_CHARS = ' ' + '0123456789' + 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' + 'abcdefghijklmnopqrstuvwxyz'   # 63; slot 63 is blank
NARROW_NONE = 63
NARROW_BIT = 0x4000     # a code with this bit draws from the narrow set (labels only)
NARROW_INDEX = {c: i for i, c in enumerate(NARROW_CHARS)}
INDEX = {c: i for i, c in enumerate(CHARS)}     # = the 7-bit half of a code
SANS_MARKS = "!.'?:(),"   # the narrow set's punctuation: it is full, so these sit after CHARS in the normal set's free slots
SANS_INDEX = {c: len(CHARS) + i for i, c in enumerate(SANS_MARKS)}
ALIASES = str.maketrans({'’': "'", '‘': "'", '“': '"', '”': '"', '—': '-', '–': '-', '　': ' '})

NONE = 95               # half of a code that draws nothing and has no width (the last, blank, letter slot)
PAD = 0xFFFF            # a whole code of nothing: fills up fixed-length strings
NEWLINE = 0xFFFE        # ends a dialogue row
CELL = 16
ROW_PIXELS = 288        # dialogue row, from x = 136
ROW_CODES = 23          # the game's row buffer holds 24 with the terminator
LINES = 3               # rows per dialogue box


@lru_cache(None)
def font() -> dict[str, dict]:
    return json.loads(FONT.read_text(encoding='utf-8'))


def normalise(text: str) -> str:
    return text.replace('…', '...').translate(ALIASES)


def plate(name: str) -> str:
    """A speaker's name as stored: the colon belongs to it, and the lone colon the game draws at a fixed place is blank."""
    return '' if name == ':' else name + ':'


def narrow_font() -> dict[str, dict]:
    return json.loads(NARROW_FONT.read_text(encoding='utf-8'))


def width(text: str, narrow: bool = False) -> int:
    f, n = font(), narrow_font()
    return sum((n[c] if narrow and c in n else f[c])['width'] for c in text)


def encode(text: str, narrow: bool = False) -> list[int]:
    """Pair codes. narrow: letters, digits, spaces and SANS_MARKS in the label font, the rest from the normal one."""
    text = normalise(text)
    bad = sorted({c for c in text if c not in INDEX})
    if bad:
        raise ValueError(f'characters the font lacks: {"".join(bad)!r} in {text!r}')
    f, n = font(), narrow_font()
    out, i = [], 0
    while i < len(text):
        a, b = text[i], text[i + 1:i + 2]
        if narrow and a in SANS_INDEX:
            pair = b in SANS_INDEX and n[a]['width'] + n[b]['ink'] <= CELL
            out.append(0x8000 | SANS_INDEX[a] << 7 | (SANS_INDEX[b] if pair else NONE))
        elif narrow and a in NARROW_INDEX:
            pair = b in NARROW_INDEX and n[a]['width'] + n[b]['ink'] <= CELL
            out.append(0x8000 | NARROW_BIT | NARROW_INDEX[a] << 7 | (NARROW_INDEX[b] if pair else NARROW_NONE))
        else:
            pair = b and not (narrow and b in n) and f[a]['width'] + f[b]['ink'] <= CELL
            out.append(0x8000 | INDEX[a] << 7 | (INDEX[b] if pair else NONE))
        i += 2 if pair else 1
    return out


def fits(row: str) -> bool:
    return width(row) <= ROW_PIXELS and len(encode(row)) <= ROW_CODES


LEANS = {'a', 'an', 'the', 'to', 'of', 'my', 'your'}      # reads badly at the end of a row, away from its noun or verb


def leans(row: str) -> bool:
    return row.split(' ')[-1].lstrip('("\'').lower() in LEANS


def rows(words: list[str]) -> list[str]:
    """Fewest rows that fit. When that leaves one word alone on the last row, or a row ending on "the" or its like, break
    earlier so the rows are closer in length, if any other break allows it."""
    out, line = [], ''
    for word in words:
        new = f'{line} {word}' if line else word
        if fits(new):
            line = new
            continue
        if not fits(word):
            raise ValueError(f'word longer than a row: {word!r}')
        out.append(line)
        line = word
    out.append(line)
    if len(out) == 1 or ' ' in out[-1] and not any(map(leans, out[:-1])):
        return out

    @lru_cache(None)
    def best(start: int, left: int):
        """(cost, rows) for words[start:] in exactly `left` rows, the last of two words or more."""
        if left == 1:
            row = ' '.join(words[start:])
            return ((ROW_PIXELS - width(row)) ** 2, (row,)) if len(words) - start > 1 and fits(row) else None
        found = None
        for end in range(start + 1, len(words)):
            row = ' '.join(words[start:end])
            if not fits(row):
                break
            rest = best(end, left - 1)
            if rest:
                cost = (ROW_PIXELS - width(row)) ** 2 + rest[0] + (10 ** 6 if leans(row) else 0)
                if found is None or cost < found[0]:
                    found = cost, (row, *rest[1])
        return found

    even = best(0, len(out))
    return list(even[1]) if even else out


def wrap(text: str) -> list[str]:
    """Rows of a dialogue string; a newline in the text forces a break."""
    return [r for part in normalise(text).split('\n') for r in rows(part.split() or [''])]


def dialogue(text: str) -> tuple[list[int], list[str]]:
    """Codes for a dialogue string, and its rows."""
    lines = wrap(text)
    codes = []
    for n, line in enumerate(lines):
        codes += ([NEWLINE] if n else []) + encode(line)
    return codes, lines
