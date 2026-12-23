# Proportional English for the glyph string drawer at 0x80025F8C and the dialogue box at 0x8002BE34. Assembled by
# tools/build.py, loaded at 0x80010000. Layout (tools/build.py): code 0, letter widths 0x300, string table 0x400,
# letters 0x5000 (0x80 bytes each, the game's glyph format), cell buffers 0x8000.
# glyph:    a code with bit 15 set holds two letters, 7 bits each (bit 14 = the narrow set); compose them side by side into one 16 px cell buffer
#           and rejoin the original upload-and-draw code. One buffer per VRAM cell, so no transfer is still reading it.
# redirect: swap a string address for the longer English one listed in the table.
# buttons:  Cross confirms and Circle cancels: swap the two in the pad word.
# row:      copy one dialogue row: to a newline code (English) or 18 characters (Japanese).
        .set noreorder
        .set noat

        .org 0
glyph:
        andi    $t0, $v1, 0x8000
        beqz    $t0, 1f                 # not ours: skip, as the game does
        ori     $t0, $zero, 0xFFFE
        sltu    $t0, $v1, $t0
        bnez    $t0, 2f
        nop
1:      j       0x8002610C              # padding or newline: nothing to draw, no cell used
        nop
2:      lui     $t4, 0x8001
        srl     $t2, $v1, 7
        andi    $t2, $t2, 0x7F          # left letter
        andi    $t3, $v1, 0x7F          # right letter
        andi    $t7, $v1, 0x4000        # bit 14: the narrow set (64 letters, labels only)
        li      $t5, 0x5000             # letters
        beqz    $t7, 5f
        li      $t7, 0x300              # widths (this slot runs either way)
        li      $t5, 0x3000
        li      $t7, 0x360
5:      addu    $t0, $t4, $t2
        addu    $t0, $t0, $t7
        lbu     $t9, 0($t0)             # left width
        addu    $t0, $t4, $t3
        addu    $t0, $t0, $t7
        lbu     $t1, 0($t0)             # right width
        sll     $t2, $t2, 7
        addu    $s0, $t9, $t1           # advance
        addu    $t2, $t2, $t5
        addu    $t2, $t4, $t2
        sll     $t3, $t3, 7
        addu    $t3, $t3, $t5
        addu    $t3, $t4, $t3
        lui     $t0, 0x8009
        lhu     $t0, 0x3E38($t0)        # cell index
        ori     $t1, $t4, 0x8000
        sll     $t0, $t0, 7
        addu    $t1, $t1, $t0           # this cell's buffer
        move    $t5, $t1
        sll     $t9, $t9, 2             # bits to shift the right letter by (4 to 64)
        negu    $a1, $t9
        sltiu   $a2, $t9, 32
        li      $t6, 16
3:      lw      $t7, 0($t2)
        lw      $t8, 4($t2)
        lw      $v0, 0($t3)
        lw      $a3, 4($t3)
        beqz    $a2, 4f
        sllv    $t0, $v0, $t9           # shifts take the count modulo 32
        or      $t7, $t7, $t0
        srlv    $t0, $v0, $a1
        sllv    $a3, $a3, $t9
        or      $t0, $t0, $a3
4:      or      $t8, $t8, $t0
        sw      $t7, 0($t5)
        sw      $t8, 4($t5)
        addiu   $t2, $t2, 8
        addiu   $t3, $t3, 8
        addiu   $t6, $t6, -1
        bnez    $t6, 3b
        addiu   $t5, $t5, 8
        li      $t0, 16                 # sprite width
        sh      $t0, 0x18($sp)
        lui     $t2, 0x8012
        subu    $v1, $t1, $t2
        sra     $v1, $v1, 7             # so that the game's font + v1 * 0x80 = the buffer
        j       0x80026068
        addiu   $a0, $sp, 0x38

        .org 0x180
redirect:                               # t3 = string; leaves s1 = string to draw
        lui     $t6, 0x8002             # where to go on with it
        ori     $t6, $t6, 0x6018         # 0x80026018
find:                                   # 0x80010188, also used by `row`: leaves t3 = s1 = the string, jumps to t6
        lui     $t4, 0x8001             # entries: (old - 0x80020000) / 2 << 14 | new offset in the extension / 2
        lw      $t0, 0x400($t4)         # entry count; the entries follow, sorted
        lui     $t5, 0x8002
        subu    $t5, $t3, $t5
        srl     $t5, $t5, 1             # the key to find
        li      $t1, 0                  # low
3:      sltu    $v0, $t1, $t0
        beqz    $v0, 5f
        nop
        addu    $t2, $t1, $t0
        srl     $t2, $t2, 1             # middle
        sll     $v0, $t2, 2
        addu    $v0, $t4, $v0
        lw      $v0, 0x404($v0)
        nop
        srl     $v1, $v0, 14
        beq     $v1, $t5, 4f
        sltu    $v1, $v1, $t5
        beqz    $v1, 6f
        nop
        b       3b
        addiu   $t1, $t2, 1             # look above
6:      b       3b
        move    $t0, $t2                # look below
4:      andi    $v0, $v0, 0x3FFF
        sll     $v0, $v0, 1
        addu    $t3, $t4, $v0
5:      jr      $t6
        move    $s1, $t3

        .org 0x200
row:                                    # a0 = buffer, s1 = string (advanced); s0 = 18 if another row follows, else 0
        move    $t3, $s1                # executable strings shown in the box are copied from here, so swap them first
        lui     $t6, 0x8001
        j       0x80010188              # find
        ori     $t6, $t6, 0x0210        # back to the next line
        li      $t0, 23                 # room left in the buffer
        li      $t1, 18                 # Japanese characters left
        ori     $t3, $zero, 0xFFFE
7:      lhu     $v0, 0($s1)
        nop
        beqz    $v0, 9f
        nop
        beq     $v0, $t3, 8f
        addiu   $s1, $s1, 2
        beqz    $t0, 5f
        nop
        sh      $v0, 0($a0)
        addiu   $a0, $a0, 2
        andi    $t2, $v0, 0x8000
        bnez    $t2, 7b
        addiu   $t0, $t0, -1
        addiu   $t1, $t1, -1
        bnez    $t1, 7b
        nop
        b       8f
        nop
5:      addiu   $s1, $s1, -2            # no room: this code starts the next row
8:      sh      $zero, 0($a0)
        jr      $ra
        li      $s0, 18
9:      sh      $zero, 0($a0)
        jr      $ra
        li      $s0, 0

        .org 0x280
buttons:                                # a1 = buttons held (Circle 0x20, Cross 0x40), read at 0x80028A84, before the game keeps it
        srl     $v0, $a1, 1
        xor     $v0, $v0, $a1
        andi    $v0, $v0, 0x20          # set if exactly one of the two is held
        xor     $a1, $a1, $v0
        sll     $v0, $v0, 1
        xor     $a1, $a1, $v0
        beq     $a0, $t0, 1f            # the branch the hook replaced: same pad as last time?
        move    $a2, $a1
        j       0x80028A90
        nop
1:      j       0x80028AA0
        nop

        .org 0x2C0
month:                                  # calendar caption: s1 = month (1 to 12); draws its name at a0, a1
        lui     $t0, 0x8001
        sll     $t1, $s1, 5             # 32 bytes a name
        addu    $t1, $t1, $t0
        addiu   $a3, $t1, 0x2E80 - 32
        j       0x8002613C              # the game's string drawer; returns to the caller
        move    $a2, $zero

        .org 0x3A0
prompt:                                 # the weekly prompt's own copy of the row loop (0x80034CE0): the same, source in s2
        move    $t7, $ra
        move    $t8, $s1                # its y position
        jal     0x80010200              # row (a0 = buffer, set in the hook's delay slot)
        move    $s1, $s2
        move    $s2, $s1
        jr      $t7
        move    $s1, $t8

        .org 0x3BC
yen:                                    # status panel: put the yen sprite (0x80078AB0) just left of the number
        lui     $t0, 0x8009
        lw      $t0, 0x3F68($t0)        # money / 100; drawn right-aligned in ten 11 px places from x 320, then "00"
        lui     $a0, 0x8008             # ($a0 = the sprite, for the call this replaces)
        beqz    $t0, 2f
        li      $t1, 429                # no money: a lone "0" at 441
        li      $t1, 418
        li      $t2, 1
1:      sltu    $v0, $t0, $t2
        bnez    $v0, 2f
        sll     $v1, $t2, 1
        sll     $t2, $t2, 3
        addu    $t2, $t2, $v1
        b       1b
        addiu   $t1, $t1, -11           # one place further left for each digit
2:      addiu   $a0, $a0, -0x7550
        jr      $ra
        sh      $t1, 4($a0)             # sprite x
