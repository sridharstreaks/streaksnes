"""Build the eight-screen Switchyard Relay insertion for the USA cartridge."""

import hashlib
import struct

from .. import prg, rom
from ..project import ForgeError
from ..resources import ROOT

EXAMPLE = ROOT / 'examples' / 'batman'
STAGE = EXAMPLE / 'switchyard-relay.json'
TARGET_SHA256 = '019f691940606873e834be6c8ffc1a6b07f7ea82ff40cf75b06ea05bbb8d64e3'
ENGINE_SHA256 = '66fcecfafad7a969c574cf30cf89bf296fdaab581d026c13ab8542949155a63d'
SCREENS = 8
WIDTH = SCREENS * 8
HEIGHT = 15
SOLID = '#P='
TILES = {'.': (0x1b, 0), '#': (0x0e, 5), 'P': (0x0b, 5), '=': (0x0d, 5),
         'g': (0x22, 10), 'u': (0x20, 10), 'w': (0x1e, 0), 'l': (0x28, 10),
         'i': (0x29, 10), 's': (0x24, 5)}

# World X, native action, direction flags, initialization state, and Y adjustment.
ACTORS = ((0x1a0, 9, 0, 1, -1), (0x260, 5, 0, 3, -1), (0x2d8, 10, 0x40, 3, 7),
          (0x378, 7, 0, 5, -1), (0x488, 9, 0, 1, -1), (0x560, 5, 0, 3, -1),
          (0x668, 10, 0, 3, -1), (0x6e8, 7, 0, 5, -1), (0x7a8, 9, 0, 1, -1))

# Each entry points into the dispatch table at the start of the original assembly in examples/batman.
HOOKS = ((0x1de83,), (0x1dc75,), (0x8dc0, 0x1df42), (0x8dc5, 0x1df47),
         (0x8c79,), (0x8195, 0x8c7e), (0x81a0,), (0x1e131, 0x1e1ed),
         (0x87f4, 0x8fae), (0x87fc, 0x8fb3), (0x1e139, 0x1e1f5),
         (0xec23,), (0xec28,), (0xec2d,))
CODE_OFFSET = 0x1f73b
MAP_OFFSET = 0x1f850
ATTR_OFFSET = MAP_OFFSET + 9 * 120
ORDER_OFFSET = ATTR_OFFSET + 9 * 64
POINTER_OFFSET = ORDER_OFFSET + 64
ENCOUNTER_OFFSET = POINTER_OFFSET + len(ACTORS) * 2
ENTRY_FRAME = 3734


def surface(rows, column):
    return next((height for height in range(9, HEIGHT) if rows[height][column] in SOLID), None)


def validate_map(rows, *, actors=ACTORS, tall=False):
    if not isinstance(rows, list) or len(rows) != HEIGHT or any(not isinstance(row, str) or len(row) != WIDTH or set(row) - TILES.keys()
                                  for row in rows):
        raise ForgeError('Use 15 rows of 64 cells with the symbols listed for Switchyard Relay.')
    if not tall and any(set(row).intersection(SOLID) for row in rows[:9]):
        raise ForgeError('Place solid tiles in rows 10–15 to leave room for jumps.')
    if any(surface(rows, column) != 12 for column in range(4)):
        raise ForgeError('Keep the first four columns open above their row 13 floor.')
    if any(surface(rows, column) != 11 for column in range(60, 64)):
        raise ForgeError('Keep the last four columns open above their row 12 exit floor.')
    if any(surface(rows, x // 32) not in (9, 10, 11, 12) for x, *_ in actors):
        raise ForgeError('Keep a floor in rows 10–13 below each enemy start.')
    return rows


def encode(rows, actors=ACTORS):
    tiles, attributes = bytearray(), bytearray()
    for screen in range(SCREENS):
        packed = bytearray(64)
        for y, row in enumerate(rows):
            for x, marker in enumerate(row[screen * 8:(screen + 1) * 8]):
                tile, palette = TILES[marker]
                tiles.append(tile)
                packed[y // 2 * 8 + x] |= palette << (y % 2 * 4)
        attributes.extend(packed)

    # The scroll engine samples a neighboring vertical screen as it streams each column.
    # All rows above and below the traversal use the ninth, empty, screen.
    order = bytes([8] * 8 + list(range(SCREENS)) + [8] * 48)
    pointers, records = bytearray(), bytearray()
    for x, action, direction, state, floor_offset in actors:
        y = (surface(rows, x // 32) - 1) * 16 + floor_offset
        address = 0xe000 + (ENCOUNTER_OFFSET % 0x2000) + len(records)
        pointers.extend(struct.pack('<H', address))
        records.extend((x // 16, 0x10 + y // 16, x // 256, x % 256, 1, y, direction, 0, action, state, 0))
    return bytes(tiles) + bytes(120) + attributes + bytes(64) + order + pointers + records


def install(source, cart, stage, actors=ACTORS):
    code = bytes.fromhex((EXAMPLE / 'switchyard-relay.hex').read_text(encoding='ascii'))
    payload = encode(stage['map'], actors)
    changes = [(CODE_OFFSET, code), (MAP_OFFSET, payload)]
    for index, offsets in enumerate(HOOKS):
        address = code[2 * index:2 * index + 2]
        if index == 0:
            hook = b'\x4c' + address + b'\xea\xea'
        elif index == 1:
            hook = b'\x4c' + address + b'\xea'
        else:
            hook = b'\x20' + address
        changes.extend((offset, hook) for offset in offsets)

    edits = []
    for offset, data in changes:
        for part in range(0, len(data), 256):
            chunk = data[part:part + 256]
            start = cart.prg_offset + offset + part
            before = source[start:start + len(chunk)]
            edits.append({'offset': offset + part, 'before': before.hex(), 'after': chunk.hex()})
    result = prg.edit(source, {'source_sha256': cart.sha256, 'edits': edits})
    if not matches(result, rom.inspect(result)):
        raise ForgeError('The Relay layout does not match the verified cartridge structure.')
    return result


def matches(source, cart):
    base = bytearray(source)
    for offset, size in ((MAP_OFFSET, SCREENS * 120), (ATTR_OFFSET, SCREENS * 64),
                         (ENCOUNTER_OFFSET, len(ACTORS) * 11)):
        start = cart.prg_offset + offset
        base[start:start + size] = bytes(size)
    return hashlib.sha256(base).hexdigest() == ENGINE_SHA256


def entry_plan(digest, boot_inputs):
    inputs = list(boot_inputs)
    for frame in range(1000, ENTRY_FRAME):
        time = frame - (1000 if frame < 1280 else 1280)
        mask = 128 | (1 if time % 48 < 20 else 0) | (2 if time % 10 < 4 else 0)
        if inputs[-1][1] != mask:
            inputs.append([frame, mask])
    return {'version': 2, 'rom_sha256': digest, 'frames': ENTRY_FRAME, 'inputs': inputs,
            'checks': [{'frame': ENTRY_FRAME, 'label': 'Switchyard Relay entered from the original street',
                        'memory': [[0x0100, 0x80], [0xe8, 0], [0xd3, 0], [0xd4, 103], [0xb7, 8], [0xbe, 2]]}]}
