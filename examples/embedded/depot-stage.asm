; Independent top-down room called through the scene bank entry point.
; The host reserves $00/$01/$03 as scratch and $0740–$074b for the scene.
scene = $0740
position = $0741
core = $0742
cooldown = $0743
room_id = $0744
patrol_position = $0745
patrol_direction = $0746
patrol_clock = $0747
dialogue_page = $0748
camera_x = $0749
sprite_x = $074a
sprite_palette = $074b
entry:
    lda #1
    sta scene
    sta core
    lda #spawn
    sta position
    lda #room_number
    sta room_id
    lda #patrol_left
    sta patrol_position
    lda #0
    sta $2001
    sta cooldown
    sta patrol_direction
    sta patrol_clock
    sta dialogue_page
    sta camera_x
    lda #<stage_image
    sta $00
    lda #>stage_image
    sta $01
    jsr frame_image
    lda #wide_room
    beq room_colors
    lda #<far_image
    sta $00
    lda #>far_image
    sta $01
    bit $2002
    lda #$24
    sta $2006
    lda #0
    sta $2006
    jsr upload_image
room_colors:
    bit $2002
    lda #$3f
    sta $2006
    lda #1
    sta $2006
    ldx #0
set_colors:
    lda stage_colors,x
    sta $2007
    inx
    cpx #3
    bne set_colors
    lda #0
    sta $2006
    sta $2006
    sta $2005
    sta $2005
    ldx #0
    stx $2003
    lda #$ff
hide_sprites:
    sta $2004
    inx
    bne hide_sprites
    jsr vblank
    jsr draw_player
    lda #$1e
    sta $2001
    lda #dialogue_count
    beq wait_release
    jsr run_dialogue
wait_release:
    jsr vblank
    jsr controller
    lda $03
    and #$0f
    bne wait_release
stage_loop:
    jsr vblank
    jsr move_patrol
    jsr controller
    lda cooldown
    beq move
    dec cooldown
    jmp refresh
move:
    lda $03
    and #$0f
    bne directional
    jmp refresh
directional:
    lda #4
    sta cooldown
    lda $03
    and #1
    beq test_left
    lda position
    clc
    adc #1
    jmp enter_cell
test_left:
    lda $03
    and #2
    beq test_down
    lda position
    sec
    sbc #1
    jmp enter_cell
test_down:
    lda $03
    and #4
    beq go_up
    lda position
    clc
    adc #room_width
    jmp enter_cell
go_up:
    lda position
    sec
    sbc #room_width
enter_cell:
    tay
    lda stage_cells,y
    cmp #5
    beq refresh
    cmp #13
    bne safe_cell
    lda #spawn
    sta position
    lda #0
    sta camera_x
    jmp refresh
safe_cell:
    sty position
    cmp #21
    bne test_exit
    lda #0
    sta core
    bit $2002
    lda #>core_tile
    sta $2006
    lda #<core_tile
    sta $2006
    lda #1
    sta $2007
    lda #0
    sta $2005
    sta $2005
    jmp refresh
test_exit:
    cmp #9
    bne refresh
    lda core
    bne refresh
    lda #0
    sta $2001
    lda #2
    sta scene
    rts
refresh:
    lda position
    cmp patrol_position
    bne redraw
    lda #spawn
    sta position
    lda #0
    sta camera_x
redraw:
    jsr pan_camera
    jsr draw_player
    jmp stage_loop
move_patrol:
    lda patrol_position
    cmp #$ff
    beq patrol_done
    inc patrol_clock
    lda patrol_clock
    and #$0f
    bne patrol_done
    lda patrol_direction
    bne going_left
    inc patrol_position
    lda patrol_position
    cmp #patrol_right
    bne patrol_done
    inc patrol_direction
    rts
going_left:
    dec patrol_position
    lda patrol_position
    cmp #patrol_left
    bne patrol_done
    dec patrol_direction
patrol_done:
    rts
draw_player:
    ldx #0
    stx $2003
    ldy position
    ldx #17
    lda #0
    jsr draw_actor
    ldy patrol_position
    cpy #$ff
    beq sprites_done
    ldx #23
    lda #1
    jsr draw_actor
sprites_done:
    rts
draw_actor:
    sta sprite_palette
    lda player_x,y
    sec
    sbc camera_x
    sta sprite_x
    lda player_x_hi,y
    sbc #0
    bne actor_offscreen
    lda player_y,y
    jmp actor_oam
actor_offscreen:
    lda #$ff
actor_oam:
    sta $2004
    stx $2004
    lda sprite_palette
    sta $2004
    lda sprite_x
    sta $2004
    rts
pan_camera:
    ldy position
    lda camera_x
    cmp camera_goal,y
    beq camera_scroll
    bcs pan_left
    clc
    adc #4
    bne camera_scroll
pan_left:
    sec
    sbc #4
camera_scroll:
    sta camera_x
    sta $2005
    lda #0
    sta $2005
    sta $2000
    rts

run_dialogue:
    jsr vblank
    jsr controller
    lda $03
    and #$80
    bne run_dialogue
wait_dialogue_a:
    jsr vblank
    jsr controller
    lda $03
    and #$80
    beq wait_dialogue_a
    inc dialogue_page
    ldx dialogue_page
    cpx #dialogue_count
    beq restore_panel
    lda dialogue_lo,x
    sta $00
    lda dialogue_hi,x
    sta $01
    jsr draw_panel
    jmp run_dialogue
restore_panel:
    lda #<room_panel
    sta $00
    lda #>room_panel
    sta $01
draw_panel:
    jsr vblank
    bit $2002
    lda #$23
    sta $2006
    lda #$40
    sta $2006
    ldy #0
panel_byte:
    lda ($00),y
    sta $2007
    iny
    cpy #64
    bne panel_byte
    lda #0
    sta $2005
    sta $2005
    rts
