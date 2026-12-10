"""Compile a Forge project and reopen a matching Forge cartridge."""

import json
import struct
from pathlib import Path

from .asm import assemble
from .graphics import FONT_INDEX, pattern_tiles
from .project import CELLS, HEIGHT, THEMES, WIDTH, ForgeError, validate

RUNTIME = Path(__file__).with_name('runtime.asm')
HEAD_PREFIX = b'NES\x1a\x02\x01'
PRG_LENGTH = 32768
SOURCE_OFFSET = 0x4000
MAGIC = b'NESFORGE:1\0'
GAME_TILE = dict(zip(CELLS, (1, 5, 1, 21, 9, 13, 25)))


def header(project):
    tall = project.get('room_height', HEIGHT) > HEIGHT
    return HEAD_PREFIX + bytes([0 if tall else 1]) + bytes(9)


def line(name, content):
    return byte_list(name, (FONT_INDEX[char] for char in content.center(32)))


def byte_list(name, values):
    return f'{name}:\n.byte ' + ','.join(str(v) for v in values)


def make_data(project):
    rooms = project['rooms']
    width = project.get('room_width', WIDTH)
    height = project.get('room_height', HEIGHT)
    blocks = [f'room_width = {width}', f'room_height = {height}', f'room_cells = {width * height}',
              f'camera_limit = {max(0, width - 15)}', f'camera_limit_y = {max(0, height - 15)}',
              f'room_count = {len(rooms)}', f'digit_zero = {FONT_INDEX["0"]}', f'digit_one = {FONT_INDEX["1"]}']
    for name, text in {
        'title_line': project['title'], 'card_line': 'N E S   F O R G E',
        'mission_line': 'RECOVER THE RELAY CORES', 'cleared_line': 'ALL RELAYS RESTORED!',
        'start_line': 'PRESS START', 'controls_line': 'D-PAD TO MOVE   CORES',
    }.items():
        blocks.append(line(name, text))
    for index, room in enumerate(rooms):
        blocks.append(line(f'name_{index}', f'{index+1:02d}  {room["name"]}'))
        blocks.append(byte_list(f'map_{index}', (GAME_TILE[c] for c in ''.join(room['map']))))
    for table, label in (('name', 'name'), ('maps', 'map')):
        for suffix, operator in (('lo', '<'), ('hi', '>')):
            blocks.append(byte_list(f'{table}_{suffix}', (f'{operator}{label}_{i}' for i in range(len(rooms)))))

    spawns = [''.join(room['map']).index('S') for room in rooms]
    blocks.extend([
        byte_list('row_base', (y * width for y in range(height))),
        byte_list('room_spawn', spawns),
        byte_list('spawn_col', (spawn % width for spawn in spawns)),
        byte_list('spawn_row', (spawn // width for spawn in spawns)),
        byte_list('room_cores', (''.join(r['map']).count('*') for r in rooms)),
        byte_list('room_theme', (list(THEMES).index(r['theme']) for r in rooms)),
        *[byte_list(f'palette_{letter}', (subpalette[i] for theme in THEMES.values() for subpalette in theme))
          for i, letter in enumerate('abc')],
        byte_list('cell_x_lo', (36 + i % width * 16 & 255 for i in range(height * width))),
        byte_list('cell_x_hi', (36 + i % width * 16 >> 8 for i in range(height * width))),
        byte_list('cell_y_lo', (35 + i // width * 16 & 255 for i in range(height * width))),
        byte_list('cell_y_hi', (35 + i // width * 16 >> 8 for i in range(height * width))),
    ])
    return '\n'.join(blocks)


def compile_chr(project):
    validate(project)
    chr = bytearray(pattern_tiles())
    for edit in project.get('tiles', ()):
        encoded = bytes(sum(((pixel >> plane) & 1) << (7 - x) for x, pixel in enumerate(row))
                        for plane in (0, 1) for row in edit['pixels'])
        chr[edit['index'] * 16:(edit['index'] + 1) * 16] = encoded
    return bytes(chr)


def compile_project(project):
    validate(project)
    assembly = assemble(RUNTIME.read_text(encoding='utf-8') + '\n' + make_data(project), prefer_zero_page=False)
    source = json.dumps(project, sort_keys=True, separators=(',', ':')).encode()
    data = MAGIC + struct.pack('<H', len(source)) + source
    if len(assembly.code) > SOURCE_OFFSET or SOURCE_OFFSET + len(data) > PRG_LENGTH - 6:
        raise ForgeError('Project exceeds the NROM program budget.')
    prg = bytearray(b'\xff' * PRG_LENGTH)
    prg[:len(assembly.code)] = assembly.code
    prg[SOURCE_OFFSET:SOURCE_OFFSET + len(data)] = data
    struct.pack_into('<HHH', prg, PRG_LENGTH - 6, *(assembly.symbols[n] for n in ('nmi', 'reset', 'irq')))
    return header(project) + prg + compile_chr(project)


def reopen(rom_bytes):
    offset = 16 + SOURCE_OFFSET
    if (not rom_bytes.startswith(HEAD_PREFIX) or len(rom_bytes) < offset + len(MAGIC)
            or rom_bytes[6] not in (0, 1) or rom_bytes[7:16] != bytes(9)
            or rom_bytes[offset:offset + len(MAGIC)] != MAGIC):
        raise ForgeError('This ROM has no Forge v1 project data. Use the ROM Lab to inspect its cartridge and tiles.')
    offset += len(MAGIC)
    length = int.from_bytes(rom_bytes[offset:offset + 2], 'little')
    try:
        project = json.loads(rom_bytes[offset + 2:offset + 2 + length])
    except (ValueError, UnicodeError, RecursionError) as error:
        raise ForgeError('The embedded project data is damaged.') from error
    if compile_project(project) != rom_bytes:
        raise ForgeError('This ROM differs from its embedded project. Reopening would discard its binary edits.')
    return project
