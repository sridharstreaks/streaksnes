; Side-view platformer engine.

room = $05
player_x = $07
player_y = $08
velocity = $09
grounded = $0a
candidate = $0b
row = $0c
next_col = $0d
t_col = $0e
cores = $0f
draw_lo = $20
draw_hi = $21
enemy_count = $26
enemy_pos = $0400
enemy_dir = $0408
room_map = $0300

GRAVITY = 1
TERMINAL = 6
JUMP = 8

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
    jsr physics
    jsr tick_enemies
    jsr draw_sprites
    jmp main

nmi:
    pha
    lda #0
    sta oam_addr
    lda #2
    sta oam_dma
    lda #0
    sta ppu_scroll
    sta ppu_scroll
    lda #1
    sta frame
    pla
irq:
    rti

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

load_room:
    lda #1
    sta mode
    jsr begin_screen
    ldy room
    ldx room_theme,y
    jsr palette
    ldy room
    ldx room_theme,y
    jsr start_music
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

    ldy room
    lda maps_lo,y
    sta pointer
    lda maps_hi,y
    sta pointer_hi
    lda room_cores,y
    sta cores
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
    lda #0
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

    jsr draw_room
    ldy room
    lda spawn_col,y
    asl a
    asl a
    asl a
    asl a
    clc
    adc #4
    sta player_x
    lda spawn_row,y
    asl a
    asl a
    asl a
    asl a
    clc
    adc #4
    sta player_y
    lda #0
    sta velocity
    sta grounded
    jsr draw_sprites
    jmp show_screen

; Draw all room cells into the nametable, playing fields 4 tiles in.
draw_room:
    lda #$84
    sta draw_lo
    lda #$20
    sta draw_hi
    ldy #0
    lda #room_height
    sta row
room_rows:
    sty candidate
    lda draw_hi
    sta ppu_addr
    lda draw_lo
    sta ppu_addr
    lda #room_width
    sta t_col
row_top:
    lda room_map,y
    cmp #21
    bne top_tile
    lda #1
top_tile:
    sta ppu_data
    clc
    adc #1
    sta ppu_data
    iny
    dec t_col
    bne row_top
    ldy candidate
    lda draw_hi
    sta ppu_addr
    lda draw_lo
    clc
    adc #32
    sta ppu_addr
    lda #room_width
    sta t_col
row_bottom:
    lda room_map,y
    cmp #21
    bne bottom_tile
    lda #1
bottom_tile:
    clc
    adc #2
    sta ppu_data
    clc
    adc #1
    sta ppu_data
    iny
    dec t_col
    bne row_bottom
    lda draw_lo
    clc
    adc #64
    sta draw_lo
    lda draw_hi
    adc #0
    sta draw_hi
    dec row
    bne room_rows
    rts

physics:
    lda pad
    and #1
    beq walk_left
    lda #1
    jsr move_x
    jmp vertical
walk_left:
    lda pad
    and #2
    beq vertical
    lda #$ff
    jsr move_x
vertical:
    lda grounded
    beq fall
    lda pad
    and #$80
    beq fall
    lda #0
    sec
    sbc #JUMP
    sta velocity
    lda #0
    sta grounded
    jmp move_up
fall:
    lda #0
    sta grounded
    lda velocity
    bmi rise
    clc
    adc #GRAVITY
    cmp #TERMINAL+1
    bcc apply
    lda #TERMINAL
    jmp apply
rise:
    clc
    adc #GRAVITY
apply:
    sta velocity
    lda velocity
    bmi move_up
    jsr move_down
    jmp check_cell
move_up:
    jsr move_up_pixels
check_cell:
    lda player_x
    clc
    adc #4
    lsr a
    lsr a
    lsr a
    lsr a
    sta t_col
    lda player_y
    clc
    adc #4
    lsr a
    lsr a
    lsr a
    lsr a
    tay
    lda row_base,y
    clc
    adc t_col
    tay
    sty candidate
    jsr check_enemy_hit
    bcs damaged
    ldy candidate
    lda room_map,y
    cmp #21
    beq collect
    cmp #13
    beq damaged
    cmp #9
    bne player_done
    lda cores
    bne player_done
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
player_done:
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

check_enemy_hit:
    ldy #0
enemy_check_loop:
    cpy enemy_count
    bcs enemy_check_clear
    lda enemy_pos,y
    cmp candidate
    beq enemy_check_hit
    iny
    jmp enemy_check_loop
enemy_check_hit:
    sec
    rts
enemy_check_clear:
    clc
    rts

; Move player_x by one or two pixels, A is the direction (1 or $ff).
move_x:
    sta next_col
    lda #2
    sta row
move_x_loop:
    lda next_col
    bmi left_step
    lda player_x
    clc
    adc #1
    sta candidate
    clc
    adc #7
    sta t_col
    ldy player_y
    jsr solid_at
    bcs x_block
    lda player_y
    clc
    adc #7
    tay
    jsr solid_at
    bcs x_block
    lda candidate
    sta player_x
    jmp x_next
left_step:
    lda player_x
    sec
    sbc #1
    sta candidate
    sta t_col
    ldy player_y
    jsr solid_at
    bcs x_block
    lda player_y
    clc
    adc #7
    tay
    jsr solid_at
    bcs x_block
    lda candidate
    sta player_x
x_next:
    dec row
    bne move_x_loop
x_block:
    rts

move_down:
    lda velocity
    sta row
down_loop:
    lda player_y
    clc
    adc #1
    sta candidate
    lda player_x
    sta t_col
    ldy candidate
    tya
    clc
    adc #7
    tay
    jsr solid_at
    bcs down_block
    lda player_x
    clc
    adc #7
    sta t_col
    jsr solid_at
    bcs down_block
    lda candidate
    sta player_y
    dec row
    bne down_loop
    rts
down_block:
    lda #0
    sta velocity
    lda #1
    sta grounded
    rts

move_up_pixels:
    lda #0
    sec
    sbc velocity
    sta row
up_loop:
    lda player_y
    sec
    sbc #1
    sta candidate
    lda player_x
    sta t_col
    ldy candidate
    jsr solid_at
    bcs up_block
    lda player_x
    clc
    adc #7
    sta t_col
    jsr solid_at
    bcs up_block
    lda candidate
    sta player_y
    dec row
    bne up_loop
    rts
up_block:
    lda #0
    sta velocity
    rts

; t_col is the pixel column, Y the pixel row. Carry is set for solid.
solid_at:
    tya
    pha
    cpy #room_pixel_height
    bcs solid
    lda t_col
    cmp #room_pixel_width
    bcs solid
    lda t_col
    lsr a
    lsr a
    lsr a
    lsr a
    sta next_col
    tya
    lsr a
    lsr a
    lsr a
    lsr a
    tay
    lda row_base,y
    clc
    adc next_col
    tay
    lda room_map,y
    cmp #5
    beq solid
    clc
    jmp solid_return
solid:
    sec
solid_return:
    pla
    tay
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
enemy_next:
    iny
    jmp enemy_loop
enemy_done:
    rts

draw_sprites:
    lda #0
    sta sprite_index
    sta sprite_style
    lda #17
    sta sprite_type
    lda player_x
    clc
    adc #32
    sta sprite_x
    lda player_y
    clc
    adc #32
    sta sprite_y
    jsr emit_sprite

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
    jmp finish_sprites

cell_sprite:
    lda cell_y,y
    sta sprite_y
    lda cell_x,y
    sta sprite_x
    jmp emit_sprite
