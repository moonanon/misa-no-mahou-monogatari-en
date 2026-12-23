# The event name under the calendar: replaces the game's routine at 0x80038570 (up to 0x800389EC), which copies the name
# tables to the stack and centres a name by its number of characters. This one draws the strings where they are, so that
# the string drawer can swap in longer English, and centres by the pixel width tools/build.py puts in the halfword before
# each name. BIRTHDAY_W and SEP_W are the widths of the two strings at 0x8002086C, set by tools/build.py.
# a0 = year of the game, a1 = month, a2 = day.
        .set noreorder
        .set noat
event:
        addiu   $sp, $sp, -0x28
        sw      $ra, 0x24($sp)
        sw      $s0, 0x20($sp)
        sw      $s1, 0x1C($sp)
        sw      $s2, 0x18($sp)
        lui     $t0, 0x8009
        lh      $t1, 0x3EB8($t0)        # scenario: 5 has no names
        li      $t2, 5
        beq     $t1, $t2, 9f
        lui     $t3, 0x8002
        beqz    $t1, 1f
        addiu   $s0, $t3, 0x8A8         # records of year, month, day, name; -1 ends the list
        li      $t2, 4
        beq     $t1, $t2, 1f
        addiu   $s0, $t3, 0xC28
        addiu   $s0, $t3, 0x9A8
1:      lhu     $t4, 0x3CB0($t0)        # birthday: month << 8 | day
        sll     $t5, $a1, 8
        or      $t5, $t5, $a2
        andi    $t4, $t4, 0xFFF
        xor     $t4, $t4, $t5
        sltiu   $s2, $t4, 1
        li      $t6, -1
2:      lh      $t1, 0($s0)
        lh      $t2, 2($s0)
        lh      $t4, 4($s0)
        beq     $t1, $t6, 4f
        nop
        bne     $t1, $a0, 3f
        nop
        bne     $t2, $a1, 3f
        nop
        beq     $t4, $a2, 5f
        nop
3:      b       2b
        addiu   $s0, $s0, 8
4:      b       6f                      # no event today
        move    $s0, $zero
5:      lh      $t1, 6($s0)
        nop
        sll     $t1, $t1, 1
        addu    $s0, $t3, $t1
        addiu   $s0, $s0, 0x59C         # its width, then its text
6:      move    $s1, $zero              # width of the whole line
        beqz    $s0, 7f
        nop
        lhu     $s1, 0($s0)
7:      beqz    $s2, 8f
        nop
        addiu   $s1, $s1, BIRTHDAY_W
        beqz    $s0, 8f
        nop
        addiu   $s1, $s1, SEP_W
8:      beqz    $s1, 9f
        srl     $s1, $s1, 1
        li      $t0, 252                # the middle of the frame
        subu    $s1, $t0, $s1
        beqz    $s2, 10f
        nop
        move    $a0, $s1
        li      $a1, 0xC3
        lui     $a3, 0x8002
        addiu   $a3, $a3, 0x86C         # birthday
        jal     0x80026174
        move    $a2, $zero
        beqz    $s0, 9f
        addiu   $s1, $s1, BIRTHDAY_W
        move    $a0, $s1
        li      $a1, 0xC3
        lui     $a3, 0x8002
        addiu   $a3, $a3, 0x874         # the mark between the two
        jal     0x80026174
        move    $a2, $zero
        addiu   $s1, $s1, SEP_W
10:     move    $a0, $s1
        li      $a1, 0xC3
        addiu   $a3, $s0, 2
        jal     0x80026174
        move    $a2, $zero
9:      lw      $ra, 0x24($sp)
        lw      $s0, 0x20($sp)
        lw      $s1, 0x1C($sp)
        lw      $s2, 0x18($sp)
        jr      $ra
        addiu   $sp, $sp, 0x28
