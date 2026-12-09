; Original UxROM proof host. The reviewed call leaves IRQ and NMI disabled.
reset:
    sei
    cld
    ldx #$ff
    txs
    ldx #0
    stx $2000
    stx $2001
    stx $4010
    stx $4015
    lda #$40
    sta $4017
    stx bank_zero
    stx $0701
    stx $0702
    lda #$51
    sta $0700
    bit $2002
    jsr vblank
    jsr vblank
    bit $2002
    ldx #0
    stx $2006
    stx $2006
    lda #0
    sta $00
    lda #$81
    sta $01
chr_page:
    ldy #0
chr_byte:
    lda ($00),y
    sta $2007
    iny
    bne chr_byte
    inc $01
    lda $01
    cmp #$89
    bne chr_page
    jsr title
wait_start:
    jsr vblank
    jsr controller
    lda $03
    and #$10
    beq wait_start
call_site:
    jsr original_step
    jsr restored
done:
    jmp done
original_step:
    lda $8000
    sta $0702
    inc $0701
    rts
title:
    lda #<title_image
    sta $00
    lda #>title_image
    sta $01
    jmp draw
restored:
    lda #<restored_image
    sta $00
    lda #>restored_image
    sta $01
draw:
    lda #0
    sta $2001
    jsr frame_image
    jsr vblank
    lda #$0a
    sta $2001
    rts
bank_zero:
.byte 0
bank_extension:
.byte 2
interrupt:
    rti
