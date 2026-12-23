#!/usr/bin/env python3
"""Who says each EVD line, read from the event commands -> reference/text/speakers.json.

    python3 -I tools/text/speakers.py [--disc PATH]

Keys are FILE:block:string; values are the Japanese name, or "" for a line shown without a speaker.
Lines no command pattern matches are left out."""
import argparse, json, re, struct, sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / 'tools' / 'disc'), str(REPO / 'tools' / 'text')]
from iso import Disc  # noqa: E402
from dump_script import DEFAULT_DISC, DEFAULT_OUT, EVD_FILES, EXE_NAMES, EXE_TABLES, load_charmap  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--disc', type=Path, default=DEFAULT_DISC)
    a = ap.parse_args()
    disc, charmap = Disc(a.disc), load_charmap()
    files = {p.upper(): (lba, size) for lba, size, p in disc.walk()}
    exe = disc.read(*files[next(n for n in EXE_NAMES if n in files)])
    start, end = next((s, e) for n, s, e, _ in EXE_TABLES if n == 'character_names')
    names, cur = [], ''
    for (code,) in struct.iter_unpack('<H', exe[start:end]):
        if code:
            cur += charmap.get(code, '?')
        elif cur:
            names.append(cur)
            cur = ''
    out, total = {}, 0
    for path in EVD_FILES:
        data = disc.read(*files[path])
        stem = path.split('/')[1].split('.')[0]
        for i in range(struct.unpack_from('<H', data, 4)[0]):
            length, sector, _ = struct.unpack_from('<IHH', data, 8 + i * 24 + 16)
            b = data[sector * 2048:sector * 2048 + length]
            table = struct.unpack_from('<I', b, 4)[0]
            count = (struct.unpack_from('<I', b, table)[0] - table) // 4
            total += count
            w = struct.unpack_from(f'<{(table - 0x10) // 2}H', b, 0x10)
            said, plain = {}, set()
            for k in range(len(w) - 4):
                # 40 clip speaker string (30 ... | 80)
                if w[k] == 0x40 and w[k + 2] < len(names) and w[k + 3] < count and w[k + 4] in (0x30, 0x80):
                    said.setdefault(w[k + 3], names[w[k + 2]])
                # 43 arg string 80 / 44 string 80: no speaker
                elif w[k] == 0x43 and w[k + 2] < count and w[k + 3] == 0x80:
                    plain.add(w[k + 2])
                elif w[k] == 0x44 and w[k + 1] < count and w[k + 2] == 0x80:
                    plain.add(w[k + 1])
            for n in range(count):
                if n in said or n in plain:
                    out[f'{stem}:{i}:{n}'] = said.get(n, '')
    disc.f.close()
    DEFAULT_OUT.mkdir(parents=True, exist_ok=True)
    (DEFAULT_OUT / 'speakers.json').write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    named = sum(1 for v in out.values() if v)
    print(f'{total} strings: {named} with a speaker, {len(out) - named} without, {total - len(out)} unmatched; '
          f'{len(names)} names')


if __name__ == '__main__':
    main()
