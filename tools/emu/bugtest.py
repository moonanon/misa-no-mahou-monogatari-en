#!/usr/bin/python3 -I
"""Test Patch B (tools/bugfix.py) in the running game: which ending does the Justice Heroine scenario pick?

    /usr/bin/python3 -I tools/emu/bugtest.py            # original and bugfix disc (build.py --bugfix --disc 1 first)

From power-on to the debug menu; then its Event call is pointed at the game's own ending check (0x800395E0) with
the scenario set to 1 and 正義感 to a chosen value, and the event the check asks for (a0 at 0x8003902C) is read.
0xA2 = the true ending, 0xA3 = the good one, 0xA4 = the bad one. 200 is the most 正義感 a player can earn.
"""
import concurrent.futures
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
NAME = 'Misa no Mahou Monogatari (Japan) (Disc 1) (Shokai Genteiban)'
DISCS = {'original': REPO / 'roms' / f'{NAME}.cue', 'bugfix': REPO / 'build' / f'{NAME} (Bugfix).cue'}
WANT = {('original', 200): 0xA4, ('original', 401): 0xA2, ('bugfix', 200): 0xA2, ('bugfix', 150): 0xA3, ('bugfix', 149): 0xA4}
ENDING = {0xA2: 'true ending', 0xA3: 'good ending', 0xA4: 'bad ending'}


def drive(*args: str) -> None:
    r = subprocess.run(['/usr/bin/python3', '-I', str(HERE / 'drive.py'), '--cheat', 'debug', *args], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f'drive.py {" ".join(args)}\n{r.stdout}{r.stderr}')


def menu(disc: str) -> None:
    cue = str(DISCS[disc])
    state = REPO / 'reference' / 'emu' / 'states' / f'bug-{disc}-menu.sstate'
    if state.exists() and state.stat().st_mtime > DISCS[disc].stat().st_mtime:
        return
    drive('--disc', cue, '--base', 'boot', '--wait', '1000', '--frames', '4000', '--auto', 'start:1700', '--save', f'bug-{disc}-title')
    drive('--disc', cue, '--base', f'bug-{disc}-title', 'none', 'select', 'none', 'none', '--every', '90', '--save', f'bug-{disc}-menu')


def ending(disc: str, justice: int) -> int:
    name = f'bugtest-{disc}-{justice}'
    drive('--disc', str(DISCS[disc]), '--base', f'bug-{disc}-menu', '--set', '8002277C=0x0C00E578:w',      # jal 0x800395E0
          '--poke', f'80093EB8=1,80093F48={justice}', 'confirm', 'none', 'confirm', '--every', '40', '--frames', '700',
          '--exec', '8003902C', '--stop', '8003902C', '--name', name)
    hit = re.search(r'pc 8003902c ra (\w+) a0 (\w+)', (REPO / 'build' / 'drive' / name / 'exec.log').read_text(), re.I)
    return int(hit[2], 16) if hit else 0


def main() -> int:
    for d, cue in DISCS.items():
        if not cue.exists():
            raise SystemExit(f'no {cue.name}' + (' (tools/build.py --bugfix --disc 1)' if d == 'bugfix' else ''))
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        list(pool.map(menu, DISCS))
        got = dict(zip(WANT, pool.map(lambda k: ending(*k), WANT)))
    for (disc, justice), want in WANT.items():
        e = got[disc, justice]
        print(f'{"ok  " if e == want else "FAIL"} {disc:8} 正義感 {justice}: event {e:#x} ({ENDING.get(e, "none")})')
    return 0 if got == WANT else 1


if __name__ == '__main__':
    sys.exit(main())
