; An independent text scene. The host redraws and restores PPU state on return.
entry:
    sei
    lda #screen_control
    sta $2000
    lda #0
    sta $2001
    lda pointer
    pha
    lda pointer+1
    pha
    lda page_index
    pha
    lda #0
    sta page_index
    jsr vblank
    bit $2002
    lda #$20
    sta $2006
    lda #0
    sta $2006
    ldx #4
    ldy #0
    lda #blank
clear_screen:
    sta $2007
    iny
    bne clear_screen
    dex
    bne clear_screen
    lda #$23
    sta $2006
    lda #$c0
    sta $2006
    lda #0
    ldx #64
clear_attributes:
    sta $2007
    dex
    bne clear_attributes
    lda #$3f
    sta $2006
    lda #0
    sta $2006
    ldx #0
palette_loop:
    lda palette,x
    sta $2007
    inx
    cpx #4
    bne palette_loop
    jsr draw_page
    lda #8
    sta $2001
wait_release:
    jsr vblank
    jsr controller
    and #$c0
    bne wait_release
wait_button:
    jsr vblank
    jsr controller
    and #$c0
    beq wait_button
    ldx page_index
    cpx #last_page
    beq choose
    and #$80
    beq wait_release
    inc page_index
    jsr draw_page
    jmp wait_release
choose:
    and #$80
    beq choose_b
    lda #result_a
    jmp finish
choose_b:
    lda #result_b
finish:
    sta stage_result
    pla
    sta page_index
    pla
    sta pointer+1
    pla
    sta pointer
    lda #0
    sta $2001
    rts

draw_page:
    ldx page_index
    lda page_lo,x
    sta pointer
    lda page_hi,x
    sta pointer+1
    jsr vblank
    bit $2002
    lda #$21
    sta $2006
    lda #$80
    sta $2006
    ldy #0
page_write:
    lda (pointer),y
    sta $2007
    iny
    cpy #128
    bne page_write
    lda #0
    sta $2005
    sta $2005
    rts

vblank:
    bit $2002
    bpl vblank
    rts

controller:
    lda #1
    sta $4016
    lsr
    sta $4016
    ldx #8
button_loop:
    pha
    lda $4016
    lsr
    pla
    rol
    dex
    bne button_loop
    rts
