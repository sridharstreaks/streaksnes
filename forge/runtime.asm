; Original mapper 0 room engine.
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
room = $05
mode = $06
player = $07
cores = $08
cooldown = $09
candidate = $0a
row = $0b
part = $0c
map_index = $0d
column = $0e
tile = $0f
sprite_index = $10
sprite_y = $11
sprite_x = $12
anim = $13
sprite_type = $14
sprite_style = $15
room_map = $0300
oam = $0200

reset:
    sei
    cld
    ldx #$ff
    txs
    inx
    stx ppu_ctrl
    stx ppu_mask
    stx $4010
    stx apu_status
    lda #$40
    sta $4017
    bit ppu_status
    jsr wait_vblank
    txa
clear_ram:
    sta $0000,x
    sta $0100,x
    sta $0200,x
    sta $0300,x
    sta $0400,x
    sta $0500,x
    sta $0600,x
    sta $0700,x
    inx
    bne clear_ram
    jsr wait_vblank
    lda #1
    sta apu_status
    jsr draw_card
main:
    lda frame
    beq main
    lda #0
    sta frame
    inc anim
    jsr read_pad
    lda mode
    cmp #1
    beq play
    lda last_pad
    and #$10
    bne main
    lda pad
    and #$10
    beq main
    lda #0
    sta room
    jsr load_room
    jmp main
play:
    jsr movement
    lda mode
    cmp #1
    bne main
    jsr draw_sprites
    jmp main

nmi:
    pha
    lda #0
    sta oam_addr
    lda #2
    sta oam_dma
    lda #1
    sta frame
    pla
irq:
    rti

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

movement:
    lda pad
    and #$0f
    bne directional
    sta cooldown
    rts
directional:
    lda cooldown
    beq take_step
    dec cooldown
    rts
take_step:
    lda #7
    sta cooldown
    lda pad
    and #1
    beq test_left
    lda player
    clc
    adc #1
    jmp enter_cell
test_left:
    lda pad
    and #2
    beq test_down
    lda player
    sec
    sbc #1
    jmp enter_cell
test_down:
    lda pad
    and #4
    beq go_up
    lda player
    clc
    adc #12
    jmp enter_cell
go_up:
    lda player
    sec
    sbc #12
enter_cell:
    tay
    sta candidate
    lda room_map,y
    cmp #5
    beq move_done
    cmp #13
    beq damaged
    lda candidate
    sta player
    lda room_map,y
    cmp #21
    beq collect
    cmp #9
    bne move_done
    lda cores
    bne move_done
    lda #$72
    jsr play_sound
    inc room
    lda room
    cmp #room_count
    beq finish_game
    jsr load_room
    rts
finish_game:
    lda #2
    sta mode
    jsr draw_card
move_done:
    rts
damaged:
    lda #$fd
    jsr play_sound
    jsr load_room
    rts
collect:
    lda #1
    sta room_map,y
    dec cores
    lda #$40
    jsr play_sound
    rts

play_sound:
    sta pulse_period
    lda #$83
    sta pulse_envelope
    lda #$08
    sta pulse_length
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
    ldy #4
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

; X selects the background palette group. Every hardware subpalette
; gets the same colors within its group for a predictable zeroed attribute table.
palette:
    lda #$3f
    sta ppu_addr
    lda #0
    sta ppu_addr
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

draw_card:
    jsr begin_screen
    ldx #0
    jsr palette
    lda #$20
    ldx #$c0
    jsr text_address
    lda #<card_line
    ldx #>card_line
    jsr text_line
    lda #$21
    ldx #$60
    jsr text_address
    lda #<title_line
    ldx #>title_line
    jsr text_line
    lda #$22
    ldx #$00
    jsr text_address
    lda mode
    beq card_mission
    lda #<cleared_line
    ldx #>cleared_line
    jmp card_copy
card_mission:
    lda #<mission_line
    ldx #>mission_line
card_copy:
    jsr text_line
    lda #$22
    ldx #$a0
    jsr text_address
    lda #<start_line
    ldx #>start_line
    jsr text_line
    jmp show_screen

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

load_room:
    lda #1
    sta mode
    jsr begin_screen
    ldy room
    ldx room_theme,y
    jsr palette
    lda #$20
    ldx #$40
    jsr text_address
    ldy room
    lda name_lo,y
    pha
    lda name_hi,y
    tax
    pla
    jsr text_line
    lda #$23
    ldx #$40
    jsr text_address
    lda #<controls_line
    ldx #>controls_line
    jsr text_line

    ldy room
    lda maps_lo,y
    sta pointer
    lda maps_hi,y
    sta pointer_hi
    lda room_spawn,y
    sta player
    lda room_cores,y
    sta cores
    lda #8
    sta cooldown
    lda #0
    sta row
    tay
copy_map:
    lda (pointer),y
    sta room_map,y
    iny
    cpy #120
    bne copy_map
room_rows:
    lda #0
    sta part
    jsr draw_map_row
    lda #2
    sta part
    jsr draw_map_row
    inc row
    lda row
    cmp #10
    bne room_rows
    jsr draw_sprites
    jmp show_screen

draw_map_row:
    ldx row
    lda row_ppu_hi,x
    sta ppu_addr
    lda part
    beq first_half
    lda row_ppu_lo,x
    clc
    adc #32
    jmp row_address
first_half:
    lda row_ppu_lo,x
row_address:
    sta ppu_addr
    lda row_begin,x
    tay
    lda #12
    sta column
map_loop:
    lda room_map,y
    cmp #21
    bne map_background
    lda #1
map_background:
    clc
    adc part
    sta ppu_data
    clc
    adc #1
    sta ppu_data
    iny
    dec column
    bne map_loop
    rts

draw_sprites:
    lda #0
    sta sprite_index
    sta sprite_style
    lda #17
    sta sprite_type
    ldy player
    jsr cell_sprite

    lda #1
    sta sprite_style
    lda anim
    and #$10
    beq core_glow
    lda #1
core_glow:
    clc
    adc #21
    sta sprite_type
    ldy #0
put_cores:
    lda room_map,y
    cmp #21
    bne next_core
    jsr cell_sprite
next_core:
    iny
    cpy #120
    bne put_cores

    lda #3
    sta sprite_style
    lda #207
    sta sprite_y
    lda #212
    sta sprite_x
    lda cores
    cmp #10
    bcc single_digit
    lda #digit_one
    sta sprite_type
    jsr emit_sprite
    lda #220
    sta sprite_x
    lda cores
    sec
    sbc #10
    jmp have_digit
single_digit:
    lda cores
have_digit:
    clc
    adc #digit_zero
    sta sprite_type
    jsr emit_sprite
    lda #$f0
clear_sprites:
    sta oam,x
    inx
    inx
    inx
    inx
    bne clear_sprites
    rts

cell_sprite:
    lda cell_y,y
    sta sprite_y
    lda cell_x,y
    sta sprite_x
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

sprite_palette:
    .byte $0f,$11,$2c,$30,$0f,$17,$28,$38,$0f,$05,$16,$36,$0f,$01,$10,$30
