"""Insert an original Stage 1 side area into the supported Mitsume translation."""

import hashlib
import json
import re
import shutil

from .. import bps, patches, prg, replay, rom
from ..project import ForgeError, fields
from ..resources import ROOT
from . import mitsume_art, mitsume_review

NAME = 'Mitsume ga Tooru'
EXAMPLE = ROOT / 'examples' / 'mitsume'
STAGE = EXAMPLE / 'moonwell-trials.json'
BASE_SHA256 = '940c816e467632a0df76606825dc57465063dffa94c6182b65eb92ebfbbdeaa9'
TARGET_SHA256 = '2aef63b73473fb284ce6e18332617220c2c87eb3107da1434efabfad9b7077e7'
MOONWELL_SHA256 = 'a9b504bde51f55ccc0e8cfa8dd70b75b4a8a4a070d09de32f174f8bd8e8e6059'
PASSAGE_SHA256 = '1ae2fbf0d86bdaf4f2124f2bead51f704637b5586d131f7fc0c8bd3870157ae5'
WARDEN_SHA256 = 'fb9d1a6ac56069ac2f6706d44895b308cb421098a53752961a28dd43000dac21'
TRIALS_SHA256 = 'e02e5f9297f3a6c55a95839a20631f0000e829acb74bb41a0302757a9491808f'
VARIANTS = ('base', 'target', 'moonwell', 'passage', 'warden', 'trials')
SCENE = 0x39
ENTRY = 696

# PRG-relative offsets in the supported revision. The auxiliary scene uses the
# original Stage 1 tile sets and object engine with independently authored data.
SCENE_ENGINE = 0x1F940
SCREEN_STORE = 0x16C08
FOES = {'.': None, 't': (0x35, 0x1B), 'f': (0x48, 0x14)}
HOOKS = (
    (0x1E28F, 'a000b1d0', '2040f9ea'),  # Read scene record.
    (0x1E303, 'a000b1d2', '2053f9ea'),  # Read room and graphics pointers.
    (0x1C6CC, 'a9022011d8', '4c66f9eaea'),  # Dispatch scene behavior.
    (0x08CCA, 'a641e88683', '207ef9eaea'),  # Route opening -> bonus -> second section.
    (0x0433A, 'a90085418583', '2090f9eaeaea'),  # Hold Select for a direct preview.
)
MOONWELL_HOOKS = (
    *HOOKS[:3],
    (0x08CCA, 'a641e88683', '2087f9eaea'),
    (0x0433A, 'a90085418583', '2099f9eaeaea'),
    (0x1D263, '20bdd5', '20a6f9'),  # Air jump.
    (0x1D27F, 'a9008568', '20cbf9ea'),  # Landing resets air jump.
    (0x1C802, '9d5806', '20daf9'),  # Initialize custom actor health.
    (0x1C4AD, 'bd58061048', '4cfef9eaea'),  # Enemy and boss updates.
    (0x1C5F5, '4c69e5', '4ca4fa'),  # Custom sprites at native positions.
    (0x1F1C3, '8d0180', '20edfa'),  # Custom sprites use their own CHR bank.
)
MOONWELL_FOES = {'t': (0x35, 0x1B, 0), 'f': (0x20, 0x14, 3), 'b': (0x4F, 0x19, 0)}
PASSAGE_HOOKS = (
    (0x1E28F, 'a000b1d0', '2040f9ea'),
    (0x1E303, 'a000b1d2', '205ef9ea'),
    (0x1C619, '2025d9', '2078f9'),
    (0x1C6CC, 'a9022011d8', '4c85f9eaea'),
    (0x08CCA, 'a641e88683', '20b1f9eaea'),
    (0x0433A, 'a90085418583', '20c3f9eaeaea'),
    (0x1D263, '20bdd5', '20d0f9'),
    (0x1D27F, 'a9008568', '20f3f9ea'),
    (0x1C802, '9d5806', '2006fa'),
    (0x1C4AD, 'bd58061048', '4c1dfaeaea'),
    (0x1C5F5, '4c69e5', '4ce9fa'),
    (0x03ABC, 'b940062902', '4c17fbeaea'),
)
WARDEN_HOOKS = (
    *PASSAGE_HOOKS,
    (0x1C4A2, '200080', '203afb'),  # Use the Warden's movement in its arena.
    (0x1E5B6, '4cd3e5', '4cacfb'),  # Draw the Warden from its own metasprite.
    (0x1F1C3, '8d0180', '2045fc'),  # Select the expanded CHR bank in the arena.
)
TRIALS_HOOKS = (
    *PASSAGE_HOOKS[:3],
    (0x1C6CC, 'a9022011d8', '4c89f9eaea'),
    (0x08CCA, 'a641e88683', '20b5f9eaea'),
    (0x0433A, 'a90085418583', '20c7f9eaeaea'),
    (0x1D263, '20bdd5', '20d4f9'),
    (0x1D27F, 'a9008568', '20f7f9ea'),
    (0x1C802, '9d5806', '200afa'),
    (0x1C4AD, 'bd58061048', '4c32faeaea'),
    (0x1C5F5, '4c69e5', '4c26fb'),
    (0x03ABC, 'b940062902', '4c72fbeaea'),
    (0x1C4A2, '200080', '20bafb'),
    (0x1E5B6, '4cd3e5', '4c3afc'),
    (0x1F1C3, '8d0180', '20d8fc'),
)
PASSAGE_FOES = {
    't': (0x35, 0x1B, 0), 's': (0x4F, 0x19, 0), 'b': (0x4F, 0x19, 0),
    'j': (0x18, 0x1A, 0), 'w': (0x1A, 0x1B, 4),
}
TRIALS_FOES = {**PASSAGE_FOES, 'g': (0x35, 0x1B, 0x80), 'b': (0x4F, 0x19, 0x80)}
PASSAGE_ENGINES = {
    None: ('passage-engine.bin', PASSAGE_HOOKS, PASSAGE_FOES),
    'warden': ('warden-engine.bin', WARDEN_HOOKS, PASSAGE_FOES),
    'trials': ('trials-engine.bin', TRIALS_HOOKS, TRIALS_FOES),
}
REVIEW_REPLAYS = {
    WARDEN_SHA256: 'moonwell-warden-replay.json',
    TRIALS_SHA256: 'moonwell-trials-replay.json',
}


def validate(stage):
    revised = isinstance(stage, dict) and 'revision' in stage
    fields(stage, 'title map revision' if revised else 'title map', 'Mitsume extension')
    title, rows = stage['title'], stage['map']
    if not isinstance(title, str) or not re.fullmatch(r'[A-Za-z0-9]+(?: [A-Za-z0-9]+)*', title) or len(title) > 24:
        raise ForgeError('Use a Mitsume area title of up to 24 letters, digits and spaces.')
    if not isinstance(rows, list) or len(rows) not in (9, 27) or not all(isinstance(row, str) for row in rows):
        raise ForgeError('Use nine rows for a single area or 27 rows for Moonwell Passage.')
    if revised:
        revision = stage['revision']
        if revision not in ('warden', 'trials') or len(rows) != 27:
            raise ForgeError('Use the warden or trials revision with a 27-row Moonwell Passage map.')
        return {**validate_passage(title, rows, revised_encounters=revision == 'trials'), 'revision': revision}
    if len(rows) == 27:
        return validate_passage(title, rows)
    if len(rows[0]) == 64:
        return validate_moonwell(title, rows)
    terrain = [row.split() for row in rows[:8]]
    if any(len(row) != 24 or any(not re.fullmatch(r'[0-9a-fA-F]{2}', tile) or int(tile, 16) > 0x98
                                 for tile in row) for row in terrain):
        raise ForgeError('Use 24 metatile IDs from 00 through 98 on each terrain row.')
    if any(tile != '00' for tile in terrain[-1]):
        raise ForgeError('Use 00 across the last terrain row for the HUD boundary.')
    foes = rows[-1].strip()
    if len(foes) != 24 or set(foes) - FOES.keys() or sum(foe != '.' for foe in foes) > 8:
        raise ForgeError('Use 24 enemy markers (. t f) and a maximum of eight enemies.')
    return {'title': title, 'map': [' '.join(row).lower() for row in terrain] + [foes]}


def validate_moonwell(title, rows):
    symbols = set(mitsume_art.SYMBOLS.replace(' ', '_'))
    if any(len(row) != 64 or set(row) - symbols for row in rows[:8]):
        raise ForgeError('Use 64 Moonwell terrain symbols per row.')
    if rows[7] != '_' * 64:
        raise ForgeError('Keep the bottom Moonwell row empty for the HUD.')
    enemies = rows[8]
    if len(enemies) != 64 or set(enemies) - {*MOONWELL_FOES, '.'} or 64 - enemies.count('.') > 31:
        raise ForgeError('Use 64 enemy markers and at most 31 placements.')
    if enemies.count('b') != 1 or enemies.find('b') < 56:
        raise ForgeError('Place one Keeper (b) in the final Moonwell screen to open the exit.')
    return {'title': title, 'map': list(rows)}


def validate_passage(title, rows, *, revised_encounters=False):
    formatted = []
    courtyard = 'tsgb' if revised_encounters else 'tb'
    for section, (last_tile, species) in enumerate(((0x98, 'ts'), (0x65, 'jw'), (0x98, courtyard))):
        start = section * 9
        terrain = [row.lower().split() for row in rows[start:start + 8]]
        if any(len(row) != 64 or any(not re.fullmatch('[0-9a-f]{2}', tile) or int(tile, 16) > last_tile
                                     for tile in row) for row in terrain):
            raise ForgeError(f'Section {section + 1} needs eight rows of 64 metatile IDs from 00 to {last_tile:02x}.')
        if any(tile != '00' for tile in terrain[-1]):
            raise ForgeError(f'Keep the last terrain row empty in section {section + 1}.')
        foes = rows[start + 8].strip()
        if len(foes) != 64 or set(foes) - set('.' + species) or len(foes) - foes.count('.') > 31:
            raise ForgeError(f'Use 64 encounter markers (. {species}) and up to 31 actors in section {section + 1}.')
        if section == 2 and (foes.count('b') != 1 or foes.index('b') < 56):
            raise ForgeError('Place the Keeper once in the last courtyard screen.')
        formatted.extend([' '.join(row) for row in terrain] + [foes])
    return {'title': title, 'map': formatted}


def apply_prg(binary, hooks, regions):
    edits = [{'offset': offset, 'before': before, 'after': after} for offset, before, after in hooks]
    for offset, payload in regions:
        for start in range(0, len(payload), 256):
            chunk = payload[start:start + 256]
            edits.append({'offset': offset + start, 'before': 'ff' * len(chunk), 'after': chunk.hex()})
    return prg.edit(binary, {'source_sha256': BASE_SHA256, 'edits': edits})


def build_lantern(stage, binary):
    rows = [bytes.fromhex(row) for row in stage['map'][:8]]
    screens = b''.join(row[start:start + 8] for start in (0, 8, 16) for row in rows)
    encounters = bytearray()
    for column, marker in enumerate(stage['map'][-1]):
        if FOES[marker] is not None:
            kind, y = FOES[marker]
            encounters.extend((kind, 0x11 + column * 2, y, 0))
    encounters.extend(b'\xff\0\0\0')
    engine = (EXAMPLE / 'lantern-engine.bin').read_bytes() + encounters
    return apply_prg(binary, HOOKS, ((SCENE_ENGINE, engine), (SCREEN_STORE, screens))), 3


def build_moonwell(stage, binary, cart):
    indices = {symbol: index for index, symbol in enumerate(mitsume_art.SYMBOLS.replace(' ', '_'))}
    rows = [bytes(indices[symbol] for symbol in row) for row in stage['map'][:8]]
    screens = b''.join(row[start:start + 8] for start in range(0, 64, 8) for row in rows)
    actors = bytearray()
    for column, marker in enumerate(stage['map'][8]):
        if marker != '.':
            kind, y, argument = MOONWELL_FOES[marker]
            actors.extend((kind, 0x11 + column * 2, y, argument))
    actors.extend(b'\xff\0\0\0')
    engine = (EXAMPLE / 'moonwell-engine.bin').read_bytes() + actors
    background, mega_tiles, small_tiles, attributes = mitsume_art.compile_art()
    terrain = screens + mega_tiles + small_tiles + attributes
    target = bytearray(apply_prg(binary, MOONWELL_HOOKS, ((SCENE_ENGINE, engine), (SCREEN_STORE, terrain))))
    # MMC3 CHR banks 128–255 are reserved for the added scene. Clone the original
    # pages so the original HUD and all stock bank numbers remain addressable.
    chr_start = cart.prg_offset + cart.prg_bytes
    target.extend(binary[chr_start:])
    target[5] *= 2
    sprites = mitsume_art.sprite_bank()
    for bank, pixels in ((200, background[:2048]), (240, background[2048:]),
                         (254, sprites + binary[chr_start + len(sprites):chr_start + 1024])):
        start = chr_start + bank * 1024
        target[start:start + len(pixels)] = pixels
    return bytes(target), 8


def build_passage(stage, binary, cart):
    revision = stage.get('revision')
    engine_file, hooks, foes = PASSAGE_ENGINES[revision]
    screens, encounters = bytearray(), bytearray()
    for start in (0, 9, 18):
        terrain = [bytes.fromhex(row) for row in stage['map'][start:start + 8]]
        screens.extend(b''.join(row[screen:screen + 8] for screen in range(0, 64, 8) for row in terrain))
        actors = bytearray()
        for column, marker in enumerate(stage['map'][start + 8]):
            if marker != '.':
                kind, y, argument = foes[marker]
                actors.extend((kind, 0x11 + column * 2, y, argument))
        encounters.extend((actors + b'\xff\0\0\0').ljust(128, b'\0'))
    engine = (EXAMPLE / engine_file).read_bytes() + encounters
    target = apply_prg(binary, hooks, ((SCENE_ENGINE, engine), (SCREEN_STORE, screens)))
    if revision is not None:
        chr_start = cart.prg_offset + cart.prg_bytes
        target = bytearray(target)
        target.extend(binary[chr_start:])
        target[5] *= 2
        sprite = (EXAMPLE / 'warden.chr').read_bytes()
        # The arena switches to the upper mirror of the native R5 sprite page.
        for bank in (128, 147, 150):
            start = chr_start + bank * 1024 + 512
            target[start:start + len(sprite)] = sprite
    return bytes(target), 24


def build_extension(stage, binary):
    cart = rom.inspect(binary)
    if cart.sha256 != BASE_SHA256:
        raise ForgeError('Open the original Mitsume ga Tooru T-Eng1.01 ROM supported by this adapter.')
    stage = validate(stage)
    if len(stage['map']) == 27:
        target, added = build_passage(stage, binary, cart)
    elif len(stage['map'][0]) == 64:
        target, added = build_moonwell(stage, binary, cart)
    else:
        target, added = build_lantern(stage, binary)
    append_from = cart.prg_offset + cart.prg_bytes if len(target) > len(binary) else None
    patch = bps.create(binary, target, append_from=append_from)
    if patches.apply(binary, patch)[0] != target:
        raise ForgeError('BPS verification failed.')
    return binary, target, patch, {'title': stage['title'], 'base_sha256': cart.sha256,
        'target_sha256': hashlib.sha256(target).hexdigest(), 'added_screens': added,
        'enemies': sum(len(row) - row.count('.') for row in stage['map'][8::9]), 'scene': SCENE}


def preview_plan(sha256, stage=None):
    return {'version': 2, 'rom_sha256': sha256, 'frames': ENTRY,
        'inputs': [[312, 8], [324, 0], [325, 4], [560, 0]],
        'checks': [{'frame': ENTRY, 'label': 'New area entered', 'memory': [[0x41, SCENE], [0x64, 0x12]]}]}


def review_map(stage, binary):
    cart = rom.inspect(binary)
    if cart.sha256 != BASE_SHA256:
        raise ForgeError('Open the original Mitsume ga Tooru T-Eng1.01 ROM for native map review.')
    stage = validate(stage)
    if len(stage['map']) != 27:
        return None
    return mitsume_review.review(stage, binary, cart, PASSAGE_ENGINES[stage.get('revision')][2])


def review_play(binary, trace=None):
    cart = rom.inspect(binary)
    if trace is None:
        filename = REVIEW_REPLAYS.get(cart.sha256)
        if filename is None:
            raise ForgeError('Open a completion replay recorded on this exact build.')
        trace = replay.parse_trace((EXAMPLE / filename).read_bytes())
    review = mitsume_review.GAMEPLAY
    if uses_trials_engine(binary, cart):
        takeoff = completion_profile(binary, cart)['takeoffs'][1]
        if takeoff is not None:
            review = mitsume_review.with_spillway(takeoff - 2, min(takeoff + 13, 0x8e))
    return replay.run(binary, trace, review=review)


def has_review_replay(digest):
    return digest in REVIEW_REPLAYS


def supports_completion(stage):
    return stage.get('revision') == 'trials'


def uses_trials_engine(binary, cart):
    program = cart.prg_offset
    engine = (EXAMPLE / 'trials-engine.bin').read_bytes()

    def matches(offset, data):
        return binary[program + offset:program + offset + len(data)] == data

    return (cart.mapper == 4 and matches(SCENE_ENGINE, engine)
            and all(matches(at, bytes.fromhex(after)) for at, _, after in TRIALS_HOOKS))


def completion_profile(binary, cart):
    """Read the patched terrain to place jump takeoffs for the Trials engine."""
    if not uses_trials_engine(binary, cart):
        raise ForgeError('Completion search currently supports builds using the Mitsume Trials extension engine.')

    program = cart.prg_offset
    takeoffs = []
    for section, kit in enumerate((mitsume_review.STREET, mitsume_review.CAVE, mitsume_review.STREET)):
        start = program + SCREEN_STORE + section * 512
        terrain = [b''.join(binary[start + screen * 64 + row * 8:start + screen * 64 + (row + 1) * 8]
                            for screen in range(8)) for row in range(7)]
        heights = mitsume_review.ground_heights(binary, terrain, kit)
        if section == 1:
            # The largest upward step identifies the spillway even after it moves.
            rises = [(before - after, col) for col, (before, after) in
                     enumerate(zip(heights, heights[1:]), 1) if before is not None and after is not None]
            rise, column = max(rises, key=lambda item: item[0], default=(0, 0))
            takeoffs.append(0x10 + column - 4 if rise >= 3 else None)
        else:
            gap = next((col for col in range(6, len(heights) - 4)
                        if heights[col - 1] is not None and heights[col] is None), None)
            takeoffs.append(0x10 + gap - 2 if gap is not None else None)
    entry = preview_plan(cart.sha256)
    return {'entry': {key: entry[key] for key in ('frames', 'inputs')}, 'takeoffs': takeoffs}


def proof_receipt():
    return {'base_sha256': BASE_SHA256, 'target_sha256': TARGET_SHA256, 'moonwell_sha256': MOONWELL_SHA256,
            'passage_sha256': PASSAGE_SHA256, 'warden_sha256': WARDEN_SHA256, 'trials_sha256': TRIALS_SHA256}


def verify_proof(binary):
    _, target, _, report = build_extension(json.loads(STAGE.read_bytes()), binary)
    trace = replay.parse_trace((EXAMPLE / 'moonwell-trials-replay.json').read_bytes())
    return {'patch_verified': True, 'target': replay.run(target, trace), 'build': report}


def describe():
    return {'name': NAME, 'mapper': 4, 'manifest': json.loads(STAGE.read_bytes()),
        'legend': 'Three sections of nine rows. Eight terrain rows in hex and one enemy row per section. '
                  '64 columns per row. . empty, t crawler, s spider, j hopper, w totem, g shielded sentry, b Warden.',
        'rom_required': True, 'rom_label': 'Open Mitsume ga Tooru T-Eng1.01 ROM',
        'build_available': True, 'replay_available': shutil.which('node') is not None,
        'stage_review': True, 'completion_profile': 'mitsume', 'variants': {}}
