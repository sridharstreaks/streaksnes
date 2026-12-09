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
  beq keeper_state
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
  bne actor_native
keeper_alive:
  cmp #6
  bcs keeper_clock
  lda $9e
  bne keeper_clock
  lda $71
  bpl keeper_clock
  lda $66
  cmp #$17
  bcs keeper_clock
  lda #1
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
  cmp #6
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
  cmp #$4f
  bne draw_native
  lda $0658,x
  cmp #6
  bcs charge_flash
  lda $9e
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
  cmp #$4f
  bne guard_native
  lda $0658,y
  cmp #6
  bcs guard_native
  lda $9e
  bne guard_native
  jmp $baee
guard_native:
  lda $0640,y
  and #2
  jmp $bac1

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
