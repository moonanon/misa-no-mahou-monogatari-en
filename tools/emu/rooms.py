#!/usr/bin/python3 -I
"""Measure on screen how much room each executable string has, and list text that does not fit.

    /usr/bin/python3 -I tools/emu/rooms.py build/drive/RUN [RUN...]            # faults seen in these runs
    /usr/bin/python3 -I tools/emu/rooms.py build/drive/RUN [RUN...] --write    # and merge into tools/text/rooms.json

Input: scenes.tsv (drive.py --textlog), every distinct screen with its strings, numbers and window boxes. The room of a
string is the distance from its x to the nearest of: the right edge of the window it is in, the next string or number on
its row, the edge of the screen (320 or 512). A number drawn inside the blanks of the Japanese (" 月　日") is part of
the string and does not count. The smallest room over all screens is kept in tools/text/rooms.json, with the run that
gave it; tools/build.py stops on English wider than that.
"""
import argparse
import collections
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / 'tools' / 'text')]
import english  # noqa: E402
from sheets import read_en  # noqa: E402

ROOMS = REPO / 'tools' / 'text' / 'rooms.json'
EXE_LOAD = 0x80020000
ROW = 10            # strings less than this many pixels apart in y share a row
EDGE = 4            # a window's frame
# The battle screen (320 wide) draws its two windows with its own code: command list and message box, read off the screen.
BATTLE = [(16, 16, 112, 128), (16, 160, 288, 48)]


def table() -> dict[int, dict]:
    """RAM address -> string of the executable tables, with its English (or Japanese) width."""
    sys.path[:0] = [str(REPO / 'tools')]
    from build import COLUMN_KEYS, NAME_KEYS, NARROW_TABLES, columns
    dump = json.loads((REPO / 'reference' / 'text' / 'dump.json').read_text(encoding='utf-8'))
    en = {}
    for path in (REPO / 'src' / 'text').glob('exe-*.tsv'):
        en.update(read_en(path))
    out = {}
    for t in dump['exe']['tables']:
        for s in t['strings']:
            key = f'exe:{s["offset"]:06x}'
            jp = sum(8 if c < 0xB0 else 16 for c in s['codes'])
            text = en.get(key, '')
            if text and key in COLUMN_KEYS:
                text = columns(text, s['codes'])
            width = english.width(english.normalise(text), t['name'] in NARROW_TABLES) if text else jp
            out[EXE_LOAD + s['codes_offset'] - 0x800] = {'key': key, 'table': t['name'], 'jp': jp, 'text': text, 'jp_text': s['text'],
                                                        'width': width, 'follows': key in NAME_KEYS, 'blanks': any(c in (0x10, 0x10F) for c in s['codes'])}
    return out


def scenes(path: Path):
    now, items = None, []
    for line in path.read_text().splitlines()[1:]:
        n, _, kind, x, y, a, b = (line.split('\t') + [''] * 7)[:7]
        if n != now and items:
            yield items
            items = []
        now = n
        items.append((kind, int(x), int(y), a, b))
    if items:
        yield items


def measure(items: list, strings: dict[int, dict]):
    """(string, room, what limits it) for each executable string of one screen."""
    screen = next((x * 2 for kind, x, *_ in items if kind == 'screen'), 512)
    boxes = [(x, y, int(a), int(b)) for kind, x, y, a, b in items
             if kind == 'box' and int(a) > 0 or kind == 'panel' and int(a) >= 64 and int(b) >= 16]
    if boxes:
        screen = 512                        # menus; the mode byte already changes while one is still drawn
    elif screen == 320:
        boxes += BATTLE
    drawn = [(x, y, kind) for kind, x, y, _, b in items if kind == 'number' or kind == 'text' and b.replace('ffff', '').strip()]
    for kind, x, y, a, _ in items:
        s = strings.get(int(a, 16)) if kind == 'text' else None
        if not s or not s['jp']:
            continue
        ends = [(screen, 'screen edge')]
        ends += [(bx + bw - EDGE, 'window') for bx, by, bw, bh in boxes if bx <= x < bx + bw and by <= y < by + bh]
        for ox, oy, what in drawn:
            if s['follows']:            # an enemy's name: the battle puts the next text right after it
                continue
            if abs(oy - y) < ROW and ox > x and not (s['blanks'] and what == 'number' and ox < x + s['jp']):
                ends.append((ox - 2, f'next {what} at x {ox}'))
        end, why = min(ends)
        yield s, end - x, why


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('runs', nargs='+', type=Path)
    ap.add_argument('--write', action='store_true', help='keep the smallest rooms in tools/text/rooms.json')
    a = ap.parse_args()
    strings, best = table(), {}
    for run in a.runs:
        if not (run / 'scenes.tsv').exists():
            print(f'{run}: no scenes.tsv (run drive.py with --textlog)')
            return 1
        for items in scenes(run / 'scenes.tsv'):
            for s, room, why in measure(items, strings):
                if s['key'] not in best or room < best[s['key']][1]:
                    best[s['key']] = (s, room, why, run.name)
    bad = [v for v in best.values() if v[0]['text'] and v[0]['width'] > v[1]]
    for s, room, why, run in sorted(bad, key=lambda v: v[0]['key']):
        print(f'{s["key"]}  {s["table"]}  {s["text"]!r} is {s["width"]} px, room {room} ({why}; {run})')
    if a.write:
        kept = json.loads(ROOMS.read_text()) if ROOMS.exists() else {}
        for key, (s, room, why, run) in best.items():
            if key not in kept or room <= kept[key]['room'] or kept[key]['run'] == run:
                kept[key] = {'room': room, 'why': why, 'run': run}
        ROOMS.write_text(json.dumps(dict(sorted(kept.items())), indent=0) + '\n')
    per = collections.Counter(s['table'] for s, *_ in best.values())
    print(f'{len(best)} executable strings measured, {len(bad)} do not fit; ' + ', '.join(f'{t} {n}' for t, n in per.most_common()))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
