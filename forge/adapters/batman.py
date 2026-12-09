"""Revision-matched native terrain edits for Batman's first street screen."""

import hashlib
import json
import re
import shutil

from .. import bps, patches, prg, replay, rom
from ..project import ForgeError, fields
from ..resources import ROOT
from . import batman_art, batman_design, batman_relay

NAME = 'Batman: The Video Game'
EXAMPLE = ROOT / 'examples' / 'batman'
STAGE = batman_relay.STAGE
BASE_SHA256 = 'b309ba13d978ce2cc12bc0878886cc1560b8eacbff55015e56aa7f3609f8cfec'
TARGET_SHA256 = 'f21bca79337452869cd9a617fc6922b90de0be64dc38adf4b30beee81d3173b6'
ENGINE_SHA256 = 'da779f79eaacf0043d57a61878fd16223b3a0f93bf30bd9dfd5c808ffe70a6f4'
VARIANTS = ('base', 'target', 'relay')
STREET_MAP = 0x10907
STREET_ATTRIBUTES = 0x14000
TERRAIN = {'#': 0x0b, '=': 0x0d}
# Verified boot inputs. Gameplay begins after the splash and title.
INPUTS = [[312, 8], [324, 0], [700, 8], [712, 0], [800, 8], [812, 0]]
ENTRY = 1000
BRIEF = ('Design an eight-screen switchyard between the first street and the next area. '
         'Use stepped platforms, varied overhead structures and a clear exit, with room for the native encounters.')


def validate(stage):
    generated = isinstance(stage, dict) and 'design' in stage
    fields(stage, 'title map design' if generated else 'title map', 'Batman stage plan')
    title, rows = stage['title'], stage['map']
    if not isinstance(title, str) or not re.fullmatch(r'[A-Za-z0-9]+(?: [A-Za-z0-9]+)*', title) or len(title) > 24:
        raise ForgeError('Use a stage title of up to 24 letters, digits and spaces.')
    if generated:
        return batman_design.validate(stage)
    if full_area(stage):
        batman_relay.validate_map(rows)
        return stage
    if not isinstance(rows, list) or len(rows) != 15 or any(
            not isinstance(row, str) or len(row) != 8 or set(row) - {'.', '#', '='} for row in rows):
        raise ForgeError('Use 15 map rows of eight cells each. Use . # or =.')
    if any(marker != '.' and (y not in range(8, 12) or x not in range(4, 7))
           for y, row in enumerate(rows) for x, marker in enumerate(row)):
        raise ForgeError('Edit rows 9–12, columns 5–7. The spawn, exits and floor must stay open.')
    if not any('#' in row for row in rows):
        raise ForgeError('Include at least one platform top (#).')
    for y, row in enumerate(rows):
        for x, marker in enumerate(row):
            if marker == '=' and (y == 0 or rows[y - 1][x] not in TERRAIN):
                raise ForgeError('Place each platform support directly below a platform tile.')
    return stage


def full_area(stage):
    rows = stage['map']
    return bool(isinstance(rows, list) and rows and isinstance(rows[0], str) and len(rows[0]) == batman_relay.WIDTH)


def planning_context():
    return {
        'game': NAME,
        'map': '15 strings of exactly 64 characters. Positions below are one-based.',
        'symbols': {'.': 'open', '#': 'solid walkway', 'P': 'platform top', '=': 'support',
                    'g': 'green beam', 'u': 'beam end', 'w': 'brickwork', 'l': 'lamp top', 'i': 'lamp base', 's': 'panel'},
        'constraints': [
            'Solid tiles # P = start in row 10 at the earliest. Each row is 16 pixels tall.',
            'First four columns need their highest solid tile at row 13. Last four columns need it at row 12.',
            'Columns 14,20,23,28,37,44,52,56,62 need their highest solid tile in rows 10–13 for enemies.',
            'Keep a traversable left-to-right route with low steps. Use sparse decoration and varying platform heights.',
        ],
    }


design_context = batman_design.design_context
validate_design = batman_design.validate_plan
tiled_map = batman_design.tiled_map


def generate_stage(brief, plan, *, variation):
    return batman_design.create(brief, plan, variation=variation)


def build_extension(stage, binary):
    cart = rom.inspect(binary)
    if cart.sha256 != BASE_SHA256:
        raise ForgeError('Open the supported original Batman: The Video Game (USA) ROM.')
    stage = validate(stage)
    if 'design' in stage:
        design = stage['design']
        actors = batman_design.native_encounters(design)
        relay = batman_relay.install(binary, cart, stage, actors)
        target = batman_art.install(relay, cart, design['theme'])
        return finish_build(stage, binary, target, {
            'added_screens': batman_relay.SCREENS, 'encounters': len(actors),
            'theme': design['theme'], 'rooms': ['wall-jump shaft', *design['rooms']],
            'room_focus': design.get('focus'),
            'new_background_tiles': len(batman_art.PANEL_TILES),
            'completion_scope': 'wall-jump route and return to the campaign',
        }, append_from=cart.chr_offset)
    if full_area(stage):
        target = batman_relay.install(binary, cart, stage)
        return finish_build(stage, binary, target, {'added_screens': batman_relay.SCREENS,
                                                   'encounters': len(batman_relay.ACTORS),
                                                   'completion_scope': 'expansion and return to the campaign'})
    tiles_at = cart.prg_offset + STREET_MAP
    attrs_at = cart.prg_offset + STREET_ATTRIBUTES
    original = binary[tiles_at:tiles_at + 120]
    original_attributes = binary[attrs_at:attrs_at + 64]
    tiles, attrs = bytearray(original), bytearray(original_attributes)
    for y, row in enumerate(stage['map']):
        for x, marker in enumerate(row):
            if marker not in TERRAIN:
                continue
            tiles[y * 8 + x] = TERRAIN[marker]
            packed = (y // 2) * 8 + x
            shift = (y % 2) * 4
            attrs[packed] = (attrs[packed] & ~(0x0f << shift)) | (0x05 << shift)
    edits = [
        {'offset': offset, 'before': before.hex(), 'after': after.hex()}
        for offset, before, after in (
            (STREET_MAP, original, tiles), (STREET_ATTRIBUTES, original_attributes, attrs))
    ]
    target = prg.edit(binary, {'source_sha256': BASE_SHA256, 'edits': edits})
    return finish_build(stage, binary, target, {'edited_screens': 1, 'completion_scope': 'opening street route'})


def finish_build(stage, binary, target, details, *, append_from=None):
    patch = bps.create(binary, target, append_from=append_from)
    if patches.apply(binary, patch)[0] != target:
        raise ForgeError('BPS verification failed.')
    return binary, target, patch, {
        'title': stage['title'], 'base_sha256': BASE_SHA256, 'target_sha256': hashlib.sha256(target).hexdigest(),
        **details,
    }


def preview_plan(digest, stage=None):
    if stage is not None and full_area(stage):
        return batman_relay.entry_plan(digest, INPUTS)
    return {'version': 2, 'rom_sha256': digest, 'frames': ENTRY, 'inputs': INPUTS,
            'checks': [{'frame': ENTRY, 'label': 'Opening street loaded', 'memory': [[0xd0, 1], [0xd3, 0], [0xe8, 0]]}]}


def supports_completion(stage):
    return True


def completion_profile(binary, cart):
    generated = batman_art.remove(binary, cart)
    if generated is not None and batman_relay.matches(generated, rom.inspect(generated)):
        entry = batman_relay.entry_plan(cart.sha256, INPUTS)
        entry['inputs'].append([entry['frames'], 128])
        entry['frames'] += 350
        entry['checks'] = [{'frame': entry['frames'], 'label': 'Reached the new wall-jump shaft',
                            'memory': [[0x0100, 0x80], [0xe8, 0], [0xd3, 0], [0xd4, 215], [0xd1, 175], [0xbe, 2]]}]
        return {'entry': entry, 'relay': True, 'generated': True}
    if batman_relay.matches(binary, cart):
        return {'entry': batman_relay.entry_plan(cart.sha256, INPUTS), 'relay': True}
    # The guard covers the exact executable, art and every unrelated map region.
    base = bytearray(binary)
    for at, size in ((STREET_MAP, 120), (STREET_ATTRIBUTES, 64)):
        first = cart.prg_offset + at
        base[first:first + size] = bytes(size)
    if hashlib.sha256(base).hexdigest() != ENGINE_SHA256:
        raise ForgeError('Use the original USA Batman ROM or a street build from this adapter.')
    return {'entry': preview_plan(cart.sha256)}


def proof_receipt():
    return {'base_sha256': BASE_SHA256, 'target_sha256': TARGET_SHA256, 'relay_sha256': batman_relay.TARGET_SHA256}


def verify_proof(binary):
    from .. import completion
    _, target, _, report = build_extension(json.loads(STAGE.read_bytes()), binary)
    result = completion.run(target, 'batman')
    if result['status'] != 'verified':
        raise ForgeError('Could not verify the Switchyard Relay campaign return.')
    return {'patch_verified': True, 'build': report, 'target': replay.run(target, result['replay'])}


def describe():
    return {
        'name': NAME, 'mapper': 4, 'manifest': json.loads(STAGE.read_bytes()),
        'legend': '15 rows × 64 cells. . open · # walkway · P platform · = support · g/u beams · w brick · l/i lamp · s panel.',
        'rom_required': True, 'rom_label': 'Open the original Batman USA ROM', 'build_available': True,
        'replay_available': shutil.which('node') is not None, 'completion_profile': 'batman', 'variants': {},
        'planning_brief': BRIEF,
        'generation_brief': batman_design.DEFAULT_BRIEF if shutil.which('node') else None,
    }
