#!/usr/bin/env python3
"""Drive the game headless to a screen by name: a base savestate plus named routes (button presses), played in
PCSX-Redux with tools/emu/drive.lua, one contact sheet of the distinct screens per run.

    python3 -I tools/emu/drive.py --base boot --wait 1000 --frames 6000 --auto start:300 --save title
    python3 -I tools/emu/drive.py --base title cross                     # press Cross at the title
    python3 -I tools/emu/drive.py --base title down cross --every 40
    python3 -I tools/emu/drive.py --event I02:34                         # play one event by block (or event id)
    python3 -I tools/emu/drive.py --battle 1 | --ending 2 | --page save  # a battle, an ending, a system-menu page
    python3 -I tools/emu/drive.py --list

States are tied to a disc: name them after it (d1-title, d2-title).
Output: build/drive/<name>/sheet.png (every distinct screen, taken just before each press and at the end),
u<n>.png, screens.tsv (n, frame, the step about to be pressed), log.txt. --dump adds ram.bin (2 MiB main RAM).

States live in reference/emu/states/<name>.sstate (gitignored): `--save NAME` writes one at the end of the run. The
base `boot` is no state: power-on through the BIOS (use --wait to sit through the logos).
A word that isn't a route is a button (cross circle square triangle start select up down left right l1 r1 l2 r2;
`none` waits one slot; `confirm` and `cancel` are Cross and Circle on the English discs, the reverse on the Japanese) or a RAM write ADDR=VAL done at that point.
Routes marked `?` in --list are not verified yet: check the sheet and fix the table.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
REPO = HERE.parents[1]
OUT = REPO / 'build' / 'drive'
STATES = REPO / 'reference' / 'emu' / 'states'
BUTTONS = {'confirm', 'cancel', 'none', 'cross', 'circle', 'square', 'triangle', 'start', 'select', 'up', 'down', 'left', 'right',
           'l1', 'r1', 'l2', 'r2'}
DISC = REPO / 'roms' / 'Misa no Mahou Monogatari (Japan) (Disc 1) (Shokai Genteiban).cue'
DISCS = {'1': REPO / 'roms' / 'Misa no Mahou Monogatari (Japan) (Disc 1) (Shokai Genteiban).cue', 'b1': REPO / 'build' / 'Misa no Mahou Monogatari (Japan) (Disc 1) (Shokai Genteiban) (English).cue', '2': REPO / 'roms' / 'Misa no Mahou Monogatari (Japan) (Disc 2).cue', 'b2': REPO / 'build' / 'Misa no Mahou Monogatari (Japan) (Disc 2) (English).cue'}  # --disc 1 / 2 (originals), b1 / b2 (builds)

# name -> (presses, verified, what it shows). Fill in as screens are mapped.
ROUTES: dict[str, tuple[str, bool, str]] = {
    'ok': ('confirm', True, 'Cross on the English discs, Circle on the Japanese ones'),
    'back': ('cancel', True, 'Circle on the English discs, Cross on the Japanese ones'),
    'title': ('', True, 'title menu (base d1-title; from boot: Start during opening)'),
    'dbg_menu': ('select', True, 'debug: Event/Battle/Ending/... menu (title screen, needs the debug flag)'),
    'dbg_disc': ('square', True, 'debug: DISC SIDE menu (title screen, needs the debug flag)'),
    'dbg_level': ('triangle', True, 'debug: scenario select, 6 games (title screen, needs the debug flag)'),
    'cmd_menu': ('confirm', True, 'weekly command prompt -> command grid (base dbg-play2)'),
    'dbg_date': ('l1+square', True, 'debug: date editor (needs the debug flag; at the weekly prompt)'),
    'dbg_stats': ('l1+triangle', True, 'debug: stat editor'),
    'dbg_ivfg': ('l1+confirm', True, 'debug: IVFG editor (0-9 values)'),
    'dbg_gvfg': ('l1+cancel', True, 'debug: GVFG editor (0-9 values)'),
    'new_game': ('confirm', True, 'from d1-title: confirm on はじめから -> birthday setup (fade, allow ~900 frames)'),
}

# RAM map (found with ramsearch.py): addresses are KSEG0 (80xxxxxx).
# name -> (--set values, what).
CHEATS: dict[str, tuple[str, str]] = {
    'debug': ('800937C4=1', 'TCRF debug flag, poked every frame so it holds from power-on (init reads it once)'),
}


# --page: a system-menu page -> how many times Down is pressed
PAGES = {'settings': 0, 'save': 1, 'load': 2, 'status': 3, 'schedule': 4, 'quit': 5}
EVENT_NO, BATTLE_NO, ENDING_NO = '800937C8', '800937D0', '80093940'   # the debug menu's counters
EVENT_DONE, BATTLE_DONE, ENDING_DONE = '80022784', '80022AEC', '80022C5C'   # its code after each call returns

VOICE_OFF = '80103A1A=1:b'                     # the Voice setting: with it on, each line waits for its clip
ENEMY_DOWN = '80093B78=0'                      # enemy HP: 0 at its next check wins the battle
BATTLE_STATS = '80093ED0=300,80093F60=500'     # what the game's own battle test sets (0x80044684)


def event_id(spec: str) -> int:
    """162, 0xA2 or I02:34 (dump block): the id is file * 64 + the n-th used entry of the file's sector table."""
    m = re.fullmatch(r'I0([0-6]):(\d+)', spec)
    if not m:
        return int(spec, 0)
    import struct
    sys.path[:0] = [str(REPO / 'tools')]
    from build import EXE_LOAD, SECTOR_TABLES
    exe = (REPO / 'build' / 'disc' / 'd1' / 'SLPS_012.74').read_bytes()
    table, n = SECTOR_TABLES[int(m[1])]
    used = [i for i in range(n) if struct.unpack_from('<HH', exe, table - EXE_LOAD + 0x800 + 4 * i) != (0, 0)]
    if int(m[2]) >= len(used):
        raise SystemExit(f'{spec}: that file has blocks 0 to {len(used) - 1}')
    return int(m[1]) * 64 + used[int(m[2])]


def forced(a) -> None:
    """Turn --event/--battle/--ending/--page into a base state, presses and a stop."""
    import states
    a.cheat = ','.join(filter(None, [a.cheat, 'debug'] if 'debug' not in a.cheat else [a.cheat]))
    if a.page:
        base, a.disc = 'en-system', 'b1'
        a.words, a.every = ['none'] + ['down', 'none'] * PAGES[a.page] + ['confirm', 'none', 'none', 'none', 'none'] + a.words, 50
        a.name = a.name or f'page-{a.page}'
    else:
        a.every = 40
        if a.event:
            n, base, a.disc, a.stop = event_id(a.event), 'en-dbgmenu', 'b1', EVENT_DONE
            a.words, a.name = ['confirm', 'none', f'{EVENT_NO}={n}', 'confirm'], a.name or f'event-{n:03d}'
        elif a.battle is not None:
            base, a.disc, a.stop = 'en2-dbgmenu', 'b2', BATTLE_DONE
            a.words, a.name = ['down', 'none', 'confirm', 'none', f'{BATTLE_NO}={a.battle}', 'confirm'], a.name or f'battle-{a.battle}'
        else:
            base, a.disc, a.stop = 'en-dbgmenu', 'b1', ENDING_DONE
            a.words = ['down', 'none', 'down', 'none', 'confirm', 'none', f'{ENDING_NO}={a.ending}', 'confirm']
            a.name = a.name or f'ending-{a.ending:02d}'
        a.frames = a.frames or 6000
        a.poke = ','.join(filter(None, [a.poke, VOICE_OFF]))
        if a.battle is not None:
            a.set = a.set or BATTLE_STATS
            # an odd interval: battles update every other frame and miss presses that always land on the skipped one
            a.auto = a.auto or 'down/confirm/confirm/confirm:41'
            a.late = a.late or f'2000:{ENEMY_DOWN}'     # some turns first, then win
        elif a.event:
            a.auto = a.auto or 'confirm:30'
    states.ensure([base])
    a.base = base


PAD_READ, PAD_ORIGINAL = 0x80028A84, 0x00432827     # build.py replaces this instruction in the English discs


def swapped(cue: Path) -> bool:
    """Does Cross confirm on this disc?"""
    import struct
    sys.path[:0] = [str(REPO / 'tools' / 'disc')]
    from iso import Disc
    disc = Disc(cue.with_suffix('.bin'))
    exe = next(disc.read(lba, size) for lba, size, path in disc.walk() if path.startswith('SLPS'))
    load, = struct.unpack_from('<I', exe, 0x18)
    return struct.unpack_from('<I', exe, PAD_READ - load + 0x800)[0] != PAD_ORIGINAL


def buttons(text: str, cue: Path) -> str:
    """`confirm` and `cancel` as the buttons this disc uses."""
    if 'confirm' not in text and 'cancel' not in text:
        return text
    yes, no = ('cross', 'circle') if swapped(cue) else ('circle', 'cross')
    return text.replace('confirm', yes).replace('cancel', no)


def expand(words: list[str]) -> list[str]:
    out = []
    for w in words:
        if w in ROUTES:
            out += [p for p in ROUTES[w][0].split(',') if p]
        elif all(b in BUTTONS for b in w.split('+')) or re.fullmatch(r'[0-9A-Fa-f]{6,8}=(0x)?[0-9A-Fa-f]+', w):
            out.append(w)
        else:
            raise SystemExit(f'{w!r} is neither a route (--list), a button nor ADDR=VAL')
    return out


def newest_disc() -> Path:
    built = sorted((REPO / 'build').glob('*.cue'), key=lambda p: p.stat().st_mtime)
    return built[-1] if built else DISC


def sheet(run: Path, cols: int = 4) -> Path:
    shots = sorted(run.glob('u*.ppm'), key=lambda p: int(p.stem[1:]))
    w, h = 320, 240
    img = Image.new('RGB', (w * cols, h * max(1, (len(shots) + cols - 1) // cols)))
    for i, p in enumerate(shots):
        im = Image.open(p)
        im.save(p.with_suffix('.png'))
        p.unlink()
        img.paste(im.resize((w, h), Image.NEAREST), ((i % cols) * w, (i // cols) * h))
    img.save(run / 'sheet.png')
    return run / 'sheet.png'


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('words', nargs='*')
    ap.add_argument('--base', default='title', help='state in reference/emu/states/ (default title; boot = power-on)')
    ap.add_argument('--every', type=int, default=30, help='frames between presses (default 30)')
    ap.add_argument('--hold', type=int, default=4, help='frames each press is held (default 4)')
    ap.add_argument('--wait', type=int, default=10, help='frames before the first press (default 10; boot needs ~3600)')
    ap.add_argument('--tail', type=int, default=3, help='empty slots after the last press (default 3)')
    ap.add_argument('--frames', type=int, default=0, help='run this many frames in all (overrides --tail)')
    ap.add_argument('--shot', type=int, default=0, help='also shoot every N frames')
    ap.add_argument('--disc', default='', help='cue sheet or a DISCS key (default: newest build/*.cue, else the original disc)')
    ap.add_argument('--jp', action='store_true', help='play the original disc even if a build exists')
    ap.add_argument('--save', default='', metavar='NAME', help='write reference/emu/states/NAME.sstate at the end')
    ap.add_argument('--set', default='', metavar='ADDR=VAL,...', help='write RAM once after the state loads '
                    '(hex address, decimal or 0x value, :b/:h/:w for 8/16/32 bits, default 16)')
    ap.add_argument('--poke', default='', metavar='ADDR=VAL,...', help='write RAM every frame')
    ap.add_argument('--late', default='', metavar='FRAME:ADDR=VAL,...', help='--poke that starts at that frame (--battle: the enemy falls at 2000)')
    ap.add_argument('--reg', default='', metavar='PC:REG=VAL,...', help='set a CPU register whenever PC runs')
    ap.add_argument('--cheat', default='', metavar='NAME,...', help='preset --set values: ' + (', '.join(CHEATS) or 'none yet'))
    ap.add_argument('--watch', default='', metavar='ADDR:LEN', help='log each PC writing that RAM range (writes.log)')
    ap.add_argument('--exec', default='', metavar='PC,...', help='log each hit of these instructions (exec.log)')
    ap.add_argument('--vram', action='store_true', help='write vram.bin and vram.png at the end')
    ap.add_argument('--vram-every', action='store_true', help='write vram_NNNN.bin every frame (large)')
    ap.add_argument('--rwatch', default='', metavar='ADDR:LEN', help='log each PC reading that range (reads.log)')
    ap.add_argument('--dump', action='store_true', help='write ram.bin at the end')
    ap.add_argument('--auto', default='', metavar='BUTTON[/BUTTON..]:N', help='after the presses, press the next BUTTON every N frames')
    ap.add_argument('--idle', type=int, default=0, help='with --auto: stop after this many frames without new text')
    ap.add_argument('--card', default='', help='memory card file (.mcd; made if missing). Without it every run of every project shares one card')
    ap.add_argument('--name', default='', help='run directory name (default: from the words)')
    ap.add_argument('--textlog', action='store_true', help='log every string drawn to text.tsv (textlog.py) and every screen with positions to scenes.tsv (rooms.py)')
    ap.add_argument('--stop', default='', metavar='PC', help='stop when this instruction runs (needs the interpreter)')
    which = ap.add_mutually_exclusive_group()
    which.add_argument('--event', default='', metavar='ID', help='play one event: 162, 0xA2 or I02:34')
    which.add_argument('--battle', type=int, choices=range(9), help='fight one battle (Disc 2)')
    which.add_argument('--ending', type=int, choices=range(18), help='show one ending roll')
    which.add_argument('--page', choices=PAGES, help='open one page of the system menu')
    ap.add_argument('--list', action='store_true')
    a = ap.parse_args()
    if a.list:
        for name, (seq, ok, what) in ROUTES.items():
            print(f"{name:16s} {'' if ok else '?'} {seq if len(seq) < 40 else seq[:37] + '...':40s} {what}")
        for name, (sets, what) in CHEATS.items():
            print(f'--cheat {name:12s} {what}')
        return
    if a.event or a.battle is not None or a.ending is not None or a.page:
        forced(a)
    presses = expand(a.words)
    sets, regs = [a.set] if a.set else [], [a.reg] if a.reg else []
    pokes = [a.poke] if a.poke else []
    for c in filter(None, a.cheat.split(',')):
        if c not in CHEATS:
            raise SystemExit(f'unknown --cheat {c} (known: {", ".join(CHEATS) or "none"})')
        pokes.append(CHEATS[c][0])  # every frame: a one-off write is lost to init code or a state load
    state = ''
    if a.base != 'boot':
        state = STATES / f'{a.base}.sstate'
        if not state.exists():
            raise SystemExit(f'no {state.relative_to(REPO)} (make it with --save, or --base boot)')
    disc = Path(DISCS.get(a.disc, a.disc)) if a.disc else DISC if a.jp else newest_disc()
    presses, a.auto = [buttons(p, disc) for p in presses], buttons(a.auto, disc)
    name = a.name or ('_'.join([a.base] + a.words + [x for x in (a.cheat,) if x]) or 'run')[:64]
    run = OUT / re.sub(r'[^\w.=-]', '_', name)
    shutil.rmtree(run, ignore_errors=True)
    run.mkdir(parents=True)
    STATES.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, 'PM_OUT': str(run), 'PM_STATE': str(state), 'PM_SEQ': ','.join(presses),
           'PM_EVERY': str(a.every), 'PM_HOLD': str(a.hold), 'PM_WAIT': str(a.wait), 'PM_TAIL': str(a.tail),
           'PM_SET': ','.join(filter(None, sets)), 'PM_POKE': ','.join(pokes), 'PM_REG': ','.join(filter(None, regs)),
           'PM_SHOT': str(a.shot), 'PM_WATCH': a.watch, 'PM_EXEC': a.exec, 'PM_RWATCH': a.rwatch,
           'PM_DUMP': '1' if a.dump else '', 'PM_VRAM': '1' if a.vram else '',
           'PM_VRAM_EVERY': '1' if a.vram_every else ''}
    env['PM_TEXT'] = env['PM_SCENES'] = '1' if a.textlog else ''
    env['PM_STOP'], env['PM_LATE'] = a.stop, a.late
    env['PM_CARD'] = str(Path(a.card).resolve()) if a.card else ''
    env.update(PM_AUTO=a.auto, PM_IDLE=str(a.idle) if a.idle else '')
    if a.frames:
        env['PM_FRAMES'] = str(a.frames)
    if a.save:
        env.update(PM_SAVE_AT='end', PM_SAVE_TO=str(STATES / f'{a.save}.sstate'))
    frames = a.frames or a.wait + a.every * (len(presses) + a.tail)
    busy = max(1.0, os.getloadavg()[0] / (os.cpu_count() or 1))  # other sessions' emulators slow this one down
    env['PM_TIMEOUT'] = str(int((60 + frames // 40) * min(busy * 1.5, 6)))  # ~real time (60 fps) plus start-up
    if a.textlog or a.stop or a.reg or a.exec or a.watch or a.rwatch or regs != [] and any(regs):
        env['PM_DEBUG'] = '1'  # breakpoints need the debugger and the interpreter
    r = subprocess.run([str(HERE / 'redux.sh'), str(disc)], env=env)
    log = (run / 'log.txt').read_text() if (run / 'log.txt').exists() else ''
    out = sheet(run)
    if (run / 'vram.bin').exists():
        raw = (run / 'vram.bin').read_bytes()
        px = bytearray()
        for i in range(0, len(raw), 2):
            v = raw[i] | raw[i + 1] << 8
            px += bytes(((v & 31) << 3, (v >> 5 & 31) << 3, (v >> 10 & 31) << 3))
        Image.frombytes('RGB', (1024, len(raw) // 2048), bytes(px)).save(run / 'vram.png')
    print(log.strip() or f'no log (exit {r.returncode}; see {run}/stdout.txt)')
    print(f'{" ".join(presses) or "(no presses)"}\n-> {out.relative_to(REPO)}')
    if a.save and (STATES / f'{a.save}.sstate').exists():
        print(f'state -> {(STATES / f"{a.save}.sstate").relative_to(REPO)}')
    sys.exit(0 if 'OK ' in log else 1)


if __name__ == '__main__':
    main()
