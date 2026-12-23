#!/usr/bin/python3 -I
"""Coverage log: match what the game drew (drive.py --textlog -> text.tsv) with the dump.

    /usr/bin/python3 -I tools/emu/textlog.py build/drive/RUN [RUN...] [--text DIR]

A drawn string is covered if its Japanese codes occur inside a dumped string, or its English pair codes decode to
(part of) a line in src/text. Anything else is text the dump never reached: listed in RUN/gaps.tsv, and the exit code
is 1. Prints how many dump strings the runs saw.
"""
import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / 'tools' / 'text')]
import english  # noqa: E402
from sheets import read_en  # noqa: E402


def hexes(codes) -> str:
    return ' '.join(f'{c:04x}' for c in codes)


def decode(codes: list[int]) -> str:
    out = []
    for c in codes:
        if c in (0xFFFE, 0xFFFF):
            out.append(' ')
        elif c & 0x8000:
            cs = english.NARROW_CHARS if c & 0x4000 else english.CHARS + english.SANS_MARKS
            out += [cs[i] for i in (c >> 7 & 0x7F, c & 0x7F) if i < len(cs)]
    return re.sub(r'\s+', ' ', ''.join(out)).strip()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('runs', nargs='+', type=Path)
    ap.add_argument('--text', type=Path, default=REPO / 'src' / 'text')
    a = ap.parse_args()
    dump = json.loads((REPO / 'reference' / 'text' / 'dump.json').read_text(encoding='utf-8'))
    jp: list[tuple[str, str]] = []
    for f in dump['evd']['files']:
        name = Path(f['file']).stem.split('_')[0]
        for b in f['blocks']:
            for s in b['strings']:
                codes = json.loads(s['codes']) if isinstance(s['codes'], str) else s['codes']
                jp.append((f'{name}:{s["block_index"]}:{s["string_index"]}', hexes(codes)))
    for t in dump['exe']['tables']:
        for s in t['strings']:
            codes = json.loads(s['codes']) if isinstance(s['codes'], str) else s['codes']
            jp.append((f'exe:{s["offset"]:06x}', hexes(codes)))
    en = {}
    for path in sorted(a.text.glob('*.tsv')):
        en.update({k: re.sub(r'\s+', ' ', english.normalise(v.replace('\\n', ' '))).strip() for k, v in read_en(path).items()})
    seen, gaps_all = set(), 0
    for run in a.runs:
        log = run / 'text.tsv'
        if not log.exists():
            print(f'{run}: no text.tsv (run drive.py with --textlog)')
            gaps_all += 1
            continue
        gaps = []
        for line in log.read_text().splitlines()[1:]:
            frame, addr, codes = (line.split('\t') + [''])[:3]
            cs = [int(c, 16) for c in codes.split()]
            if all(c == 0xFFFF for c in cs):      # nothing to draw
                continue
            if 0x80012E80 <= int(addr, 16) < 0x80012E80 + 12 * 32:
                continue                          # the month names build.py writes itself (MONTHS)
            if cs == [0xF4]:                      # the up arrow alone: a symbol, not text
                continue
            hit = None
            if any(c & 0x8000 and c < 0xFFFE for c in cs):
                text = decode(cs).removesuffix(':')     # build.py attaches the colon to a speaker's name
                hit = next((k for k, v in en.items() if text and text in v), None)
            else:
                h = hexes(c for c in cs if c != 0xFFFF)
                hit = next((k for k, v in jp if h and h in v), None)
            if hit:
                seen.add(hit)
            else:
                gaps.append(f'{frame}\t{addr}\t{codes}\t{decode(cs)}')
        (run / 'gaps.tsv').write_text('frame\taddress\tcodes\tenglish\n' + ''.join(g + '\n' for g in gaps))
        print(f'{run}: {len(gaps)} drawn strings not in the dump' + (f' -> {run / "gaps.tsv"}' if gaps else ''))
        gaps_all += len(gaps)
    print(f'seen {len(seen)} of {len(jp)} dump strings')
    return 1 if gaps_all else 0


if __name__ == '__main__':
    sys.exit(main())
