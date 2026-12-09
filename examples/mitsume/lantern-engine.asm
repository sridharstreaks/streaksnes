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
  cmp #$3e
  bcc bonus_continue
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

record:
  db $05,$06,$10,$11,$12,$1b,$09,$39,$10,$30,$11,$11,$1a,$20,<enemies,>enemies
header:
  dw room_grid,$ac08,$87e8,$8650,$8c0c
  db $48,$70,$48,$39,$3a,$4b
room_grid:
  db 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
  db 0,1,2,3,0,0,0,0,0,0,0,0,0,0,0,0
enemies:
