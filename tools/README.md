# tools/

Scripts run by hand with `python3 -I` (stdlib only unless noted). Each file's first comment says what it does and how
to run it.

- `disc/iso.py`: list and extract files from the raw MODE2/2352 disc image (`roms/`, not included).
- `disc/sector.py`: recompute EDC/ECC for a Mode 2 Form 1 sector after its data changes.
- `text/strings.py`: find Shift-JIS, ASCII and UTF-16 runs in a file.
- `exe/disasm.py`: MIPS disassembly of the PS-X EXE by RAM address (capstone; run without `-I`).
- `emu/drive.py`: headless PCSX-Redux driver (boot, buttons, screenshots, RAM dumps, states); see `emu/README.md`.
- `emu/catalog.py`: import, name and screenshot the user's PCSX-Redux save slots.
- `emu/lrhost.py`: headless libretro host for a second emulator (SwanStation, Beetle PSX, PCSX ReARMed).
- `build.py`: builds the English discs into `build/` (`--bugfix`, `--both` for the other versions).
- `compare.py`: checks that the discs with the fixes differ from the ones without only in the fixes.
- `movie/`: the movies' English lettering (`plan.py`, `shots.py`) and subtitles (`captions.py`).
- `emu/playall.py`: plays every kind of screen, or every event, and reports text that was not translated or does not fit.
