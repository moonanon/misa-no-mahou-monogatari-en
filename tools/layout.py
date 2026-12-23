#!/usr/bin/env python3
"""English-only layout patches: x positions in the game's draw calls that the longer English text needs moved. Each entry
names the `addiu $a0, $zero, X` it replaces and is refused if the executable holds anything else there.

    /usr/bin/python3 -I tools/layout.py [exe]      # list the moves and check them against an executable
"""

import struct
import sys
from pathlib import Path

ADDIU_A0 = 0x24040000   # addiu $a0, $zero, imm: the x argument of the draw and number routines
ADDIU_A3 = 0x24E70000   # addiu $a3, $a3, imm: the low half of a string address (after lui $a3, 0x8008)

# (RAM address of the addiu, original x, English x, what)
MOVES = [
    # Birthday screen header (code at 0x8003C060): 誕生日 at 220, the string " 月　日" at 272 around the month number
    # (276) and day number (317), 星座 at 380, the sign name at 436. English: "Birthday" is 59 px, the date is
    # "month / day" with "/" as the whole string, and the sign moves left so "Sagittarius" (74 px) stays on screen.
    (0x8003C070, 0x110, 0x136, 'birthday: "/" string'),
    (0x8003C08C, 0x114, 0x122, 'birthday: month number'),
    (0x8003C0A4, 0x13D, 0x142, 'birthday: day number'),
    (0x8003C0C8, 0x17C, 0x174, 'birthday: "Sign" label'),
    (0x8003C0FC, 0x1B4, 0x1A0, 'birthday: sign name'),
    # Birthday summary (code at 0x8003A590): label 60, string 116, month 122, day 163. "Birthday" ends at 119, so the
    # date moves right with the same spacing as above (month, +20 for "/", +12 for the day).
    (0x8003A5AC, 0x74, 0x94, 'summary: "/" string'),
    (0x8003A5C4, 0x7A, 0x80, 'summary: month number'),
    (0x8003A5D4, 0xA3, 0xA0, 'summary: day number'),
    # Confirm screen (code at 0x8003C4C4): label 270 ends at 329; string 322, month 326, day 367.
    (0x8003C4E0, 0x142, 0x168, 'confirm: "/" string'),
    (0x8003C4FC, 0x146, 0x154, 'confirm: month number'),
    (0x8003C510, 0x16F, 0x174, 'confirm: day number'),
    # Dialogue box (code at 0x8002BE34): the speaker's name with its colon, then the text column. The longest name,
    # "Fortuneteller:", is 87 px. The text's 288 px end at 436, left of the arrow (441).
    (0x8002BFD4, 0x40, 0x38, 'dialogue: speaker name'),
    (0x8002C0E0, 0x88, 0x94, 'dialogue: text column'),
    # "Misa is now 12 years old." (code at 0x80039A00): the age goes in the blanks of the string at 136.
    (0x80039B20, 0xBD, 0xEF, 'birthday: age'),
    # Battle: the arrows over and under the wider list of spells.
    (0x800403B8, 0x40, 0x50, 'battle: up arrow'),
    (0x800403E4, 0x40, 0x50, 'battle: down arrow'),
    # Status panel (code at 0x8003A750): labels at 296, their numbers at 362. "Expression" is 70 px.
    *((a, 0x128, 0x122, 'status: stat label') for a in
      (0x8003A78C, 0x8003A8C4, 0x8003A93C, 0x8003A9BC, 0x8003AAA4, 0x8003AB8C, 0x8003AC64)),
]

# The game draws 型 on its own (the third code of 血液型, 0x58e9a) after each blood letter. English prints "Blood Type"
# whole, so these draws point at the empty string at 0x58e90 (RAM 0x80078690, the NUL after 星座) instead.
EMPTY = 0x8690
MOVES_A3 = [(a, 0x869A, EMPTY, 'blood type: lone 型') for a in
            (0x8003A6C8, 0x8003C344, 0x8003C374, 0x8003C3A4, 0x8003C3EC, 0x8003C614)]


# (RAM address, original word, English word, what)
WORDS = [
    # The spell list's window is 7 tiles of 16 px wide and its red bar 6: two more each, for "White Rose Fragrance".
    (0x80040FE0, 0x24050007, 0x24050009, 'battle: list window'),
    *((a, 0x24060006, 0x24060008, 'battle: list bar') for a in (0x800404B8, 0x800404F0, 0x8004050C)),
    # 月 (month) after the calendar's heading is the same sprite as Monday's, which reads MON in English.
    (0x80038188, 0x0C00D8A0, 0, 'calendar: 月 after the month'),
]


def offset(exe: bytes, addr: int) -> int:
    """File offset of a RAM address; the load address comes from the header (the English build lowers it)."""
    return addr - struct.unpack_from('<I', exe, 0x18)[0] + 0x800


def apply(exe: bytes) -> bytes:
    out = bytearray(exe)
    for base, moves in ((ADDIU_A0, MOVES), (ADDIU_A3, MOVES_A3)):
        for addr, old, new, what in moves:
            have = struct.unpack_from('<I', out, offset(out, addr))[0]
            if have not in (base | old, base | new):
                raise SystemExit(f'layout {addr:08X} ({what}): found {have:08X}, expected {base | old:08X}')
            struct.pack_into('<I', out, offset(out, addr), base | new)
    for addr, old, new, what in WORDS:
        if struct.unpack_from('<I', out, offset(out, addr))[0] not in (old, new):
            raise SystemExit(f'layout {addr:08X} ({what}): not the expected instruction')
        struct.pack_into('<I', out, offset(out, addr), new)
    return bytes(out)


def main() -> None:
    exe = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / 'build/disc/d1/SLPS_012.74'
    data = exe.read_bytes()
    for addr, old, new, what in MOVES + MOVES_A3:
        have = struct.unpack_from('<I', data, offset(data, addr))[0] & 0xFFFF
        state = 'original' if have == old else 'moved' if have == new else f'UNEXPECTED {have:04X}'
        print(f'{addr:08X}  {state:10s} {old:#05x} -> {new:#05x}  {what}')


if __name__ == '__main__':
    main()
