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
player_col = $1b
player_row = $1c
next_col = $1d
next_row = $1e
camera = $1f
camera_px = $20
pending_col = $21
draw_lo = $22
draw_hi = $23
draw_tile = $24
draw_col = $25
enemy_count = $26
t_col = $27
attr_rows = $28
music_start = $29
music_start_hi = $2a
camera_y = $2b
camera_px_y = $2c
pending_row = $2d
attr_left = $2e
enemy_pos = $0400
enemy_dir = $0408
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
    lda #$05
    sta apu_status
    jsr init_music
    jsr draw_card
main:
    lda frame
    beq main
    lda #0
    sta frame
    inc anim
    jsr read_pad
    jsr tick_music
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
    jsr tick_enemies
    jmp main

nmi:
    pha
    txa
    pha
    tya
    pha
    lda #0
    sta oam_addr
    lda #2
    sta oam_dma
    lda pending_col
    cmp #$ff
    beq nmi_row
    ldx pending_col
    jsr draw_column
    lda #$ff
    sta pending_col
nmi_row:
    lda pending_row
    cmp #$ff
    beq nmi_scroll
    ldx pending_row
    jsr draw_row
    lda #$ff
    sta pending_row
nmi_scroll:
    lda camera_px
    sta ppu_scroll
    lda camera_px_y
    sta ppu_scroll
    lda #1
    sta frame
    pla
    tay
    pla
    tax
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
    lda player_col
    sta next_col
    lda player_row
    sta next_row
    lda pad
    and #1
    beq test_left
    inc next_col
    jmp enter_cell
test_left:
    lda pad
    and #2
    beq test_down
    dec next_col
    jmp enter_cell
test_down:
    lda pad
    and #4
    beq go_up
    inc next_row
    jmp enter_cell
go_up:
    dec next_row
enter_cell:
    ldx next_row
    lda row_base,x
    clc
    adc next_col
    tay
    sta candidate
    lda room_map,y
    cmp #5
    beq move_done
    cmp #13
    beq damaged
    lda next_col
    sta player_col
    lda next_row
    sta player_row
    lda candidate
    sta player
    jsr follow_camera
    jsr check_enemy_hit
    bcs damaged
    ldy candidate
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

; Patrolling enemies live in enemy_pos/enemy_dir parallel arrays.
check_enemy_hit:
    ldy #0
enemy_check_loop:
    cpy enemy_count
    bcs enemy_check_clear
    lda enemy_pos,y
    cmp player
    beq enemy_check_hit
    iny
    jmp enemy_check_loop
enemy_check_hit:
    sec
    rts
enemy_check_clear:
    clc
    rts

tick_enemies:
    lda anim
    and #7
    bne enemy_done
    ldy #0
enemy_loop:
    cpy enemy_count
    bcs enemy_done
    lda enemy_pos,y
    clc
    adc enemy_dir,y
    sta candidate
    tax
    lda room_map,x
    cmp #5
    bne enemy_move
    lda #0
    sec
    sbc enemy_dir,y
    sta enemy_dir,y
    clc
    lda enemy_pos,y
    adc enemy_dir,y
    sta candidate
    tax
    lda room_map,x
    cmp #5
    beq enemy_next
enemy_move:
    lda candidate
    sta enemy_pos,y
    cmp player
    beq enemy_hit
enemy_next:
    iny
    jmp enemy_loop
enemy_hit:
    jsr damaged
enemy_done:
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

draw_card:
    jsr begin_screen
    lda #0
    sta camera
    sta camera_px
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
    lda #$ff
    sta pending_col
    sta pending_row
    jsr begin_screen
    ldy room
    ldx room_theme,y
    jsr palette
    ldy room
    ldx room_theme,y
    jsr start_music
    lda #room_width
    cmp #12
    bne room_ready
    lda #room_height
    cmp #10
    bne room_ready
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
room_ready:
    ldy room
    lda maps_lo,y
    sta pointer
    lda maps_hi,y
    sta pointer_hi
    lda room_spawn,y
    sta player
    lda spawn_col,y
    sta player_col
    lda spawn_row,y
    sta player_row
    lda room_cores,y
    sta cores
    lda #8
    sta cooldown
    ldy #0
copy_map:
    lda (pointer),y
    sta room_map,y
    iny
    cpy #room_cells
    bne copy_map

    ldy #0
    ldx #0
enemy_scan:
    lda room_map,x
    cmp #25
    bne enemy_scan_next
    lda #1
    sta room_map,x
    txa
    sta enemy_pos,y
    lda #1
    sta enemy_dir,y
    iny
enemy_scan_next:
    inx
    cpx #room_cells
    bne enemy_scan
    sty enemy_count

    ldy room
    lda spawn_col,y
    sec
    sbc #8
    bcs camera_ready
    lda #0
camera_ready:
    cmp #camera_limit+1
    bcc camera_set
    lda #camera_limit
camera_set:
    sta camera
    asl a
    asl a
    asl a
    asl a
    sta camera_px

    ldy room
    lda spawn_row,y
    sec
    sbc #8
    bcs camera_y_ready
    lda #0
camera_y_ready:
    cmp #camera_limit_y+1
    bcc camera_y_set
    lda #camera_limit_y
camera_y_set:
    sta camera_y
    asl a
    asl a
    asl a
    asl a
    sta camera_px_y

    lda #room_height
    cmp #10
    bne window_rows
window_columns:
    ldx camera
    lda #16
    sta row
window_loop:
    cpx #room_width
    bcs window_done
    stx next_col
    jsr draw_column
    ldx next_col
    inx
    dec row
    bne window_loop
    jmp window_done
window_rows:
    ldx camera_y
    lda #15
    sta row
window_row_loop:
    cpx #room_height
    bcs window_done
    stx next_row
    jsr draw_row
    ldx next_row
    inx
    dec row
    bne window_row_loop
window_done:
    jsr draw_sprites
    jmp show_screen

; Draw one 16-pixel cell column of the playfield into the nametable window.
; X is the room column. Columns left of the camera are never requested.
draw_column:
    stx draw_col
    txa
    sec
    sbc camera
    asl a
    clc
    adc #4
    sta t_col
    cmp #32
    bcs column_nt2
    clc
    adc #128
    ldx #$20
    jmp column_base
column_nt2:
    sec
    sbc #32
    clc
    adc #128
    ldx #$24
column_base:
    sta draw_lo
    stx draw_hi
    ldy draw_col
    ldx #0
column_loop:
    lda draw_hi
    sta ppu_addr
    lda draw_lo
    sta ppu_addr
    lda room_map,y
    cmp #21
    bne column_tile
    lda #1
column_tile:
    sta draw_tile
    sta ppu_data
    clc
    adc #1
    sta ppu_data
    lda draw_hi
    sta ppu_addr
    lda draw_lo
    clc
    adc #32
    sta ppu_addr
    lda draw_tile
    clc
    adc #2
    sta ppu_data
    clc
    adc #1
    sta ppu_data
    lda draw_lo
    clc
    adc #64
    sta draw_lo
    lda draw_hi
    adc #0
    sta draw_hi
    tya
    clc
    adc #room_width
    tay
    inx
    cpx #10
    bne column_loop
    jmp draw_attribute

; Rebuild the attribute byte that covers this column's cell pair. Each byte
; holds four 2-bit subpalette entries for the four cells it spans.
draw_attribute:
    lda t_col
    cmp #32
    bcs attribute_nt2
    lda #$23
    jmp attribute_hi
attribute_nt2:
    lda #$27
attribute_hi:
    sta draw_hi
    lda t_col
    lsr a
    lsr a
    and #7
    clc
    adc #$c8
    sta draw_lo
    lda t_col
    lsr a
    and #1
    sta attr_rows
    lda draw_col
    sec
    sbc attr_rows
    tay
    lda #5
    sta attr_rows
attribute_loop:
    lda room_map,y
    tax
    lda cell_color,x
    sta draw_tile
    iny
    lda room_map,y
    tax
    lda cell_color,x
    asl a
    asl a
    ora draw_tile
    sta draw_tile
    tya
    clc
    adc #room_width-1
    tay
    lda room_map,y
    tax
    lda cell_color,x
    asl a
    asl a
    asl a
    asl a
    ora draw_tile
    sta draw_tile
    iny
    lda room_map,y
    tax
    lda cell_color,x
    asl a
    asl a
    asl a
    asl a
    asl a
    asl a
    ora draw_tile
    sta draw_tile
    lda draw_hi
    sta ppu_addr
    lda draw_lo
    sta ppu_addr
    lda draw_tile
    sta ppu_data
    lda draw_lo
    clc
    adc #8
    sta draw_lo
    tya
    clc
    adc #room_width-1
    tay
    dec attr_rows
    bne attribute_loop
    rts

; Draw one 16-pixel cell row of the playfield. X is the room row.
draw_row:
    stx draw_col
    txa
    sec
    sbc camera_y
    asl a
    clc
    adc #4
    sta t_col
    cmp #30
    bcs row_second
    lda #$20
    sta attr_rows
    lda t_col
    jmp row_shift
row_second:
    lda #$28
    sta attr_rows
    lda t_col
    sec
    sbc #30
row_shift:
    sta draw_lo
    lda #0
    sta draw_hi
    asl draw_lo
    rol draw_hi
    asl draw_lo
    rol draw_hi
    asl draw_lo
    rol draw_hi
    asl draw_lo
    rol draw_hi
    asl draw_lo
    rol draw_hi
    lda draw_lo
    clc
    adc #4
    sta draw_lo
    lda draw_hi
    adc #0
    clc
    adc attr_rows
    sta draw_hi
    ldy draw_col
    lda row_base,y
    tay
    ldx #0
row_cells:
    lda draw_hi
    sta ppu_addr
    lda draw_lo
    sta ppu_addr
    lda room_map,y
    cmp #21
    bne row_tile
    lda #1
row_tile:
    sta draw_tile
    sta ppu_data
    clc
    adc #1
    sta ppu_data
    lda draw_hi
    sta ppu_addr
    lda draw_lo
    clc
    adc #32
    sta ppu_addr
    lda draw_tile
    clc
    adc #2
    sta ppu_data
    clc
    adc #1
    sta ppu_data
    lda draw_lo
    clc
    adc #2
    sta draw_lo
    iny
    inx
    cpx #room_width
    bne row_cells
    jmp draw_row_attribute

; Write the attribute bytes for this row's cell pair, from both cell rows.
draw_row_attribute:
    lda draw_col
    and #$fe
    sec
    sbc camera_y
    asl a
    clc
    adc #4
    sta attr_rows
    cmp #30
    bcs row_attr_nt2
    lda #$23
    jmp row_attr_hi
row_attr_nt2:
    lda attr_rows
    sec
    sbc #30
    sta attr_rows
    lda #$2b
row_attr_hi:
    sta draw_hi
    lda attr_rows
    lsr a
    lsr a
    asl a
    asl a
    asl a
    clc
    adc #$c0
    sta draw_lo
    lda draw_col
    and #$fe
    tay
    lda row_base,y
    tay
    jsr row_attr_fill
    lda attr_rows
    cmp #28
    bne row_attr_done
    lda draw_hi
    cmp #$23
    bne row_attr_first
    lda #$2b
    sta draw_hi
    lda #$c0
    sta draw_lo
    jmp row_attr_again
row_attr_first:
    lda #$23
    sta draw_hi
    lda #$f8
    sta draw_lo
row_attr_again:
    lda draw_col
    and #$fe
    tay
    lda row_base,y
    tay
    jsr row_attr_fill
row_attr_done:
    rts

row_attr_fill:
    lda #6
    sta attr_left
row_attr_loop:
    lda room_map,y
    tax
    lda cell_color,x
    sta draw_tile
    iny
    lda room_map,y
    tax
    lda cell_color,x
    asl a
    asl a
    ora draw_tile
    sta draw_tile
    tya
    clc
    adc #room_width-1
    tay
    lda room_map,y
    tax
    lda cell_color,x
    asl a
    asl a
    asl a
    asl a
    ora draw_tile
    sta draw_tile
    iny
    lda room_map,y
    tax
    lda cell_color,x
    asl a
    asl a
    asl a
    asl a
    asl a
    asl a
    ora draw_tile
    sta draw_tile
    lda draw_hi
    sta ppu_addr
    lda draw_lo
    sta ppu_addr
    lda draw_tile
    sta ppu_data
    inc draw_lo
    iny
    dec attr_left
    bne row_attr_loop
    rts

; Keep the player inside a two-cell dead zone and queue one line redraw.
follow_camera:
    lda player_col
    sec
    sbc camera
    bcc camera_left
    cmp #9
    bcs camera_right
    cmp #7
    bcc camera_left
    jmp follow_rows
camera_right:
    lda camera
    cmp #camera_limit
    bcs follow_rows
    inc camera
    lda camera
    clc
    adc #15
    sta pending_col
    jmp camera_shift
camera_left:
    lda camera
    beq follow_rows
    dec camera
    lda camera
    sta pending_col
camera_shift:
    lda camera
    asl a
    asl a
    asl a
    asl a
    sta camera_px
follow_rows:
    lda player_row
    sec
    sbc camera_y
    bcc row_up
    cmp #9
    bcs row_down
    cmp #7
    bcc row_up
    rts
row_down:
    lda camera_y
    cmp #camera_limit_y
    bcs follow_done
    inc camera_y
    lda camera_y
    clc
    adc #14
    sta pending_row
    jmp row_camera_shift
row_up:
    lda camera_y
    beq follow_done
    dec camera_y
    lda camera_y
    sta pending_row
row_camera_shift:
    lda camera_y
    asl a
    asl a
    asl a
    asl a
    sta camera_px_y
follow_done:
    rts

draw_sprites:
    lda #0
    sta sprite_index
    sta sprite_style
    lda #17
    sta sprite_type
    lda pad
    and #$0f
    beq player_frame
    lda anim
    and #$08
    beq player_frame
    lda #18
    sta sprite_type
player_frame:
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
    cpy #room_cells
    bne put_cores

    lda #2
    sta sprite_style
    lda anim
    and #$08
    beq enemy_frame
    lda #1
enemy_frame:
    clc
    adc #25
    sta sprite_type
    ldy #0
put_enemies:
    cpy enemy_count
    bcs enemies_done
    sty candidate
    lda enemy_pos,y
    tay
    jsr cell_sprite
    ldy candidate
    iny
    jmp put_enemies
enemies_done:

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
    lda cell_y_lo,y
    sec
    sbc camera_px_y
    sta sprite_y
    lda cell_y_hi,y
    sbc #0
    bne cell_hide
    lda cell_x_lo,y
    sec
    sbc camera_px
    sta sprite_x
    lda cell_x_hi,y
    sbc #0
    beq emit_sprite
cell_hide:
    lda #$f0
    sta sprite_y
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

; Tile value to background subpalette: floor 0, wall 1, exit 2, hazard 3.
cell_color:
    .byte 0,0,0,0,0,1,0,0,0,2,0,0,0,3,0,0
    .byte 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0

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
