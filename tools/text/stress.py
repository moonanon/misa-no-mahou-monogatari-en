#!/usr/bin/python3 -I
"""Stress text: every string filled with dummy English at the longest its box should hold,
its id first so a screenshot names its source. Never release text; no model involved.

    /usr/bin/python3 -I tools/text/stress.py [OUT_DIR]        # default build/stress-text
    /usr/bin/python3 -I tools/build.py --stress                 # writes the text, builds, reports without stopping

Dialogue fills three rows with words heavy in wide letters; an executable string gets twice its Japanese width
(a guess until its window is measured: tools/text/limits.py); SJIS strings keep their byte length.
"""
import itertools
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import english  # noqa: E402
import limits  # noqa: E402
from sheets import rows  # noqa: E402

WORDS = ['Wow', 'whom', 'Mom', 'swim', 'warm', 'mew', 'MW', 'meow', 'wham', 'Wilma']


def dialogue(key: str) -> str:
    words, out = itertools.cycle(WORDS), [key.replace(':', '-')]
    while True:
        nxt = out + [next(words)]
        try:
            if len(english.wrap(' '.join(nxt))) > limits.DIALOGUE['rows']:
                return ' '.join(out)
        except ValueError:
            return ' '.join(out)
        out = nxt


def label(key: str, jp_px: int, narrow: bool) -> str:
    text, words = key.split(':')[-1], itertools.cycle(WORDS)
    while True:
        nxt = f'{text} {next(words)}'
        if english.width(nxt, narrow) > 2 * jp_px:
            return text
        text = nxt


def main(out: Path) -> Path:
    dump = json.loads((REPO / 'reference' / 'text' / 'dump.json').read_text(encoding='utf-8'))
    sys.path.insert(0, str(REPO / 'tools'))
    import build
    jp_codes = {f'exe:{s["offset"]:06x}': (len(s['codes']), t['name']) for t in dump['exe']['tables'] for s in t['strings']}
    sjis = {f'sjis:{s["offset"]:06x}': s['length'] for s in dump['sjis']['strings']}
    files: dict[str, list[str]] = {}
    for stem, key, _, jp in rows(dump, {}):
        if key in jp_codes:
            n, table = jp_codes[key]
            en = label(key, n * limits.JP_CELL, table in build.NARROW_TABLES) if jp.strip() else ''
        elif key in sjis:
            en = ('S' + key[-4:] + ' ' + 'W' * 40)[:sjis[key] // 2]
        else:
            en = dialogue(key)
        files.setdefault(stem, []).append(f'{key}\t{en}')
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob('*.tsv'):
        old.unlink()
    for stem, lines in files.items():
        (out / f'{stem}.tsv').write_text('id\ten\n' + '\n'.join(lines) + '\n', encoding='utf-8')
    return out


if __name__ == '__main__':
    print(main(Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / 'build' / 'stress-text'))
