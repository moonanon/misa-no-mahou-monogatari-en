#!/usr/bin/env python3
"""Create or refresh the fill-in files from reference/text/dump.json (run dump_script.py first).

    /usr/bin/python3 -I tools/text/sheets.py

src/text/*.tsv       tracked; fill in the `en` column (`\\n` forces a line break). Existing English is kept.
reference/sheets/    gitignored; the same rows beside speaker and Japanese, regenerated each run.
"""

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / 'src' / 'text'
SHEETS = REPO / 'reference' / 'sheets'


def read_en(path: Path) -> dict[str, str]:
    """id -> English for the filled rows of one fill-in file."""
    rows = {}
    for n, line in enumerate(path.read_text(encoding='utf-8').splitlines()[1:], 2):
        if not line:
            continue
        key, _, en = line.partition('\t')
        if key in rows:
            raise SystemExit(f'{path.name}:{n}: duplicate id {key}')
        rows[key] = en
    return {k: v for k, v in rows.items() if v}


def rows(dump: dict, speakers: dict):
    """(file stem, id, speaker, Japanese) for every string, in game order."""
    for f in dump['evd']['files']:
        name = Path(f['file']).stem.split('_')[0]
        for b in f['blocks']:
            for s in b['strings']:
                key = f'{name}:{s["block_index"]}:{s["string_index"]}'
                yield f'evd-{name}', key, speakers.get(key) or '', s['text']
    for t in dump['exe']['tables']:
        for s in t['strings']:
            yield f'exe-{t["name"]}', f'exe:{s["offset"]:06x}', '', s['text']
    for s in dump['sjis']['strings']:
        yield 'exe-sjis', f'sjis:{s["offset"]:06x}', '', s['text']


def main() -> None:
    dump = json.loads((REPO / 'reference' / 'text' / 'dump.json').read_text(encoding='utf-8'))
    spk = REPO / 'reference' / 'text' / 'speakers.json'
    groups: dict[str, list] = {}
    for stem, key, who, jp in rows(dump, json.loads(spk.read_text()) if spk.exists() else {}):
        groups.setdefault(stem, []).append((key, who, jp))
    SRC.mkdir(parents=True, exist_ok=True)
    SHEETS.mkdir(parents=True, exist_ok=True)
    done = total = 0
    for stem, items in groups.items():
        path = SRC / f'{stem}.tsv'
        old = read_en(path) if path.exists() else {}
        stale = set(old) - {k for k, _, _ in items}
        if stale:
            sys.exit(f'{path.name}: ids not in the dump, not overwriting: {sorted(stale)[:5]}')
        path.write_text('id\ten\n' + ''.join(f'{k}\t{old.get(k, "")}\n' for k, _, _ in items), encoding='utf-8')
        (SHEETS / f'{stem}.tsv').write_text(
            'id\tspeaker\tjp\ten\n' + ''.join(f'{k}\t{w}\t{j}\t{old.get(k, "")}\n' for k, w, j in items), encoding='utf-8')
        done += len(old)
        total += len(items)
    print(f'{len(groups)} files, {total} strings, {done} filled')


if __name__ == '__main__':
    main()
