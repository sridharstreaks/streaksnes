; Tidebreak Station. Original mapper-zero NES platformer.

.inesprg 2
.ineschr 1
.inesmap 0
.inesmir 1
.org $8000

mode        = $00
tick        = $01
pad_now     = $02
pressed     = $03
oldpad      = $04
px          = $05
pxhi        = $06
py          = $07
vy          = $08
ground      = $09
facing      = $0a
cam         = $0b
camhi       = $0c
camera_tile = $0d
col         = $0e
dirty       = $0f
col_hi      = $10
col_lo      = $11
attr_hi     = $12
attr_lo     = $13
src         = $14
src_hi      = $15
check_x     = $16
check_hi    = $17
check_y     = $18
temp        = $19
step_x      = $1a
step_y      = $1b
steps       = $1c
cells       = $1d
checkpoint  = $1e
deaths      = $1f
clock       = $20
sx          = $21
sy          = $22
art         = $23
attr        = $24
obj_x       = $25
obj_hi      = $26
obj_count   = $27
oam_index   = $28
player_sx   = $29
draw_count  = $2a
hit         = $2b
sound       = $2c
fill_start  = $2d
ready       = $2e
effect      = $2f
strum       = $30
nmi_scratch = $31

oam         = $0200
tile_buffer = $0300
attr_buffer = $0320
TITLE       = 0
PLAY        = 1
CLEAR       = 2

reset:
    sei
    cld
    ldx #$ff
    txs
    inx
    stx $2000
    stx $2001
    stx $4010
    lda #$40
    sta $4017
    bit $2002
wait_first:
    bit $2002
    bpl wait_first
    ldx #0
    txa
clear_ram:
    sta $00,x
    sta $0300,x
    inx
    bne clear_ram
wait_next:
    bit $2002
    bpl wait_next
    lda #$05
    sta $4015
    lda #$30
    sta $4000
    lda #$80
    sta $4008
    jsr enter_screen
main:
    lda tick
    beq main
    lda #0
    sta tick
    inc clock
    jsr read_controller
    lda mode
    cmp #PLAY
    beq level_frame
    lda pressed
    and #$10
    beq main
    jsr start_level
    jmp main

level_frame:
    jsr controls
    jsr move_horizontally
    jsr move_vertically
    lda py
    cmp #224
    bcc alive
    jsr respawn
    jmp main
alive:
    jsr update_camera
    jsr compose_sprites
    jsr play_audio
    lda hit
    beq check_exit
    jsr respawn
    jmp main
check_exit:
    lda cells
    cmp #7
    bne main
    lda pxhi
    cmp exit_xhi
    bne main
    lda px
    cmp exit_xlo
    bcc main
    lda #CLEAR
    sta mode
    lda #0
    sta cam
    sta camhi
    sta fill_start
    jsr enter_screen
    jmp main

start_level:
    lda #PLAY
    sta mode
    lda #0
    sta cells
    sta checkpoint
    sta deaths
    sta cam
    sta camhi
    sta fill_start
    lda start_xlo
    sta px
    lda start_xhi
    sta pxhi
    lda start_y
    sta py
    lda #0
    sta facing
    jmp restart_motion

respawn:
    inc deaths
    lda checkpoint
    beq at_start
    lda checkpoint_xlo
    sta px
    lda checkpoint_xhi
    sta pxhi
    lda checkpoint_y
    sta py
    ; Place the camera near the checkpoint in the matching nametable pair.
    lda px
    sec
    sbc #104
    sta cam
    lda pxhi
    sbc #0
    sta camhi
    asl a
    asl a
    asl a
    asl a
    asl a
    sta fill_start
    jmp restart_motion
at_start:
    lda start_xlo
    sta px
    lda start_xhi
    sta pxhi
    lda start_y
    sta py
    lda #0
    sta cam
    sta camhi
    sta fill_start
restart_motion:
    lda #0
    sta vy
    sta ground
    sta hit
    sta effect
    jsr scroll_column
    sta camera_tile
    jmp enter_screen

read_controller:
    lda #1
    sta $4016
    lsr a
    sta $4016
    ldx #8
poll_button:
    lda $4016
    lsr a
    rol pad_now
    dex
    bne poll_button
    lda pad_now
    eor oldpad
    and pad_now
    sta pressed
    lda pad_now
    sta oldpad
    rts

controls:
    lda #0
    sta step_x
    lda pad_now
    and #3
    cmp #1
    bne check_left
    lda #1
    sta step_x
    lda #0
    sta facing
    beq check_jump
check_left:
    cmp #2
    bne check_jump
    lda #$ff
    sta step_x
    lda #$40
    sta facing
check_jump:
    lda pressed
    bpl no_jump
    lda ground
    beq no_jump
    lda #$f8
    sta vy
    lda #0
    sta ground
    lda #1
    sta sound
no_jump:
    rts

move_horizontally:
    lda step_x
    beq horizontal_done
    lda #2
    sta steps
horizontal_step:
    lda pxhi
    sta check_hi
    lda step_x
    bmi moving_left
    lda px
    clc
    adc #13
    sta check_x
    bcc horizontal_probe
    inc check_hi
    jmp horizontal_probe
moving_left:
    lda px
    clc
    adc #2
    sta check_x
    bcc horizontal_probe
    inc check_hi
horizontal_probe:
    lda py
    clc
    adc #2
    sta check_y
    jsr solid_at
    bne horizontal_done
    lda py
    clc
    adc #13
    sta check_y
    jsr solid_at
    bne horizontal_done
    lda step_x
    bmi take_left
    lda pxhi
    cmp #5
    bne take_right
    lda px
    cmp #240
    bcs horizontal_done
take_right:
    inc px
    bne horizontal_next
    inc pxhi
    jmp horizontal_next
take_left:
    lda pxhi
    bne take_left_inner
    lda px
    cmp #6
    bcc horizontal_done
take_left_inner:
    lda px
    bne take_left_low
    dec pxhi
take_left_low:
    dec px
horizontal_next:
    dec steps
    bne horizontal_step
horizontal_done:
    rts

move_vertically:
    lda #0
    sta ground
    lda clock
    and #1
    bne vertical_speed
    lda vy
    bmi add_gravity
    cmp #6
    bcs vertical_speed
add_gravity:
    inc vy
vertical_speed:
    lda vy
    beq vertical_done
    bmi up_speed
    sta steps
    lda #1
    bne save_direction
up_speed:
    eor #$ff
    clc
    adc #1
    sta steps
    lda #$ff
save_direction:
    sta step_y
vertical_step:
    lda step_y
    bmi probe_above
    lda py
    clc
    adc #16
    bne save_vertical_probe
probe_above:
    lda py
    beq vertical_halt
    sec
    sbc #1
save_vertical_probe:
    sta check_y
    lda px
    clc
    adc #3
    sta check_x
    lda pxhi
    adc #0
    sta check_hi
    jsr solid_at
    bne vertical_blocked
    lda px
    clc
    adc #12
    sta check_x
    lda pxhi
    adc #0
    sta check_hi
    jsr solid_at
    bne vertical_blocked
    lda py
    clc
    adc step_y
    sta py
    cmp #224
    bcs vertical_done
    dec steps
    bne vertical_step
vertical_done:
    rts
vertical_blocked:
    lda step_y
    bmi vertical_halt
    lda #1
    sta ground
vertical_halt:
    lda #0
    sta vy
    rts

solid_at:
    lda check_hi
    cmp #6
    bcs empty
    lda check_y
    lsr a
    lsr a
    lsr a
    lsr a
    sta temp
    lda check_x
    and #$f0
    ora temp
    clc
    adc #<collision
    sta src
    lda check_hi
    adc #>collision
    sta src_hi
    ldy #0
    lda (src),y
    rts
empty:
    lda #0
    rts

update_camera:
    lda px
    sec
    sbc #104
    sta temp
    lda pxhi
    sbc #0
    bcc scroll_zero
    cmp #5
    bcs scroll_max
    sta camhi
    lda temp
    sta cam
    jmp shifted
scroll_zero:
    lda #0
    sta cam
    sta camhi
    jmp shifted
scroll_max:
    lda #5
    sta camhi
    lda #0
    sta cam
shifted:
    jsr scroll_column
    cmp camera_tile
    beq camera_done
    bcc refill_left
    sta camera_tile
    clc
    adc #34
    cmp #192
    bcs camera_done
    sta col
    jmp prepare_column
refill_left:
    sta camera_tile
    sec
    sbc #2
    bcc camera_done
    sta col
    jmp prepare_column
camera_done:
    rts

scroll_column:
    lda camhi
    asl a
    asl a
    asl a
    asl a
    asl a
    sta temp
    lda cam
    lsr a
    lsr a
    lsr a
    ora temp
    rts

; Convert one world column into a buffered PPU update.
prepare_column:
    lda col
    and #31
    sta col_lo
    lsr a
    lsr a
    ora #$c0
    sta attr_lo
    lda col
    and #32
    lsr a
    lsr a
    lsr a
    ora #$20
    sta col_hi
    ora #3
    sta attr_hi
    lda col
    asl a
    tax
    lda mode
    cmp #PLAY
    beq level_tile_ptr
    txa
    and #63
    tax
    lda mode
    cmp #TITLE
    bne clear_tile_ptr
    lda title_column_ptrs,x
    sta src
    lda title_column_ptrs+1,x
    bne copy_tiles
clear_tile_ptr:
    lda clear_column_ptrs,x
    sta src
    lda clear_column_ptrs+1,x
    bne copy_tiles
level_tile_ptr:
    lda col
    bpl level_first_half
    lda level_column_ptrs+256,x
    sta src
    lda level_column_ptrs+257,x
    bne copy_tiles
level_first_half:
    lda level_column_ptrs,x
    sta src
    lda level_column_ptrs+1,x
copy_tiles:
    sta src_hi
    ldy #29
copy_tile:
    lda (src),y
    sta tile_buffer,y
    dey
    bpl copy_tile
    lda col
    lsr a
    and #$fe
    tax
    lda mode
    cmp #PLAY
    beq level_attr_ptr
    txa
    and #15
    tax
    lda mode
    cmp #TITLE
    bne clear_attr_ptr
    lda title_attribute_ptrs,x
    sta src
    lda title_attribute_ptrs+1,x
    bne copy_attributes
clear_attr_ptr:
    lda clear_attribute_ptrs,x
    sta src
    lda clear_attribute_ptrs+1,x
    bne copy_attributes
level_attr_ptr:
    lda level_attribute_ptrs,x
    sta src
    lda level_attribute_ptrs+1,x
copy_attributes:
    sta src_hi
    ldy #7
copy_attr:
    lda (src),y
    sta attr_buffer,y
    dey
    bpl copy_attr
    lda #1
    sta dirty
    rts

enter_screen:
    lda #0
    sta $2000
    sta $2001
    sta ready
    bit $2002
    lda #$3f
    sta $2006
    lda #0
    sta $2006
    ldx #0
load_palette:
    lda colors,x
    sta $2007
    inx
    cpx #32
    bne load_palette
    lda fill_start
    sta col
    lda #64
    sta draw_count
paint_screen:
    jsr prepare_column
    jsr send_column
    inc col
    dec draw_count
    bne paint_screen
    jsr hide_oam
    lda mode
    cmp #PLAY
    bne static_screen
    jsr compose_sprites
static_screen:
    bit $2002
wait_visible:
    bit $2002
    bpl wait_visible
    lda #0
    sta tick
    lda #1
    sta ready
    jsr render_scroll
    lda #$1e
    sta $2001
    rts

send_column:
    lda #$0c
    ldx ready
    beq write_control
    ora #$80
write_control:
    sta $2000
    bit $2002
    lda col_hi
    sta $2006
    lda col_lo
    sta $2006
    ldx #0
send_tile:
    lda tile_buffer,x
    sta $2007
    inx
    cpx #30
    bne send_tile
    lda attr_lo
    sta nmi_scratch
    ldx #0
send_attr:
    lda attr_hi
    sta $2006
    lda nmi_scratch
    sta $2006
    lda attr_buffer,x
    sta $2007
    lda nmi_scratch
    clc
    adc #8
    sta nmi_scratch
    inx
    cpx #8
    bne send_attr
    lda #0
    sta dirty
    rts

render_scroll:
    bit $2002
    lda camhi
    and #1
    ora #$88
    sta $2000
    lda cam
    sta $2005
    lda #0
    sta $2005
    rts

nmi:
    pha
    txa
    pha
    tya
    pha
    lda #0
    sta $2003
    lda #2
    sta $4014
    lda dirty
    beq nmi_scroll
    jsr send_column
nmi_scroll:
    jsr render_scroll
    inc tick
    pla
    tay
    pla
    tax
    pla
irq:
    rti

hide_oam:
    ldx #0
    lda #$f8
hide_sprite:
    sta oam,x
    inx
    inx
    inx
    inx
    bne hide_sprite
    stx oam_index
    rts

compose_sprites:
    jsr hide_oam
    lda #0
    sta hit
    lda px
    sec
    sbc cam
    sta sx
    sta player_sx
    lda py
    sta sy
    lda #4
    ldx ground
    beq hero_pattern
    lda #0
hero_pattern:
    sta art
    lda facing
    sta attr
    jsr draw_actor
    jsr cell_actors
    jsr drone_actors
    jsr crawler_actors
    jsr status_lamps
    lda checkpoint
    bne actors_done
    lda pxhi
    cmp checkpoint_xhi
    bcc actors_done
    bne seal_checkpoint
    lda px
    cmp checkpoint_xlo
    bcc actors_done
seal_checkpoint:
    lda #1
    sta checkpoint
    lda #3
    sta sound
actors_done:
    rts

cell_actors:
    lda #0
    sta obj_count
cell_next:
    ldy obj_count
    lda flags,y
    and cells
    bne skip_cell
    lda cell_xlo,y
    sta obj_x
    lda cell_xhi,y
    sta obj_hi
    lda cell_y,y
    sta sy
    jsr object_screen_x
    bcc skip_cell
    jsr actor_overlap
    bcc draw_cell
    ldy obj_count
    lda cells
    ora flags,y
    sta cells
    lda #2
    sta sound
    bne skip_cell
draw_cell:
    lda #8
    sta art
    lda #3
    sta attr
    jsr draw_actor
skip_cell:
    inc obj_count
    lda obj_count
    cmp #3
    bne cell_next
    rts

drone_actors:
    lda #0
    sta obj_count
drone_next:
    ldy obj_count
    lda drone_xlo,y
    sta obj_x
    lda drone_xhi,y
    sta obj_hi
    lda drone_y,y
    sta sy
    lda clock
    lsr a
    lsr a
    and #31
    cmp #16
    bcc drone_down
    eor #31
drone_down:
    clc
    adc sy
    sta sy
    jsr object_screen_x
    bcc skip_drone
    jsr bump_if_touched
    lda #12
    sta art
    lda #1
    sta attr
    jsr draw_actor
skip_drone:
    inc obj_count
    lda obj_count
    cmp #2
    bne drone_next
    rts

crawler_actors:
    lda #0
    sta obj_count
crawler_next:
    ldy obj_count
    lda clock
    lsr a
    and #31
    cmp #16
    bcc crawler_forward
    eor #31
crawler_forward:
    clc
    adc crawler_xlo,y
    sta obj_x
    lda crawler_xhi,y
    adc #0
    sta obj_hi
    lda crawler_y,y
    sta sy
    jsr object_screen_x
    bcc skip_crawler
    jsr bump_if_touched
    lda #16
    sta art
    lda #2
    sta attr
    jsr draw_actor
skip_crawler:
    inc obj_count
    lda obj_count
    cmp #2
    bne crawler_next
    rts

object_screen_x:
    lda obj_x
    sec
    sbc cam
    sta sx
    lda obj_hi
    sbc camhi
    bne out_of_view
    lda sx
    cmp #240
    bcs out_of_view
    sec
    rts
out_of_view:
    clc
    rts

actor_overlap:
    lda player_sx
    sec
    sbc sx
    clc
    adc #9
    cmp #19
    bcs actor_outside
    lda py
    sec
    sbc sy
    clc
    adc #11
    cmp #23
    bcs actor_outside
    sec
    rts
actor_outside:
    clc
    rts

bump_if_touched:
    jsr actor_overlap
    bcc no_bump
    lda #1
    sta hit
no_bump:
    rts

status_lamps:
    lda #0
    sta obj_count
lamp_next:
    ldy obj_count
    lda lamp_x,y
    sta sx
    lda #15
    sta sy
    lda flags,y
    and cells
    beq lamp_empty
    lda #24
    bne lamp_draw
lamp_empty:
    lda #20
lamp_draw:
    sta art
    lda #3
    sta attr
    jsr draw_actor
    inc obj_count
    lda obj_count
    cmp #3
    bne lamp_next
    rts

; OAM ordering is top-left, top-right, bottom-left, bottom-right.
draw_actor:
    ldx oam_index
    lda attr
    and #$40
    beq face_right
    lda art
    eor #1
    sta art
face_right:
    lda sy
    sta oam,x
    sta oam+4,x
    clc
    adc #8
    sta oam+8,x
    sta oam+12,x
    lda art
    sta oam+1,x
    eor #1
    sta oam+5,x
    eor #3
    sta oam+9,x
    eor #1
    sta oam+13,x
    lda attr
    sta oam+2,x
    sta oam+6,x
    sta oam+10,x
    sta oam+14,x
    lda sx
    sta oam+3,x
    sta oam+11,x
    clc
    adc #8
    sta oam+7,x
    sta oam+15,x
    txa
    clc
    adc #16
    sta oam_index
    rts

play_audio:
    lda clock
    and #15
    bne tick_effect
    inc strum
    lda strum
    and #15
    tax
    lda #$9b
    sta $4008
    lda bass_lo,x
    sta $400a
    lda bass_hi,x
    ora #$08
    sta $400b
tick_effect:
    lda sound
    beq sustain_effect
    tax
    lda tone_lo,x
    sta $4002
    lda #$08
    sta $4003
    lda #$86
    sta $4000
    lda #12
    sta effect
    lda #0
    sta sound
    rts
sustain_effect:
    lda effect
    beq effect_done
    dec effect
    lda effect
    cmp #6
    bne finish_effect
    lda #$79
    sta $4002
finish_effect:
    lda effect
    bne effect_done
    lda #$30
    sta $4000
effect_done:
    rts

flags:
    .db 1,2,4
lamp_x:
    .db 11,27,43
tone_lo:
    .db 0,$ce,$9c,$74
bass_lo:
    .db $55,$55,$fd,$fd,$aa,$aa,$fd,$fd,$55,$55,$fd,$fd,$aa,$98,$aa,$fd
bass_hi:
    .db 2,2,1,1,1,1,1,1,2,2,1,1,1,1,1,1

.include "build/assets.inc"
.pad $fffa,$ff
.dw nmi, reset, irq
.incbin "build/game.chr"
