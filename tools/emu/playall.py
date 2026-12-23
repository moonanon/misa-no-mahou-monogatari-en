#!/usr/bin/python3 -I
"""Play every kind of screen in parallel with the text log, then one report.

    /usr/bin/python3 -I tools/emu/playall.py                      # every menu page, battle and ending, one event per file
    /usr/bin/python3 -I tools/emu/playall.py --events all         # all 270 events (long: run it once the script is English)
    /usr/bin/python3 -I tools/emu/playall.py --events I02 --jobs 6 --filter event
    /usr/bin/python3 -I tools/emu/playall.py --write              # also keep the measured rooms (tools/text/rooms.json)

The base states are remade first when the build changed (states.py), so no route runs on old code. A route fails when
  - drive.py does not end with OK, or a forced event, battle or ending never returns (a hang or a crash);
  - the game drew text the dump does not have (textlog.py);
  - English on screen is wider than its room (rooms.py), unless src/text/known-problems.json lists it.
Endings are cut short: the pictures differ, the credits are one roll shared by all 18 (ending-00 shows more of it).
Report: build/playall/report.txt. Exit code 1 on any failure.
"""
import argparse
import concurrent.futures
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = REPO / 'build' / 'drive'
PY = '/usr/bin/python3'
sys.path[:0] = [str(HERE)]
import states  # noqa: E402
from drive import PAGES  # noqa: E402

DBG = ['--cheat', 'debug']
MENU = [w for _ in range(13) for w in ('down', 'none')]
# name -> (drive.py arguments, must it return by itself)
ROUTES: dict[str, tuple[list[str], bool]] = {
    'title': (['--disc', 'b1', '--base', 'en-title', *DBG, 'down', 'none', 'down', 'none'], False),
    'debug-menu': (['--disc', 'b1', '--base', 'en-dbgmenu', *DBG, *MENU], False),
    'birthday': (['--disc', 'b1', '--base', 'en-bday', *DBG, '--auto', 'confirm:60', '--frames', '1500'], False),
    'week-hints': (['--disc', 'b1', '--base', 'en-week', *DBG, 'confirm', 'none', 'none', *(w for d in ('right', 'down', 'left', 'down', 'right', 'down', 'left', 'down') for w in (d, 'none', 'none')), '--every', '60'], False),
    'status': (['--disc', 'b1', '--base', 'en-week', *DBG, 'confirm', 'none', 'none', 'select', 'none', 'none', '--every', '50'], False),
    **{f'page-{p}': (['--page', p], False) for p in PAGES},
    'page-settings-rows': (['--page', 'settings', *(w for _ in range(5) for w in ('down', 'none'))], False),
    **{f'battle-{n}': (['--battle', str(n), '--frames', '5000'], True) for n in range(9)},
    **{f'ending-{n:02d}': (['--ending', str(n), '--frames', '500' if n else '1500'], False) for n in range(18)},
}


def events(which: str) -> dict[str, tuple[list[str], bool]]:
    dump = json.loads((REPO / 'reference' / 'text' / 'dump.json').read_text(encoding='utf-8'))
    out = {}
    for f in dump['evd']['files']:
        name = Path(f['file']).stem.split('_')[0]
        blocks = [b['block_index'] for b in f['blocks'] if b['strings']]
        if which == 'sample':
            blocks = blocks[len(blocks) // 2:][:1]
        elif which != 'all' and which != name:
            blocks = []
        out.update({f'event-{name}-{b:02d}': (['--event', f'{name}:{b}'], True) for b in blocks})
    return out


def run(name: str, args: list[str], returns: bool) -> tuple[str, bool, str]:
    r = subprocess.run([PY, '-I', str(HERE / 'drive.py'), *args, '--textlog', '--name', f'playall-{name}'],
                       capture_output=True, text=True)
    ok = r.returncode == 0 and 'OK ' in r.stdout
    info = [next((line for line in r.stdout.splitlines() if line.startswith('OK ')), (r.stdout + r.stderr).strip()[-200:] or 'no output')]
    if ok and returns and 'returned at frame' not in r.stdout:
        ok = False
        info.append('never returned to the menu')
    for tool in ('textlog.py', 'rooms.py'):
        t = subprocess.run([PY, '-I', str(HERE / tool), str(OUT / f'playall-{name}')], capture_output=True, text=True)
        lines = (t.stdout + t.stderr).strip().splitlines()
        if tool == 'rooms.py':
            allowed = json.loads((REPO / 'src/text/known-problems.json').read_text())['allowed']
            bad = [line for line in lines if line.startswith('exe:') and f'width {line.split()[0]}' not in allowed]
            ok = ok and not bad and t.returncode in (0, 1)
            info += bad or lines[-1:]
        else:
            ok = ok and t.returncode == 0
            info += lines
    return name, ok, '\n      '.join(info).replace(f'{REPO}/', '')


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--filter', default='')
    ap.add_argument('--jobs', type=int, default=6, help='emulators at once (default 6; each needs a core and about 0.5 GB)')
    ap.add_argument('--events', default='sample', help='sample (default), all, none, or a file: I00 to I06')
    ap.add_argument('--write', action='store_true', help='merge the measured rooms into tools/text/rooms.json')
    a = ap.parse_args()
    todo = {n: r for n, r in (ROUTES | events(a.events)).items() if a.filter in n}
    states.ensure()
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
        results = sorted(pool.map(lambda kv: run(kv[0], *kv[1]), todo.items()))
    bad = sum(not ok for _, ok, _ in results)
    lines = [f'{"ok  " if ok else "FAIL"} {name}: {info}' for name, ok, info in results]
    runs = [str(OUT / f'playall-{n}') for n, *_ in results if (OUT / f'playall-{n}' / 'scenes.tsv').exists()]
    seen = subprocess.run([PY, '-I', str(HERE / 'textlog.py'), *runs], capture_output=True, text=True).stdout.strip().splitlines()[-1:]
    if a.write:
        subprocess.run([PY, '-I', str(HERE / 'rooms.py'), *runs, '--write'], capture_output=True)
    report = REPO / 'build' / 'playall' / 'report.txt'
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text('\n'.join(lines + seen) + '\n')
    print('\n'.join(line for line, (_, ok, _) in zip(lines, results) if not ok))
    print(f'{len(results)} routes, {bad} failures; {" ".join(seen)} -> {report.relative_to(REPO)}')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
