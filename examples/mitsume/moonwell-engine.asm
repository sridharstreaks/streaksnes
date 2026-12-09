base $F940

; Scene $39 uses records in fixed PRG. Original scenes keep the game's tables.
scene_record:
  lda $41
  cmp #$39
  bne load_record
  lda #<record
  sta $d0
  lda #>record
  sta $d1
load_record:
  ldy #0
  lda ($d0),y
  rts

scene_header:
  lda $41
  cmp #$39
  bne load_header
  lda #<header
  sta $d2
  lda #>header
  sta $d3
load_header:
  ldy #0
  lda ($d2),y
  rts

scene_rules:
  lda #2
  jsr $d811
  lda $41
  cmp #$39
  beq bonus_rules
  jmp $c6d1
bonus_rules:
  ; Keep the original transition routine once the player reaches the exit.
  lda $64
  cmp #$8e
  bcc bonus_continue
  lda $9f
  bne keeper_gate_open
  lda #$8d
  sta $64
  rts
keeper_gate_open:
  jmp $8cca
bonus_continue:
  rts

next_scene:
  ; Insert between the opening street and the original second section.
  ldx $41
  bne not_opening
  ldx #$39
  bne set_next
not_opening:
  cpx #$39
  bne original_next
  ldx #0
original_next:
  inx
set_next:
  stx $83
  rts

title_scene:
  ; The direct preview holds Select during the normal title fade.
  lda $32
  and #$20
  beq original_title
  lda #$39
original_title:
  sta $41
  sta $83
  rts

; Springs unlock a second jump halfway through the gardens.
air_jump:
  pha
  lda $41
  cmp #$39
  bne air_native
  lda $64
  cmp #$48
  bcc air_native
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
  cmp #$39
  bne land_native
  lda #0
  sta $71
land_native:
  lda #0
  sta $68
  rts

spawn_health:
  pha
  lda $41
  cmp #$39
  bne health_native
  lda $d1
  cmp #$4f
  beq health_boss
  cmp #$35
  beq health_warden
  pla
  jmp health_store
health_boss:
  pla
  lda #6
  bne health_store
health_warden:
  pla
  lda #2
  bne health_store
health_native:
  pla
health_store:
  sta $0658,x
  rts

actor_tick:
  lda $41
  cmp #$39
  beq custom_actor
  jmp actor_native
custom_actor:
  lda $0500,x
  cmp #$4f
  beq keeper
  cmp #$35
  beq warden
  jmp actor_native
warden:
  ; Wardens gain a short lunge in their facing direction near the player.
  lda $01
  and #$3f
  cmp #$08
  bcs actor_native
  lda $0560,x
  sec
  sbc $64
  bmi warden_distance_left
  cmp #$08
  bcs actor_native
  lda $0540,x
  sec
  sbc #$18
  sta $0540,x
  bcs actor_native
  dec $0560,x
  jmp actor_native
warden_distance_left:
  cmp #$f9
  bcc actor_native
  lda $0540,x
  clc
  adc #$18
  sta $0540,x
  bcc actor_native
  inc $0560,x
  jmp actor_native
keeper:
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
  cmp #3
  bcs actor_native
  ; Below half health the keeper throws an extra pair of its native bolts.
  lda $00
  and #$3f
  bne actor_native
  lda #$00
  sta $d1
  lda #$06
  sta $d2
  lda #$fa
  sta $d3
  lda #$c8
  sta $d4
  lda #$19
  jsr $c82a
  ldx $93
  lda #0
  sta $d1
  lda #6
  sta $d2
  lda #$06
  sta $d3
  lda #$c8
  sta $d4
  lda #$19
  jsr $c82a
  ldx $93
actor_native:
  lda $0658,x
  bmi actor_died
  jmp $c4fa
actor_died:
  jmp $c4b2

; Render native actor positions with original garden sprite tiles.
new_draw:
  lda $41
  cmp #$39
  bne draw_native
  lda $0500,x
  cmp #$35
  beq draw_warden
  cmp #$20
  beq draw_wisp
  cmp #$4f
  beq draw_keeper
draw_native:
  jmp $e569
draw_warden:
  lda #$c1
  bne draw_custom
draw_wisp:
  lda #$c9
  bne draw_custom
draw_keeper:
  lda #$d1
draw_custom:
  pha
  lda $1d
  pha
  jsr $e569
  pla
  tax
  pla
  sta $dc
  ldy #0
draw_sprites:
  cpx $1d
  beq draw_done
  tya
  clc
  adc $dc
  sta $0201,x
  iny
  iny
  tya
  and #$06
  tay
  inx
  inx
  inx
  inx
  jmp draw_sprites
draw_done:
  rts

garden_sprites:
  pha
  lda $41
  cmp #$39
  beq garden_sprite_page
  pla
  sta $8001
  rts
garden_sprite_page:
  lda #254
  sta $8001
  pla
  rts

record:
  db $05,$06,$10,$11,$12,$1b,$09,$39,$10,$80,$11,$11,$1a,$20,<enemies,>enemies
header:
  dw room_grid,$ac08,mega_tiles,small_tiles,tile_attrs
  db $c8,$f0,$48,$39,$3a,$4b
room_grid:
  db 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
  db 0,1,2,3,4,5,6,7,8,0,0,0,0,0,0,0
enemies:
  ; Terrain and palettes are emitted by the recipe.
  ; Room arrays occupy $AC08-$AE07 and are followed by the tile tables.
mega_tiles = $ae08
small_tiles = $af08
tile_attrs = $b108
