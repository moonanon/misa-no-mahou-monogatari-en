# Headless play

`tools/emu/drive.py` runs PCSX-Redux with no window, boots or loads a state, presses buttons, screenshots each distinct
screen, saves states and dumps RAM. Verified routes for this game: `ok`
(confirm), `title` (`d1-title`), `new_game` (confirm from title -> birthday setup); `back` is unverified.
Write `confirm` and `cancel`, not `cross` and `circle`: the English discs swap the two buttons, the others don't. One cheat
preset: `--cheat debug` (`800937C4=1`, the debug flag). `drive.py --list` and `drive.py --help` show the states and commands.

## Quick start

    /usr/bin/python3 -I tools/emu/drive.py --list
    /usr/bin/python3 -I tools/emu/drive.py --base boot --wait 1000 --frames 4200 --auto start:300 --jp --save d1-title
    /usr/bin/python3 -I tools/emu/drive.py --base d1-title new_game --jp
    /usr/bin/python3 -I tools/emu/drive.py --base d1-title --dump --jp

Output: `build/drive/<run>/sheet.png`, `uNNN.png`, `screens.tsv`, `log.txt`, `stdout.txt`; `--dump` adds `ram.bin`.
States live in `reference/emu/states/` (gitignored).

## Requirements

- PCSX-Redux AppImage at `~/.local/opt/pcsx-redux/` (override with `REDUX`).
- A PlayStation BIOS (override with `PSX_BIOS`); the default place is `reference/emu/system/scph5500.bin`.
- `/usr/bin/python3` with Pillow.

`--reg`, `--exec`, `--watch` and `--rwatch` switch to the interpreter with the debugger on, which is slower.
