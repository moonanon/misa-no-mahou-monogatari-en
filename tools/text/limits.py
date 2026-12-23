#!/usr/bin/python3 -I
"""Every limit the text must keep, measured from the game. tools/build.py reads this
file; a limit is never typed from a screenshot.

    /usr/bin/python3 -I tools/text/limits.py      # print the table, measured and unmeasured
"""
import json
from pathlib import Path

# Dialogue box (0x8002BE34): 3 rows at x=136, y=154/172/190; the row buffer on the stack holds 24 codes with the
# terminator; a script block is loaded at 0x800B7568 and live data starts near 0x800B9C98.
DIALOGUE = {'row_pixels': 288, 'row_codes': 23, 'rows': 3, 'block_bytes': 0x2000}

# The glyph drawer (0x80025F8C) does not wrap and draws at most 256 cells a frame (counter 0x80093E38). One pair code
# is one cell, so English usually needs fewer cells than the Japanese; a whole screen is not checked yet.
CELLS_PER_FRAME = 256
JP_CELL = 16                       # a Japanese glyph advances 16 px (the `s2 = 16` of the drawer)

# The executable extension (src/patches/pairs.s): long strings live between the redirect table and the month names.
EXT_STRING_BYTES = 0x2E80 - 0x400

# Executable strings: pixels of room each has on its screen, measured from the running game by tools/emu/rooms.py
# (playall.py --write) and kept in rooms.json: up to the window's edge, the next string or number, or the screen's edge.
# A string no run has drawn yet is judged against its own Japanese width (codes x 16 px): English wider than that is
# counted, and the count may only fall (src/text/known-problems.json).
ROOMS: dict[str, dict] = json.loads(Path(__file__).with_name('rooms.json').read_text()) \
    if Path(__file__).with_name('rooms.json').exists() else {}
EXE_ROOM: dict[str, int] = {
    # Read off the draw calls' own coordinates (window edge - 4 - x):
    'activity': 346, 'activity_birthday': 346, 'activity_new_year': 346,    # calendar strip 413 px, less "Birthday / "
    'schedule_prompts_a': 322, 'scenario_titles': 322, 'popup_stat': 322,   # dialogue window from x 136
    'birthday_zodiac': 74, 'stat_labels': 72, 'spell_names_b': 268,
    'memory_system': 322,           # one line of a message window
    'mode_cutscene_b': 89,          # up to the track number at x 271
    'money_unit': 24,               # status panel: drawn after the money; frame edge checked on screen 2026-12-21
    'character_names': 88,          # from 56 to the text column at 148, less a gap; colon included (tools/layout.py)
    'staff_credits': 432,           # from x 32 to 464, clear of the edge of the 512 px screen; checked on screen 2026-12-22
}


def room(table: str, key: str) -> int | None:
    return ROOMS[key]['room'] if key in ROOMS else EXE_ROOM.get(table)


if __name__ == '__main__':
    print('dialogue', DIALOGUE)
    print('cells per frame', CELLS_PER_FRAME, '; extension bytes for long strings', EXT_STRING_BYTES)
    for k, r in sorted(ROOMS.items()):
        print(f'{k:12} {r["room"]:4}  {r["why"]} ({r["run"]})')
