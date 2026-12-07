"""Author native Jungle screens on the reviewed Contra (USA) UxROM revision."""

from itertools import groupby
import struct

from .. import asm, bps, rom, uxrom
from ..project import ForgeError, fields

SOURCE_SHA256 = '26541a5550ee22deeb3d5484e4a96130219b58cff74d068fb1eb6567fa5e5519'
LEVEL_ADDRESS = 0x30
STAGE_ID = 0
LEVEL_BANK = 2
SCREENS = 13
CELLS = 56
TERRAIN_POINTERS, ENEMY_POINTERS = 0x8001, 0xb82b
DATA_START, DATA_END = 0xbd3d, 0xc000
BANK_SWITCH, SELECTORS, ROUTINE = 0xc13f, 0xffd0, 0xf612
ORIGINAL_SWITCH = bytes.fromhex('b9 d0 ff 99 d0 ff 60')


def bank(binary):
    cart = rom.inspect(binary)
    if cart.sha256 != SOURCE_SHA256 or uxrom.count(cart) != 8:
        raise ForgeError('The Contra native adapter requires the reviewed Contra (USA) ROM revision.')
    start = cart.prg_offset + LEVEL_BANK * uxrom.BANK
    return binary[start:start + uxrom.BANK]


def unpack_terrain(section, offset):
    result = []
    while len(result) < CELLS:
        if not 0 <= offset < len(section):
            raise ForgeError('Native screen data ended early.')
        token = section[offset]
        offset += 1
        if token < 0x80:
            result.append(token)
            continue
        count = token & 0x7f
        if count == 0 or offset >= len(section) or section[offset] >= 0x80:
            raise ForgeError('Invalid native screen run.')
        result.extend([section[offset]] * count)
        offset += 1
    if len(result) != CELLS:
        raise ForgeError('Native screen run extends beyond 56 supertiles.')
    return result


def pack_terrain(tiles):
    if not isinstance(tiles, list) or len(tiles) != CELLS or any(type(n) is not int or not 0 <= n <= 0x54 for n in tiles):
        raise ForgeError('Each Jungle screen needs 56 resident supertile IDs from 0 to $54.')
    result = bytearray()
    for tile, run in groupby(tiles):
        count = sum(1 for _ in run)
        result.extend([0x80 | count, tile] if count > 2 else [tile] * count)
    return bytes(result)


def unpack_enemies(section, offset):
    enemies = []
    while 0 <= offset < len(section) and len(enemies) <= 24:
        if section[offset] == 0xff:
            return enemies
        row = section[offset:offset + 3]
        if len(row) != 3:
            break
        enemies.append(list(row))
        offset += 3
    raise ForgeError('Native enemy data lacked a supported terminator.')


def pack_enemies(enemies):
    if (not isinstance(enemies, list) or len(enemies) > 12
            or any(not isinstance(row, list) or len(row) != 3 or any(type(n) is not int for n in row)
                   or not 0 <= row[0] < 0xff or not 0 <= row[1] <= 0x3f or not 0 <= row[2] <= 0xff
                   for row in enemies)
            or any(right[0] <= left[0] for left, right in zip(enemies, enemies[1:]))):
        raise ForgeError('Use up to 12 native [X, type, packed Y/attributes] spawns ordered by distinct X positions.')
    return bytes(value for row in enemies for value in row) + b'\xff'


def pointer_offset(table, screen):
    return table - 0x8000 + screen * 2


def extract(binary, screens):
    section = bank(binary)
    if (not isinstance(screens, list) or not screens or len(screens) > SCREENS
            or any(type(screen) is not int or not 0 <= screen < SCREENS for screen in screens)
            or len(set(screens)) != len(screens)):
        raise ForgeError('Select distinct Jungle screen IDs from 0 to 12.')
    rows = []
    for screen in screens:
        terrain = struct.unpack_from('<H', section, pointer_offset(TERRAIN_POINTERS, screen))[0] - 0x8000
        enemies = struct.unpack_from('<H', section, pointer_offset(ENEMY_POINTERS, screen))[0] - 0x8000
        rows.append({'screen': screen, 'tiles': unpack_terrain(section, terrain),
                     'enemies': unpack_enemies(section, enemies)})
    return {'source_sha256': SOURCE_SHA256, 'stage_id': STAGE_ID, 'screens': rows}


def build(binary, spec):
    section = bytearray(bank(binary))
    fields(spec, 'source_sha256 stage_id screens', 'Contra native stage')
    rows = spec['screens']
    if (spec['source_sha256'] != SOURCE_SHA256 or type(spec['stage_id']) is not int or spec['stage_id'] != STAGE_ID
            or not isinstance(rows, list) or not 1 <= len(rows) <= SCREENS):
        raise ForgeError('Supply authored screens for the reviewed native Jungle stage ID 0.')
    for row in rows:
        fields(row, 'screen tiles enemies', 'Native screen')
    originals = extract(binary, [row['screen'] for row in rows])['screens']
    space = DATA_START
    changed = []
    for row, original in zip(rows, originals):
        screen = row['screen']
        for key, table, encode in (('tiles', TERRAIN_POINTERS, pack_terrain), ('enemies', ENEMY_POINTERS, pack_enemies)):
            if row[key] == original[key]:
                continue
            packed = encode(row[key])
            index = space - 0x8000
            end = space + len(packed)
            if end > DATA_END or section[index:index + len(packed)] != b'\xff' * len(packed):
                raise ForgeError('The authored screens exceed reviewed padding in the alternate PRG bank.')
            section[index:index + len(packed)] = packed
            struct.pack_into('<H', section, pointer_offset(table, screen), space)
            changed.append({'screen': screen, 'data': key, 'cpu_address': space, 'encoded_bytes': len(packed)})
            space = end
    if not changed:
        raise ForgeError('Change native terrain or enemies in at least one screen.')
    target = install_bank_set(binary, bytes(section))
    patch = bps.create(binary, target)
    if bps.apply(binary, patch) != target:
        raise ForgeError('Native stage BPS round-trip failed.')
    return target, patch, {'source_sha256': SOURCE_SHA256, 'target_sha256': rom.inspect(target).sha256,
                           'level_counter': LEVEL_ADDRESS, 'stage_id': STAGE_ID, 'logical_bank': LEVEL_BANK,
                           'physical_bank': 8 + LEVEL_BANK, 'changes': changed, 'patch_bytes': len(patch)}


def install_bank_set(binary, section):
    cart = rom.inspect(binary)
    expanded, first = uxrom.expand(binary, b'\xff')
    updated = bytearray(expanded)
    alt = first + LEVEL_BANK
    alt_offset = cart.prg_offset + alt * uxrom.BANK
    updated[alt_offset:alt_offset + uxrom.BANK] = section
    last = rom.inspect(updated)
    fixed = cart.prg_offset + uxrom.address_to_offset(last, 0xc000)
    source = f'''
        php
        cpy #{LEVEL_BANK}
        bne ordinary
        lda ${LEVEL_ADDRESS:02x}
        cmp #{STAGE_ID}
        bne ordinary
        lda #{alt}
        sta alt_select
        plp
        lda #{LEVEL_BANK}
        rts
    ordinary:
        plp
        lda ${SELECTORS:04x},y
        sta ${SELECTORS:04x},y
        rts
    alt_select:
        .db {alt}
    '''
    routine = asm.assemble(source, origin=ROUTINE).code
    site, cave = (fixed + address - 0xc000 for address in (BANK_SWITCH, ROUTINE))
    if updated[site:site + len(ORIGINAL_SWITCH)] != ORIGINAL_SWITCH or updated[cave:cave + len(routine)] != b'\xff' * len(routine):
        raise ForgeError('The reviewed bank switch or fixed-bank padding differs.')
    updated[site:site + 3] = asm.assemble(f'jmp ${ROUTINE:04x}', origin=BANK_SWITCH).code
    updated[cave:cave + len(routine)] = routine
    return bytes(updated)
