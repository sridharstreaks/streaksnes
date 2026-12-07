"""Compile a native sixth round for Mighty Final Fight (USA)."""

from .. import asm, bps, rom
from ..graphics import FONT_INDEX, pattern_tiles, tile
from ..project import ForgeError, fields, label
from ..resources import ROOT

SOURCE_SHA256 = 'c5700955d6fe4a800b04f9ce7ce1973cb19f9649695a53e55214a23e7e7c48fc'
STAGE = ROOT / 'examples' / 'mighty-final-fight' / 'breakwater.json'
BANK_BYTES = 0x2000
AREA_WIDTHS = (32, 32, 24)
MOTIFS = set('htrTpcwWdgvs')
SCRIPTED_ENCOUNTERS = (((3, 136, 0, 0, 24), 21), ((3, 136, 0, 8, 24), 22), ((2, 136, 0, 0, 24), 23))


def validate(stage):
    fields(stage, 'title story areas', 'Mighty Final Fight extension')
    label(stage['title'], 'Round title', 24)
    story = stage['story']
    if not isinstance(story, list) or len(story) != 4:
        raise ForgeError('Supply four short lines for the story card.')
    for line in story:
        label(line, 'Story line', 28)
    areas = stage['areas']
    if not isinstance(areas, list) or len(areas) != 3:
        raise ForgeError('The native round uses three areas.')
    for area, width, (trigger, boss) in zip(areas, AREA_WIDTHS, SCRIPTED_ENCOUNTERS):
        fields(area, 'backdrop encounters', 'Native area')
        backdrop, rows = area['backdrop'], area['encounters']
        if (not isinstance(backdrop, list) or len(backdrop) != 4
                or any(not isinstance(row, str) or len(row) != width or set(row) - MOTIFS for row in backdrop)):
            raise ForgeError(f'Use four backdrop rows of {width} dock motifs.')
        if (not isinstance(rows, list) or not 2 <= len(rows) <= 9
                or any(not isinstance(row, list) or len(row) != 5 or any(type(n) is not int for n in row) for row in rows)
                or any(not (0 <= high < width // 8 and 0 <= x < 255 and high_y == 0
                            and 0 <= y < 192 and 0 <= kind <= 104) for high, x, high_y, y, kind in rows)
                or any(tuple(start[:2]) > tuple(end[:2]) for start, end in zip(rows, rows[1:]))
                or len({tuple(row[:4]) for row in rows}) != len(rows)
                or list(trigger) not in rows or sum(row[-1] == boss for row in rows) != 1):
            raise ForgeError('Use ordered, distinct encounter positions and retain the native exit trigger and boss.')
    return stage


def word(address):
    return address.to_bytes(2, 'little')


def build(binary, stage, *, quick_play=False):
    cart = rom.inspect(binary)
    if cart.sha256 != SOURCE_SHA256:
        raise ForgeError('Use the supported Mighty Final Fight (USA) ROM revision.')
    validate(stage)
    program = binary[cart.prg_offset:cart.chr_offset]
    banks = [bytearray(program[at:at + BANK_BYTES]) for at in range(0, len(program), BANK_BYTES)]
    layout = bytearray(banks[13])
    original_chr = binary[cart.chr_offset:]
    new_chr = bytearray(original_chr)
    layouts = [area['backdrop'] for area in stage['areas']]
    encounters = [area['encounters'] for area in stage['areas']]

    def edit(bank, address, data, expected=None):
        at = address % BANK_BYTES
        if at + len(data) > BANK_BYTES or (expected is not None and banks[bank][at:at + len(expected)] != expected):
            raise ForgeError(f'Mighty Final Fight PRG guard failed in bank {bank} at ${address:04X}.')
        banks[bank][at:at + len(data)] = data

    def code(bank, address, source, *, capacity=None, fill=None):
        assembled = asm.assemble(source, origin=address)
        if capacity is not None and len(assembled.code) > capacity:
            raise ForgeError(f'Native code exceeds the reserved bytes at ${address:04X}.')
        expected = None if fill is None else bytes([fill]) * len(assembled.code)
        edit(bank, address, assembled.code, expected)
        return assembled

    code(15, 0xfd7c,"""
        lda $67
        cmp #18
        bcs finish
        dec $61
        jmp $df50
    finish:
        lda #8
        jsr $f34a
        jmp $dea6
    """, capacity=23, fill=255)
    edit(14, 0xdea1, b'\x4c' + word(0xfd7c), bytes.fromhex('a9 08 20'))
    # The original stage-to-music table is an identity table. Use the saved bytes
    # to select the sixth layout when the global area index is 15 or higher.
    route = asm.assemble("""
        lda $61
        ldy $67
        cpy #15
        adc #0
        sta $22
    music:
        lda $61
        cmp $d9
        beq $dff5
        jsr $f34a
    """, origin=0xdfe2).code
    edit(14, 0xdfe2, route, bytes.fromhex('a4 61 b9 66 e1 85 22 a4 61 b9 3c c8 c5 d9 f0 03 20 4a f3'))
    edit(14,0xdfa1,b'\x4c'+word(0xdfec),bytes.fromhex('4c e9 df'))
    edit(14,0xdf70,bytes.fromhex('a4 22'),bytes.fromhex('a4 61'))
    edit(15,0xe166,bytes([15]),bytes([0]))
    edit(15,0xe018,bytes.fromhex('a4 22'),bytes.fromhex('a4 61'))
    edit(15,0xfd5e,bytes.fromhex('01 05 07 09 0d 1d'),bytes([255])*6)
    for n,sites in ((14,(0xc1eb,0xc3df,0xc782)),(15,(0xe01a,0xe549,0xed4d,0xee5a,0xeed3))):
        for site in sites:
            edit(n,site+1,word(0xfd5e),word(0xc1f8))

    # Render the sixth round's story through the existing nametable update queue.
    def textline(address, text):
        tiles = [0 if char == ' ' else FONT_INDEX[char] + 0x40 for char in text]
        return [len(tiles), address >> 8, address & 255, *tiles]
    card = []
    for row, text in zip((7, 10, 13, 15, 18, 19), ('ROUND 6', stage['title'], *stage['story'])):
        card.extend(textline(0x2000 + row * 32 + (32 - len(text)) // 2, text))
    card.append(255)
    card_code = code(5, 0xb9e0,"""
        lda $67
        cmp #15
        bcc original
        jsr use_card_art
        ldx #0
    copy_line:
        lda card,x
        cmp #255
        beq queued
        sta $0780,x
        inx
        bne copy_line
    queued:
        stx $65
        lda #255
        sta $64
        jmp $ff31
    original:
        jmp $8000
    use_card_art:
        lda $67
        cmp #15
        bcc ordinary_art
        lda #$c8
        sta $e8
        lda #$ca
        sta $e9
        rts
    ordinary_art:
        lda #$48
        sta $e8
        lda #$4a
        sta $e9
        rts
    card:
        .db """ + ','.join(map(str, card)), capacity=290, fill=0)
    edit(14,0xdfc5,b'\x20'+word(0xb9e0),bytes.fromhex('20 00 80'))
    edit(15,0xe754,bytes.fromhex('a5 22'),bytes.fromhex('a5 61'))
    edit(4,0x8d41,b'\x20'+word(card_code.symbols['use_card_art'])+bytes([0xea])*5,bytes.fromhex('a9 48 85 e8 a9 4a 85 e9'))
    font_tiles=pattern_tiles()
    for char, index in FONT_INDEX.items():
        if char==' ':
            continue
        start=0x48*1024+(0x80+index-0x40)*16
        new_chr[start:start+16]=font_tiles[index * 16:index * 16 + 8] + bytes(8)


    loader='''
        cpx #15
        bcs new_objects
        lda $81fe,x
        jmp $8005
    new_objects:
        txa
        sec
        sbc #15
        tax
        ldy #0
    next_ptr:
        lda pointers,x
        sta $72,y
        inx
        inx
        inx
        iny
        cpy #10
        bne next_ptr
        rts
    pointers:
    '''
    for c in (1,0,3,2,4):
        for oper in '<>':
            loader += '.db '+','.join(f'{oper}o{area}_{c}' for area in range(3))+'\n'
    for area, spawns in enumerate(encounters):
        for c in range(5):
            loader += f'o{area}_{c}:\n.db '+','.join(str(row[c]) for row in spawns)+',255\n'
    code(9, 0xba18, loader, capacity=233, fill=0)
    edit(8,0x8002,b'\x4c'+word(0xba18),bytes.fromhex('bd fe 81'))

    if quick_play:
        code(9, 0xbae0, """
            lda #4
            sta $61
            lda #2
            sta $60
            lda #14
            sta $67
            lda #0
            sta $30
            jmp $de5e
        """, capacity=32, fill=0)
        edit(14, 0xc839, b'\x4c' + word(0xbae0), bytes.fromhex('4c ed c8'))

    try:
        tile_count, macroblocks = compile_art(layout, new_chr, layouts)
    except StopIteration as error:
        raise ForgeError('The backdrop exceeds the alternate CHR or metatile budget.') from error
    header = bytearray(binary[:cart.prg_offset])
    header[4], header[5] = 16, 32
    # Keep the original bank aliases used by larger logical selectors.
    original_fixed = program[14 * BANK_BYTES:]
    target = (bytes(header) + b''.join(banks[:14]) + original_fixed
              + b''.join(banks[:13]) + layout + banks[14] + banks[15] + original_chr + new_chr)
    patch = bps.create(binary, target)
    if bps.apply(binary, patch) != target:
        raise ForgeError('The Mighty Final Fight patch did not rebuild the target.')
    return target, patch, {'source_sha256': SOURCE_SHA256, 'target_sha256': rom.inspect(target).sha256,
                           'round': 6, 'areas': len(layouts), 'screens': 11, 'new_tiles': tile_count,
                           'macroblocks': macroblocks, 'encounters': list(map(len, encounters)),
                           'quick_play': quick_play, 'patch_bytes': len(patch)}


def sample(symbol, x, y):
    rivet = (x%16, y%16) in ((2,2),(13,2),(2,13),(13,13))
    brick = int(y%8!=7 and (x+(4 if y//8%2 else 0))%16!=0)
    if symbol=='h': return 1 if y>=22 else (0 if y<12 else 2 if y%4==0 else 0)
    if symbol=='t': return (2 if y in (9,21) else 1) if (y>=23 or x in (7,8,25,26) or (9<=y<=22 and (x+y)%16==0)) else 0
    if symbol=='r': return 1 + int(y in (4,5,26,30)) if y>3 else int(x%16<12)
    if symbol=='T': return 3 if rivet else 2 if (x<5 or x>26 or y%16==1) else 1
    if symbol=='p': return 2 if x%16 in (4,5,11) or y in (3,4,27,29) else 3 if x%16==12 and 8<y<24 else 1
    if symbol=='c': return 3 if rivet or y==5 or y==26 else 1 if x in (4,28) or y in (4,27) else (2 if (x+y)%16 not in (0,1) else 1)
    if symbol=='w': return 2 if 7<x<24 and y in (5,25) else 1 if (6<x<25 and 5<y<25) else brick
    if symbol=='W': return 2 if (y in (7,23) or x%16 in (3,12)) else 1 if 8<y<23 else 0
    if symbol=='d': return 3 if (x>19 and y in (20,21)) else 2 if (x in (3,28) or y in (3,30)) else 1 if 3<=x<=28 else brick
    if symbol=='g': return 3 if 11<x<19 and 12<y<16 else 2 if x%8==1 or y%8==1 else 1
    if symbol=='v': return 1 if y<16 else (2 if y%8 in (1,2) and (x+y)%16<10 else 1)
    if symbol=='s': return 2 if y in (3,4,26) or rivet else 3 if y in (15,16) and (x//4)%2==0 else 1
    raise ValueError(symbol)

def compile_art(page, chr1, layouts):
    # Allocate only art IDs outside the native floor definitions and HUD font.
    used_meta={page[start + k*64 + i] for start,count in ((0xf00,4),(0x1000,4),(0x1100,3)) for k in range(count) for i in range(32,64)}
    used_blocks={page[0x1700 + mid*4 + q] for mid in used_meta for q in range(4)}
    used_tiles={page[0x1b00 + q*256 + bid] for bid in used_blocks for q in range(4)} | set(range(0x80))
    free = iter(t for t in range(256) if t not in used_tiles)
    art, meta, block = {}, {}, {}
    for sym in sorted(set(''.join(row for area in layouts for row in area))):
        metatile = len(meta) + 0xe0
        meta[sym] = metatile
        for q in range(4):
            bx, by = (q % 2) * 16, (q // 2) * 16
            parts = []
            for t in range(4):
                tx, ty = bx + (t % 2) * 8, by + (t // 2) * 8
                pattern=tile([[sample(sym,tx+x,ty+y) for x in range(8)] for y in range(8)])
                if pattern not in art:
                    art[pattern] = next(free)
                parts.append(art[pattern])
            key=(tuple(parts), 1 if sym in 'cpdg' else 2 if sym in 'svr' else 0)
            if key not in block:
                ident=next(x for x in range(0xc0,256) if x not in used_blocks and x not in block.values())
                block[key]=ident
                for t, num in enumerate(parts):
                    page[0x1b00 + t * 256 + ident] = num
                page[0x1f00+ident]=key[1]
            page[0x1700+metatile*4+q]=block[key]
    for area,rows in enumerate(layouts):
        start=0xf00+area*0x100
        for y,row in enumerate(rows):
            for x,char in enumerate(row):
                page[start + x//8*64+y*8+x%8]=meta[char]
    for at in (0xe78,0xea8,0xed8):
        # Dynamically loaded background CHR pair. Keep the original sprite banks.
        a, b = page[at:at + 2]
        page[at:at + 2] = bytes((a | 128, b | 128))
        for pattern,index in art.items():
            off=a*1024+index*16
            chr1[off:off+16]=pattern
    # Palette and contrast fit the same original PPU tile and HUD setup.
    for start in (0xe7c,0xeac,0xedc):
        page[start:start+16]=bytes([0x0f,0x01,0x12,0x22,0x0f,0x07,0x18,0x28,0x0f,0x00,0x10,0x20,0x0f,0x31,0x21,0x15])
    return len(art), len(meta)
