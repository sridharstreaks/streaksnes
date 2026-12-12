; Shared NES runtime: hardware registers, text, sprites and music.
ppu_ctrl = $2000
ppu_mask = $2001
ppu_status = $2002
oam_addr = $2003
ppu_scroll = $2005
ppu_addr = $2006
ppu_data = $2007
oam_dma = $4014
pad_port = $4016
pulse_envelope = $4000
pulse_period = $4002
pulse_length = $4003
apu_status = $4015

pointer = $00
pointer_hi = $01
frame = $02
pad = $03
last_pad = $04
mode = $06
sprite_index = $10
sprite_y = $11
sprite_x = $12
anim = $13
sprite_type = $14
sprite_style = $15
music_ptr = $16
music_ptr_hi = $17
music_wait = $18
music_mute = $19
music_bass = $1a
music_start = $29
music_start_hi = $2a
oam = $0200

wait_vblank:
    bit ppu_status
    bpl wait_vblank
    rts

read_pad:
    lda pad
    sta last_pad
    lda #1
    sta pad_port
    lsr
    sta pad_port
    sta pad
    ldx #8
pad_loop:
    lda pad_port
    lsr
    rol pad
    dex
    bne pad_loop
    rts

play_sound:
    sta pulse_period
    lda #$83
    sta pulse_envelope
    lda #$08
    sta pulse_length
    lda #30
    sta music_mute
    rts

; Two-channel music: pulse melody and triangle bass. Each song entry is
; melody note, bass note ($fe rests) and duration in frames; $ff loops.
init_music:
    lda #$bf
    sta pulse_envelope
    lda #$08
    sta $4001
    lda #$ff
    sta $4008
    ldx #0
start_music:
    lda song_lo,x
    sta music_ptr
    sta music_start
    lda song_hi,x
    sta music_ptr_hi
    sta music_start_hi
    lda #1
    sta music_wait
    rts

tick_music:
    lda music_mute
    beq music_tick
    dec music_mute
    rts
music_tick:
    dec music_wait
    bne music_done
    ldy #0
music_read:
    lda (music_ptr),y
    cmp #$ff
    bne music_entry
    lda music_start
    sta music_ptr
    lda music_start_hi
    sta music_ptr_hi
    jmp music_read
music_entry:
    tax
    iny
    lda (music_ptr),y
    sta music_bass
    iny
    lda (music_ptr),y
    sta music_wait
    iny
    tya
    clc
    adc music_ptr
    sta music_ptr
    bcc music_pulse
    inc music_ptr_hi
music_pulse:
    lda #$bf
    sta pulse_envelope
    lda period_lo,x
    sta pulse_period
    lda period_hi,x
    sta pulse_length
    ldx music_bass
    cpx #$fe
    beq music_done
    lda #$ff
    sta $4008
    lda bass_lo,x
    sta $400a
    lda bass_hi,x
    sta $400b
music_done:
    rts

begin_screen:
    lda #0
    sta ppu_ctrl
    sta ppu_mask
    ldx #0
    lda #$f0
hide_oam:
    sta oam,x
    inx
    inx
    inx
    inx
    bne hide_oam
    bit ppu_status
    lda #$20
    sta ppu_addr
    lda #0
    sta ppu_addr
    ldy #8
clear_nt_page:
    ldx #0
clear_nt:
    sta ppu_data
    inx
    bne clear_nt
    dey
    bne clear_nt_page
    rts

show_screen:
    jsr wait_vblank
    lda #0
    sta ppu_scroll
    sta ppu_scroll
    sta oam_addr
    lda #2
    sta oam_dma
    lda #0
    sta frame
    lda #$1e
    sta ppu_mask
    lda #$80
    sta ppu_ctrl
    rts

; X selects the theme. Each theme has four background subpalettes and the
; attribute table picks one per 16 x 16 cell.
palette:
    lda #$3f
    sta ppu_addr
    lda #0
    sta ppu_addr
    txa
    asl a
    asl a
    tax
    ldy #4
write_bg:
    lda #$0f
    sta ppu_data
    lda palette_a,x
    sta ppu_data
    lda palette_b,x
    sta ppu_data
    lda palette_c,x
    sta ppu_data
    inx
    dey
    bne write_bg
    ldx #0
write_sp:
    lda sprite_palette,x
    sta ppu_data
    inx
    cpx #16
    bne write_sp
    rts

text_address:
    sta ppu_addr
    stx ppu_addr
    rts
text_line:
    sta pointer
    stx pointer_hi
    ldy #0
text_loop:
    lda (pointer),y
    sta ppu_data
    iny
    cpy #32
    bne text_loop
    rts

emit_sprite:
    ldx sprite_index
    lda sprite_y
    sta oam,x
    inx
    lda sprite_type
    sta oam,x
    inx
    lda sprite_style
    sta oam,x
    inx
    lda sprite_x
    sta oam,x
    inx
    stx sprite_index
    rts

finish_sprites:
    lda #$f0
clear_sprites:
    sta oam,x
    inx
    inx
    inx
    inx
    bne clear_sprites
    rts

sprite_palette:
    .byte $0f,$11,$2c,$30,$0f,$17,$28,$38,$0f,$05,$16,$36,$0f,$01,$10,$30

; 36 notes from C3 to B5. Index 0 is C3.
period_lo:
    .byte $56,$26,$f9,$ce,$a6,$80,$5c,$3a,$1a,$fb,$df,$c4,$ab,$93,$7c,$67,$52,$3f
    .byte $2d,$1c,$0c,$fd,$ef,$e1,$d5,$c9,$bd,$b3,$a9,$9f,$96,$8e,$86,$7e,$77,$70
period_hi:
    .byte $03,$03,$02,$02,$02,$02,$02,$02,$02,$01,$01,$01,$01,$01,$01,$01,$01,$01
    .byte $01,$01,$01,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
bass_lo:
    .byte $ab,$93,$7c,$67,$52,$3f,$2d,$1c,$0c,$fd,$ef,$e1,$d5,$c9,$bd,$b3,$a9,$9f
    .byte $96,$8e,$86,$7e,$77,$70,$6a,$64,$5e,$59,$54,$4f,$4b,$46,$42,$3f,$3b,$38
bass_hi:
    .byte $01,$01,$01,$01,$01,$01,$01,$01,$01,$00,$00,$00,$00,$00,$00,$00,$00,$00
    .byte $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00

song_lo:
    .byte <song_tidal, <song_foundry, <song_canopy, <song_lunar
song_hi:
    .byte >song_tidal, >song_foundry, >song_canopy, >song_lunar

song_tidal:
    .byte 21,$09,14
    .byte 24,$09,14
    .byte 28,$09,14
    .byte 24,$09,14
    .byte 26,$02,14
    .byte 23,$07,14
    .byte 21,$09,28
    .byte $ff
song_foundry:
    .byte 16,$04,10
    .byte 16,$04,10
    .byte 19,$07,10
    .byte 16,$04,10
    .byte 14,$02,10
    .byte 12,$04,10
    .byte 14,$02,20
    .byte $ff
song_canopy:
    .byte 24,$05,12
    .byte 26,$07,12
    .byte 28,$09,12
    .byte 31,$07,12
    .byte 29,$05,24
    .byte $ff
song_lunar:
    .byte 13,$01,20
    .byte 15,$03,20
    .byte 18,$06,20
    .byte 13,$01,30
    .byte $ff
