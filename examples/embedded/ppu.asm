; Draw one original 32x30 tilemap and its attributes from pointer $00/$01.
; Call while rendering is disabled. Background and sprite palettes match.
frame_image:
    bit $2002
    lda #$20
    sta $2006
    lda #0
    sta $2006
upload_image:
    ldx #4
image_page:
    ldy #0
image_byte:
    lda ($00),y
    sta $2007
    iny
    bne image_byte
    inc $01
    dex
    bne image_page
    lda #$3f
    sta $2006
    lda #0
    sta $2006
    ldx #0
image_colors:
    lda scene_palette,x
    sta $2007
    inx
    cpx #32
    bne image_colors
    bit $2002
    lda #0
    sta $2000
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
    sta $03
    ldx #8
controller_bit:
    lda $4016
    lsr
    rol $03
    dex
    bne controller_bit
    rts
scene_palette:
.byte $0f,$01,$1c,$2c,$0f,$06,$16,$27,$0f,$09,$19,$29,$0f,$02,$12,$22
.byte $0f,$06,$27,$37,$0f,$02,$12,$22,$0f,$07,$17,$27,$0f,$09,$19,$29
