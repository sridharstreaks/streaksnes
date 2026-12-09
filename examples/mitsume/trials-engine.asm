base $F940

scene_record:
  lda $41
  sec
  sbc #$39
  cmp #3
  bcs load_record
  asl a
  tay
  lda records,y
  sta $d0
  lda records+1,y
  sta $d1
  ; Each entrance is a checkpoint with a full meter.
  lda #6
  sta $7a
load_record:
  ldy #0
  lda ($d0),y
  rts

scene_header:
  lda $41
  sec
  sbc #$39
  cmp #3
  bcs load_header
  asl a
  tay
  lda headers,y
  sta $d2
  lda headers+1,y
  sta $d3
load_header:
  ldy #0
  lda ($d2),y
  rts

scene_init:
  cmp #$39
  bcc native_init
  cmp #$3c
  bcs native_init
  lda #0
  sta $9e
  sta $9f
native_init:
  jmp $d925

scene_rules:
  lda #2
  jsr $d811
  lda $41
  sec
  sbc #$39
  cmp #3
  bcc passage_rules
  jmp $c6d1
passage_rules:
  tay
  lda $64
  cmp #$8e
  bcc keep_playing
  cpy #2
  bne passage_exit
  lda $9f
  bne passage_exit
  lda #$8d
  sta $64
  lda #0
  sta $63
keep_playing:
  rts
passage_exit:
  jmp $8cca

next_scene:
  ldx $41
  bne not_opening
  ldx #$39
  bne set_next
not_opening:
  cpx #$3b
  bne original_next
  ldx #0
original_next:
  inx
set_next:
  stx $83
  rts

title_scene:
  lda $32
  and #$20
  beq original_title
  lda #$39
original_title:
  sta $41
  sta $83
  rts

air_jump:
  pha
  lda $41
  cmp #$3a
  bcc air_native
  cmp #$3c
  bcs air_native
  lda $71
  bne air_native
  bit $6f
  bpl air_native
  lda #$b0
  sta $68
  lda #$80
  sta $71
  lda #$07
  sta $f1
air_native:
  pla
  jmp $d5bd

land:
  lda $41
  cmp #$3a
  bcc land_native
  cmp #$3c
  bcs land_native
  lda #0
  sta $71
land_native:
  lda #0
  sta $68
  rts

spawn_health:
  pha
  lda $41
  cmp #$3b
  bne health_native
  lda $d1
  cmp #$4f
  bne health_native
  lda $06d8,x
  bpl health_native
  bit $9e
  bmi warden_health
  lda #$80
  sta $9e
  lda #6
  sta $7a
warden_health:
  pla
  lda #10
  bne health_store
health_native:
  pla
health_store:
  sta $0658,x
  rts

actor_tick:
  lda $41
  cmp #$3b
  bne skip_keeper
  lda $0500,x
  cmp #$4f
  bne skip_keeper
  lda $06d8,x
  bmi keeper_state
skip_keeper:
  jmp actor_native
keeper_state:
  lda $0520,x
  cmp #4
  beq keeper_defeated
  lda $0658,x
  bpl keeper_alive
keeper_defeated:
  lda #1
  sta $9f
  jmp actor_native
keeper_alive:
  cmp #7
  bcs keeper_clock
  cmp #4
  bcc west_ward
  lda $9e
  and #1
  bne keeper_clock
  lda $64
  cmp #$89
  bcc keeper_clock
  lda #1
  bne raise_ward
west_ward:
  lda $9e
  and #2
  bne keeper_clock
  lda $64
  cmp #$84
  bcs keeper_clock
  lda #2
raise_ward:
  sta $de
  lda $71
  bpl keeper_clock
  lda $66
  cmp #$17
  bcs keeper_clock
  lda $de
  ora $9e
  sta $9e
  lda #$24
  sta $f1
keeper_clock:
  inc $06f8,x
  lda $06f8,x
  and #$7f
  cmp #$20
  beq high_shot
  cmp #$60
  bne actor_native
  lda $0658,x
  cmp #7
  bcs actor_native
  ; The second phase drops a needle near the player's current position.
  lda $64
  sec
  sbc $0560,x
  clc
  adc #7
  cmp #15
  bcs actor_native
  sec
  sbc #7
  asl a
  asl a
  asl a
  asl a
  sta $d1
  lda $0640,x
  and #$40
  beq needle_y
  lda $d1
  eor #$ff
  clc
  adc #1
  sta $d1
needle_y:
  lda #$b8
  sta $d2
  lda #$8c
  sta $d3
  lda #$08
  jsr $c917
  ldx $93
  jmp actor_native
high_shot:
  ; A low slab and a higher lob arc toward the entrance.
  lda #$d0
  sta $d3
  lda #$e0
  sta $d4
  jsr fire_fan
  lda #$e0
  sta $d3
  lda #$b0
  sta $d4
  jsr fire_fan
actor_native:
  lda $0658,x
  bmi actor_died
  jmp $c4fa
actor_died:
  jmp $c4b2
fire_fan:
  lda $64
  cmp $0560,x
  bcc fire_left
  lda $d3
  eor #$ff
  clc
  adc #1
  sta $d3
fire_left:
  lda #0
  sta $d1
  lda #5
  sta $d2
  lda #$19
  jsr $c82a
  ldx $93
  rts

draw_actor:
  lda $41
  cmp #$3b
  bne draw_native
  lda $0500,x
  cmp #$35
  bne draw_warden
  lda $06d8,x
  bmi flash
  bpl draw_native
draw_warden:
  cmp #$4f
  bne draw_native
  lda $06d8,x
  bpl draw_native
  lda $0658,x
  cmp #7
  bcs charge_flash
  cmp #4
  bcc west_flash
  lda $9e
  and #1
  beq flash
  bne charge_flash
west_flash:
  lda $9e
  and #2
  beq flash
charge_flash:
  lda $06f8,x
  and #$3f
  cmp #$14
  bcc draw_native
  cmp #$20
  bcs draw_native
flash:
  ; Show the charge with the native palette-flash renderer.
  lda $d6
  eor #3
  sta $d6
draw_native:
  jmp $e569

; Moonstep breaks the second-phase ward.
boss_guard:
  lda $41
  cmp #$3b
  bne guard_native
  lda $0500,y
  cmp #$35
  bne guard_warden
  lda $06d8,y
  bpl guard_native
  ; The last courtyard sentry guards its west-facing shield.
  lda $64
  cmp $0560,y
  bcc ward_closed
  bcs guard_native
guard_warden:
  cmp #$4f
  bne guard_native
  lda $06d8,y
  bpl guard_native
  lda $0658,y
  cmp #7
  bcs guard_native
  cmp #4
  bcc guard_west
  lda $9e
  and #1
  bne guard_native
  beq ward_closed
guard_west:
  lda $9e
  and #2
  bne guard_native
ward_closed:
  jmp $baee
guard_native:
  lda $0640,y
  and #2
  jmp $bac1

; The Warden has its own movement. Other enemies use the original dispatcher.
move_actor:
  lda $41
  cmp #$3b
  bne move_native
  lda $0500,x
  cmp #$4f
  bne move_native
  lda $06d8,x
  bpl move_native
  lda $0658,x
  bmi warden_still
  cmp #7
  bcs warden_hover
  lda $06f8,x
  and #$80
  bne sweep_right
  lda $0560,x
  cmp #$85
  bcc warden_hover
  lda $0540,x
  sec
  sbc #$18
  sta $0540,x
  bcs warden_hover
  dec $0560,x
  jmp warden_hover
sweep_right:
  lda $0560,x
  cmp #$8a
  bcs warden_hover
  lda $0540,x
  clc
  adc #$18
  sta $0540,x
  bcc warden_hover
  inc $0560,x
warden_hover:
  lda $06f8,x
  lsr a
  lsr a
  lsr a
  and #$0f
  tay
  lda hover_y,y
  sta $0580,x
  lda $0658,x
  cmp #4
  lda #$19
  bcs hover_store
  lda #$1a
hover_store:
  sta $05a0,x
warden_still:
  rts
move_native:
  jmp $8000
hover_y:
  db $20,$10,$00,$10,$20,$40,$70,$a0,$c0,$e0,$f0,$e0,$c0,$a0,$70,$40

; Route the Warden through a six-bank-safe draw path. Native OAM is untouched
; for the player, projectiles and every other actor.
emit_actor:
  lda $41
  cmp #$3b
  bne emit_native
  ldx $93
  lda $0500,x
  cmp #$4f
  bne emit_native
  lda $06d8,x
  bpl emit_native
  lda $d3
  ora $d5
  bne emit_offscreen
  lda $d2
  cmp #16
  bcc emit_offscreen
  cmp #240
  bcs emit_offscreen
  lda $d4
  cmp #31
  bcc emit_offscreen
  cmp #226
  bcs emit_offscreen
  sec
  sbc #27
  sta $da
  lda $d2
  sec
  sbc #16
  sta $db
  lda #$e1
  ldy $06f8,x
  tya
  and #$20
  beq draw_rest
  lda #$f1
  bne emit_group
draw_rest:
  lda #$e1
emit_group:
  sta $dc
  lda $d6
  and #3
  eor #3
  sta $dd
  ldx $1d
  jsr emit_row
  lda $da
  clc
  adc #16
  sta $da
  jsr emit_row
  stx $1d
emit_offscreen:
  rts
emit_native:
  jmp $e5d3
emit_row:
  ldy #0
emit_sprite:
  lda $da
  sta $0200,x
  lda $dc
  sta $0201,x
  inc $dc
  inc $dc
  lda $dd
  sta $0202,x
  tya
  clc
  adc $db
  sta $0203,x
  lda $00
  lsr a
  bcc emit_backwards
  inx
  inx
  inx
  inx
  bcs emit_next
emit_backwards:
  dex
  dex
  dex
  dex
emit_next:
  tya
  clc
  adc #8
  tay
  cpy #32
  bne emit_sprite
  rts

; Only the arena uses a CHR mirror with the reserved Warden tiles.
warden_tiles:
  pha
  lda $41
  cmp #$3b
  bne tiles_native
  lda $64
  cmp #$78
  bcc tiles_native
  pla
  pha
  ora #$80
  sta $8001
  pla
  rts
tiles_native:
  pla
  sta $8001
  rts


records:
  dw record1,record2,record3
headers:
  dw header1,header2,header3
record1:
  db $05,$06,$10,$11,$12,$1b,$09,$39,$10,$80,$11,$11,$1a,$20,<enemies1,>enemies1
record2:
  db $05,$06,$10,$11,$12,$19,$06,$3a,$10,$80,$11,$11,$1b,$18,<enemies2,>enemies2
record3:
  db $05,$06,$10,$11,$12,$1b,$09,$3b,$10,$80,$11,$11,$1a,$20,<enemies3,>enemies3
header1:
  dw room_grid,$ac08,$87e8,$8650,$8c0c
  db $48,$70,$48,$39,$3a,$4b
header2:
  dw room_grid,$ae08,$8d9c,$8c8c,$9334
  db $70,$72,$3b,$3c,$3d,$4b
header3:
  dw room_grid,$b008,$87e8,$8650,$8c0c
  db $48,$70,$48,$39,$3a,$4b
room_grid:
  db 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
  db 0,1,2,3,4,5,6,7,8,0,0,0,0,0,0,0

; Reserved tables appended by the adapter, 32 records x 4 bytes each.
enemies1:
enemies2 = enemies1 + 128
enemies3 = enemies2 + 128
