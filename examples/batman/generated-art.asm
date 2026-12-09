; Select the generated background patterns only while the new area is active.
; Entry replaces STA $C0 / INY in the original room setup.
.org $f839
    bit $0100
    bpl original_background
    ora #$80
    sta $c0
    iny
    lda #$82            ; The inserted area uses the street's second background bank.
    sta $c1
    iny
    rts
original_background:
    sta $c0
    iny
    jmp $dfe7
