#!/usr/bin/python3 -I
"""The base savestates every route starts from, made from power-on on the current build and remade when it changes.

    /usr/bin/python3 -I tools/emu/states.py            # make what is missing or stale (about a minute)
    /usr/bin/python3 -I tools/emu/states.py --list     # each state and whether it matches the build
    /usr/bin/python3 -I tools/emu/states.py --force

A savestate holds the old code, text and pictures, so each one is tied to a hash of its disc's executable, scripts and
interface pictures (reference/emu/states/base.json). drive.py --event/--battle/--ending/--page and playall.py call this
first. Disc 1 states play scenarios and menus; battles run only from Disc 2.
"""
import argparse
import concurrent.futures
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
STATES = REPO / 'reference' / 'emu' / 'states'
RECORD = STATES / 'base.json'
sys.path[:0] = [str(REPO / 'tools' / 'disc'), str(HERE)]

BOOT = ['--base', 'boot', '--wait', '1000']
# name -> (disc, the state it starts from, drive.py arguments, what it shows, the executable table its screen draws from); every run holds the debug flag
BASE = {
    'en-title': ('b1', '', BOOT + ['--frames', '4000',   # two Starts: Disc 1 has two opening movies
                                              '--auto', 'start:1700'], 'title menu', 'title_menu'),
    'en-dbgmenu': ('b1', 'en-title', ['none', 'select', 'none', 'none', '--every', '90'], 'debug menu (Event, Battle, Ending, ...)', 'scenario_debug_b'),
    'en-bday': ('b1', '', BOOT + ['--frames', '4000', '--auto', 'start:300'], 'birthday setup', 'birthday_zodiac'),
    'en-story': ('b1', 'en-bday', ['--auto', 'confirm:90', '--frames', '3000'], 'opening story', 'character_names'),
    'en-week': ('b1', 'en-story', ['--auto', 'start:60', '--frames', '1500'], 'weekly prompt', 'schedule_prompts_a'),
    'en-system': ('b1', 'en-week', ['confirm', 'none', 'none', 'start', 'none', 'none', '--every', '50'], 'system menu', 'system_menu'),
    'en2-title': ('b2', '', BOOT + ['--frames', '3300', '--auto', 'start:1700'], 'title menu, Disc 2', 'title_menu'),
    'en2-dbgmenu': ('b2', 'en2-title', ['none', 'select', 'none', 'none', '--every', '60'], 'debug menu, Disc 2 (battles)', 'scenario_debug_b'),
}


def fingerprint(disc: str) -> str:
    import iso
    from drive import DISCS
    cue = DISCS[disc]
    if not cue.exists():
        raise SystemExit(f'no {cue.name}: run tools/build.py')
    image = iso.Disc(cue.with_suffix('.bin'))
    h = hashlib.sha256()
    for lba, size, path in sorted(image.walk(), key=lambda f: f[2]):
        if 'SLPS' in path or path.endswith('_EVD.WCW') or path.endswith('GRP.WCW'):
            h.update(image.read(lba, size))
    return h.hexdigest()[:16]


def shows(name: str, disc: str, table: str) -> bool:
    """Load the new state for a moment: does the game draw a string of that table?"""
    run = f'state-{name}-check'
    subprocess.run(['/usr/bin/python3', '-I', str(HERE / 'drive.py'), '--disc', disc, '--cheat', 'debug', '--base', name,
                    '--frames', '30', '--textlog', '--name', run], capture_output=True)
    log = REPO / 'build' / 'drive' / run / 'text.tsv'
    dump = json.loads((REPO / 'reference' / 'text' / 'dump.json').read_text(encoding='utf-8'))
    want = {0x80020000 + s['codes_offset'] - 0x800 for t in dump['exe']['tables'] if t['name'] == table for s in t['strings']}
    return log.exists() and any(int(line.split('\t')[1], 16) in want for line in log.read_text().splitlines()[1:])


def ensure(names: list[str] | None = None, force: bool = False, quiet: bool = False) -> None:
    """Make the named states (all by default) and what they start from, if missing or from another build."""
    want: list[str] = []
    for n in names or BASE:
        chain = [n]
        while BASE[chain[0]][1]:
            chain.insert(0, BASE[chain[0]][1])
        want += [c for c in chain if c not in want]
    prints = {d: fingerprint(d) for d in {BASE[n][0] for n in want}}
    record = json.loads(RECORD.read_text()) if RECORD.exists() else {}
    todo = [n for n in want if force or record.get(n) != prints[BASE[n][0]] or not (STATES / f'{n}.sstate').exists()]
    jobs: dict[str, concurrent.futures.Future] = {}

    def make(name: str) -> None:
        disc, start, args, what, table = BASE[name]
        if start in jobs:
            jobs[start].result()
        r = subprocess.run(['/usr/bin/python3', '-I', str(HERE / 'drive.py'), '--disc', disc, '--cheat', 'debug',
                            *(['--base', start] if start else []), *args, '--save', name, '--name', f'state-{name}'],
                           capture_output=True, text=True)
        if r.returncode or 'OK ' not in r.stdout:
            raise SystemExit(f'{name}: not made ({r.stdout.strip()[-200:]} {r.stderr.strip()[-200:]})')
        if not shows(name, disc, table):
            raise SystemExit(f'{name}: the state does not show the {what} (see build/drive/state-{name}/sheet.png)')
        if not quiet:
            print(f'made {name}: {what}')

    with concurrent.futures.ThreadPoolExecutor(8) as pool:     # chains: three run at a time, the rest wait on their start
        for n in todo:
            jobs[n] = pool.submit(make, n)
        for n in todo:
            jobs[n].result()
            record[n] = prints[BASE[n][0]]
            RECORD.write_text(json.dumps(record, indent=1, sort_keys=True) + '\n')


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('names', nargs='*')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    if bad := [n for n in a.names if n not in BASE]:
        raise SystemExit(f'unknown state {", ".join(bad)} (known: {", ".join(BASE)})')
    if a.list:
        record = json.loads(RECORD.read_text()) if RECORD.exists() else {}
        now = {d: fingerprint(d) for d in ('b1', 'b2')}
        for n, (disc, start, _, what, _) in BASE.items():
            state = 'current' if record.get(n) == now[disc] and (STATES / f'{n}.sstate').exists() else 'missing' if n not in record else 'STALE'
            print(f'{n:14} {state:8} from {start or "power-on":10} {what}')
        return
    ensure(a.names, a.force)


if __name__ == '__main__':
    main()
