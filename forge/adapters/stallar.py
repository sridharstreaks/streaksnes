"""Binary-only map extension for the exact Stallar 0.1.0 release."""

import hashlib
import json
import re
import shutil
import struct

from .. import patches, replay, rom
from ..project import ForgeError, fields
from ..resources import ROOT

NAME = 'Stallar'
EXAMPLE = ROOT / 'examples' / 'stallar'
STAGE = EXAMPLE / 'ridge-crossing.json'
BASE_SHA256 = 'b5584e142db178fc356b70d635cb290f250a85569461b5915969617740c551f0'
TARGET_SHA256 = '883551188670aafeaa125714be9bfd170388c937b977fd6e4c5110893805af6b'
VARIANTS = ('base', 'target')

# PRG bank 0 appears at $8000 while the loader consumes these data.
PRG_WINDOW = 0x8000
OPENING = 0x066A
NEXT_SECTION = 0x0A49
TABLE = 0x1363
DESTINATION = 0x1600
BANK_END = 0x2000
HEIGHT = 15
TILES = {'.': 0, '#': 1, '=': 2, '+': 3, '*': 0}


def validate(stage):
    fields(stage, 'title map', 'Stallar extension')
    title, rows = stage['title'], stage['map']
    if not isinstance(title, str) or not re.fullmatch(r'[A-Z0-9]+(?: [A-Z0-9]+)*', title) or len(title) > 24:
        raise ForgeError('Use an uppercase section title of up to 24 letters, digits and spaces.')
    if not isinstance(rows, list) or len(rows) != HEIGHT or not all(isinstance(row, str) for row in rows):
        raise ForgeError('Use 15 rows for a Stallar section.')
    width = len(rows[0])
    if not 8 <= width <= 32 or any(len(row) != width or set(row) - TILES.keys() for row in rows):
        raise ForgeError('Use 8–32 equal-width columns containing . # = + or *.')
    for column in (0, width - 1):
        if ''.join(row[column] for row in rows) != '.' * 12 + '=##':
            raise ForgeError('Give the first and last columns flat ground to match the connecting sections.')
    if sum(row.count('*') for row in rows) > 4:
        raise ForgeError('Use at most four stars in an added section.')
    return stage


def opening_columns(program):
    """Read each column's 15 tile bytes and its variable-size object records."""
    width = program[OPENING]
    offset = OPENING + 1
    columns = []
    for _ in range(width):
        first = offset
        if offset + HEIGHT >= NEXT_SECTION:
            raise ForgeError('The opening section runs past its expected boundary.')
        count = program[offset + HEIGHT]
        offset += HEIGHT + 1
        for _ in range(count):
            if offset + 2 > NEXT_SECTION:
                raise ForgeError('A Stallar object extends past the opening section.')
            kind = program[offset]
            if kind > 4:
                raise ForgeError('Unrecognized Stallar object type.')
            offset += 3 if kind in (1, 2) else 2
        columns.append(program[first:offset])
    if width != 60 or offset != NEXT_SECTION:
        raise ForgeError('The opening section does not match the verified 60-column format.')
    return columns


def encode_columns(rows):
    records = []
    for column in zip(*rows):
        stars = [row for row, cell in enumerate(column) if cell == '*']
        records.append(bytes(TILES[cell] for cell in column) + bytes([len(stars)])
                       + b''.join(bytes((0, row)) for row in stars))
    return records


def check_base(binary):
    cart = rom.inspect(binary)
    if cart.sha256 != BASE_SHA256:
        raise ForgeError('Use the original Stallar 0.1.0 ROM from the linked release. Its SHA-256 must match the adapter.')
    return cart


def build_extension(stage, binary):
    manifest = validate(stage)
    cart = check_base(binary)
    start = cart.prg_offset
    program = binary[start:start + cart.prg_bytes]
    original = opening_columns(program)
    addition = encode_columns(manifest['map'])
    section = bytes([len(original) + len(addition)]) + b''.join(original + addition)
    end = DESTINATION + len(section)
    pointer = struct.pack('<H', PRG_WINDOW + DESTINATION)
    if (end > BANK_END or any(program[DESTINATION:end])
            or program[TABLE:TABLE + 2] != struct.pack('<H', PRG_WINDOW + OPENING)):
        raise ForgeError('The extension does not fit the verified open space in PRG bank 0.')

    revised = bytearray(binary)
    revised[start + TABLE:start + TABLE + 2] = pointer
    revised[start + DESTINATION:start + end] = section
    target = bytes(revised)
    patch = patches.create(binary, target)
    if patches.apply(binary, patch)[0] != target:
        raise ForgeError('BPS verification failed.')
    report = {
        'title': manifest['title'],
        'base_sha256': cart.sha256,
        'target_sha256': hashlib.sha256(target).hexdigest(),
        'opening_columns': len(original),
        'added_columns': len(addition),
        'relocated_prg_offset': DESTINATION,
        'prg_bytes_used': len(section),
        'prg_bytes_available': BANK_END - DESTINATION,
    }
    return binary, target, patch, report


def describe():
    return {
        'name': NAME, 'mapper': 4,
        'manifest': json.loads(STAGE.read_bytes()),
        'legend': '. sky · # soil · = grass · + platform · * star. Use 15 rows.',
        'rom_required': True,
        'rom_label': 'Open Stallar 0.1.0 ROM',
        'rom_url': 'https://github.com/wendelscardua/stallar/releases/tag/0.1.0',
        'build_available': True, 'replay_available': shutil.which('node') is not None,
        'variants': {},
    }


def proof_trace(variant):
    return replay.parse_trace((EXAMPLE / f'{variant}-replay.json').read_bytes())


def proof_receipt():
    return {'base_sha256': BASE_SHA256, 'target_sha256': TARGET_SHA256}


def preview_plan(sha256, stage=None):
    if sha256 != TARGET_SHA256:
        return None
    trace = proof_trace('target')
    frame = next(check['frame'] for check in trace['checks'] if check['label'] == 'Ridge Crossing loaded')
    return {**trace, 'frames': frame,
            'inputs': [event for event in trace['inputs'] if event[0] < frame],
            'checks': [check for check in trace['checks'] if check['frame'] <= frame]}


def verify_proof(binary):
    original, target, _, _ = build_extension(json.loads(STAGE.read_bytes()), binary)
    base_trace, extended_trace = (proof_trace(variant) for variant in VARIANTS)
    shared = base_trace['checks'][:2]
    for base, extended in zip(shared, extended_trace['checks'][:2], strict=True):
        if base['frame'] != extended['frame'] or base['nametable_sha256'] != extended['nametable_sha256']:
            raise ForgeError('The opening screens must match before Ridge Crossing.')
    return {'patch_verified': True, 'shared_checkpoints': len(shared),
            'base': replay.run(original, base_trace), 'target': replay.run(target, extended_trace)}
