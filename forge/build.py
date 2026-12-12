"""Compile a Forge project and reopen a matching Forge cartridge."""

import json
import struct
from pathlib import Path

from . import engines
from .asm import assemble
from .graphics import pattern_tiles
from .project import HEIGHT, ForgeError, validate

COMMON = Path(__file__).with_name('common.asm')
HEAD_PREFIX = b'NES\x1a\x02\x01'
PRG_LENGTH = 32768
SOURCE_OFFSET = 0x4000
MAGIC = b'NESFORGE:1\0'


def header(project):
    tall = project.get('room_height', HEIGHT) > HEIGHT
    return HEAD_PREFIX + bytes([0 if tall else 1]) + bytes(9)


def runtime_source(project):
    engine = engines.get(project.get('engine', 'room'))
    return '\n'.join((COMMON.read_text(encoding='utf-8'),
                      engine.RUNTIME.read_text(encoding='utf-8'),
                      engine.make_data(project)))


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
    assembly = assemble(runtime_source(project), prefer_zero_page=False)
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
