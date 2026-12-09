"""Build and extend Shiru's Chase using its independent cc65 source tree."""

from collections import deque
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile

from .. import patches, replay, rom
from ..project import ForgeError, fields
from ..resources import ROOT
from . import chase_art as art

EXAMPLE = ROOT / 'examples' / 'chase'
UPSTREAM = EXAMPLE / 'chase-upstream.zip'
UPSTREAM_HASH = '111403aec9244bae6d1393a67b1f7a0801fc2a3280f1f24602a3809bcd56ccb7'
STAGE = EXAMPLE / 'cobalt-circuit.json'
PROOF = EXAMPLE / 'proof'
BASE_NAME = 'Chase-Base.nes'
TARGET_NAME = 'Chase-Cobalt-Circuit.nes'
PATCH_NAME = 'Chase-Cobalt-Circuit.bps'
VARIANTS = {'base': BASE_NAME, 'target': TARGET_NAME}
NAME = 'Chase'
SOURCE_REVISION = 'd3ff1c64f8240a461169549c7324ca4bc87407f6'
PINS = ('game_level', 'game_lives', 'game_done', 'game_clear', 'items_count', 'items_collected',
        'player_all', 'player_x', 'player_y', 'player_dir', 'player_cnt', 'player_wait', 'wait', 'map')


def validate(stage):
    fields(stage, 'title map', 'Chase stage')
    title = stage['title']
    if not isinstance(title, str) or not re.fullmatch(r'[A-Z0-9]+(?: [A-Z0-9]+)*', title) or len(title) > 24:
        raise ForgeError('Use an uppercase stage title of up to 24 letters, digits and spaces.')
    rows = stage['map']
    if (not isinstance(rows, list) or len(rows) != art.HEIGHT
            or any(not isinstance(row, str) or len(row) != art.WIDTH or set(row) - set('#.*SABC-') for row in rows)):
        raise ForgeError('The level must have thirteen rows of sixteen #.*SABC- characters.')
    solid = '#-'
    if (set(rows[0] + rows[-1]) - set(solid)
            or any(row[0] not in solid or row[-1] not in solid for row in rows)):
        raise ForgeError('Enclose the stage with walls or empty border.')
    flat = ''.join(rows)
    if any(flat.count(cell) != 1 for cell in 'SABC') or '*' not in flat:
        raise ForgeError('Use one player, three pursuers and at least one gem.')
    spawns = [flat.index(cell) for cell in 'SABC']
    if spawns != sorted(spawns):
        raise ForgeError('Place the player and the three pursuers in SABC order, reading row by row.')

    def exits(at):
        return [pos for pos in (at - 1, at + 1, at - art.WIDTH, at + art.WIDTH) if flat[pos] not in solid]

    reached, fringe = {spawns[0]}, deque([spawns[0]])
    while fringe:
        at = fringe.popleft()
        neighbors = exits(at)
        if len(neighbors) < 2:
            raise ForgeError('Chase pursuers need closed loops without any dead-end cells.')
        for pos in neighbors:
            if pos not in reached:
                reached.add(pos)
                fringe.append(pos)
    if len(reached) != sum(cell not in solid for cell in flat):
        raise ForgeError('Connect every walkable cell to the player.')
    return stage


def replace_one(text, old, new):
    if text.count(old) != 1:
        raise ForgeError(f'Unexpected upstream source near {old.splitlines()[0]!r}.')
    return text.replace(old, new, 1)


def c_array(name, values):
    values = list(values)
    rows = [', '.join(f'0x{v:02x}' for v in values[i:i + 16]) for i in range(0, len(values), 16)]
    return f'const unsigned char {name}[{len(values)}] = {{\n    ' + ',\n    '.join(rows) + '\n};\n'


def add_stage(src, stage):
    named = art.name_table(stage)
    header = c_array('circuit_nam', art.pack_name_table(named)) + c_array('circuit_pal', art.PALETTE)
    (src / 'circuit.h').write_text(header, encoding='ascii')
    (src / 'nesst' / 'circuit.nam').write_bytes(named)
    used = set()
    for existing in (src / 'nesst').glob('*.nam'):
        if existing.name != 'circuit.nam':
            used.update(existing.read_bytes()[:960])
    chr_path = src / 'tileset.chr'
    chr_path.write_bytes(art.install_art(chr_path.read_bytes(), used))

    game = src / 'game.c'
    text = game.read_text(encoding='ascii')
    replacements = [
        ('#include "level5_nam.h"', '#include "level5_nam.h"\n#include "circuit.h"'),
        ('#define LEVELS_ALL\t\t5', '#define LEVELS_ALL\t\t6\n#define CIRCUIT_STAGE 5'),
        ('level5_nam,palGame3\n};', 'level5_nam,palGame3,\ncircuit_nam,circuit_pal\n};'),
        ('const unsigned char largeNums[10*3]', 'const unsigned char largeNums[12*3]'),
        ('0x80,0x81,\n', '0x80,0x81,0xb8,0xb9,\n'),
        ('0x8d,0x7d,\n', '0x8d,0x7d,0xba,0xbb,\n'),
        ('0x96,0x7f,0x94,0x95\n', '0x96,0x7f,0x94,0x95,0xbc,0xbd\n'),
        ('j+=10;', 'j+=12;'),
        ('map[ptr++]=spr;', 'map[ptr++]=(game_level == CIRCUIT_STAGE && !spr) ? TILE_WALL : spr;'),
        ('\t\t\tvram_put(spr);\n\t\t\tvram_put(nameRow[j+1]);',
         '''        if (game_level == CIRCUIT_STAGE) {
                if (spr == TILE_WALL) spr = 0xa4;
                else if (spr == TILE_ITEM) spr = 0xa8;
                else if (spr == TILE_EMPTY) spr = 0xa0;
            }
            vram_put(spr);
            vram_put(nameRow[j+1]);'''),
        ('\tset_vram_update(update_list);',
         '''    if (game_level == CIRCUIT_STAGE) {
        update_list[2] = 0xa0;
        update_list[5] = 0xa1;
        update_list[8] = 0xa2;
        update_list[11] = 0xa3;
    }
    set_vram_update(update_list);'''),
    ]
    for old, new in replacements:
        text = replace_one(text, old, new)
    game.write_text(text, encoding='ascii')


def extract_source(directory):
    if hashlib.sha256(UPSTREAM.read_bytes()).hexdigest() != UPSTREAM_HASH:
        raise ForgeError('The packaged Chase source archive does not match its pinned revision.')
    with zipfile.ZipFile(UPSTREAM) as archive:
        for name in archive.namelist():
            path = Path(name)
            if path.is_absolute() or '..' in path.parts or path.parts[0] != 'cc65-nes-chase-master':
                raise ForgeError('Invalid path in the Chase source archive.')
        archive.extractall(directory)
    src = directory / 'cc65-nes-chase-master' / 'src'
    linker = src / 'nes.cfg'
    source = linker.read_text()
    marker = '    INIT:'
    # Newer cc65 libraries provide startup helpers in ONCE.
    linker.write_text(replace_one(source, marker, '    ONCE:     load = PRG, type = ro, optional = yes;\n' + marker))
    return src


def build(src, output, compiler):
    debug = output.with_suffix('.dbg')
    command = [compiler, '-g', '-C', 'nes.cfg', '-t', 'nes', '-o', str(output),
               '-Wl', f'--dbgfile,{debug}', 'game.c', 'crt0.s', 'nes.lib']
    try:
        completed = subprocess.run(command, cwd=src, capture_output=True, text=True, timeout=45, check=False)
    except subprocess.TimeoutExpired as error:
        raise ForgeError('Chase compilation exceeded the 45-second run limit.') from error
    except OSError as error:
        raise ForgeError(f'Could not start the Chase compiler. {error}') from error
    if completed.returncode:
        raise ForgeError('Chase build failed. ' + (completed.stderr.strip() or completed.stdout.strip()))
    rom.inspect(output.read_bytes())
    symbols = {}
    pattern = re.compile(r'name="_([^"]+)".*?,val=0x([0-9a-fA-F]+)(?:,|$)')
    for line in debug.read_text().splitlines():
        if line.startswith('sym\t') and line.endswith('type=lab') and (match := pattern.search(line)):
            name, value = match.groups()
            if name in PINS:
                symbols[name] = int(value, 16)
    if set(symbols) != set(PINS):
        raise ForgeError('The cc65 build did not emit the required Chase replay symbols.')
    return symbols


def build_extension(stage):
    manifest = validate(stage)
    compiler = shutil.which('cl65')
    if compiler is None:
        raise ForgeError('Install cc65 and put cl65 on PATH to build the Chase extension.')
    with tempfile.TemporaryDirectory(prefix='streaksnes-chase-') as temporary:
        root = Path(temporary)
        src = extract_source(root)
        base, modified = root / BASE_NAME, root / TARGET_NAME
        base_symbols = build(src, base, compiler)
        add_stage(src, manifest)
        symbols = build(src, modified, compiler)
        original, target = base.read_bytes(), modified.read_bytes()
    patch = patches.create(original, target)
    if patches.apply(original, patch)[0] != target:
        raise ForgeError('BPS verification failed.')
    receipt = {'base_sha256': digest(original), 'target_sha256': digest(target), 'title': manifest['title'],
               'base_symbols': base_symbols, 'target_symbols': symbols}
    return original, target, patch, receipt


def extend(output, stage=STAGE):
    manifest = json.loads(Path(stage).read_text(encoding='utf-8'))
    original, target, patch, receipt = build_extension(manifest)
    output.mkdir(parents=True, exist_ok=True)
    (output / BASE_NAME).write_bytes(original)
    (output / TARGET_NAME).write_bytes(target)
    (output / PATCH_NAME).write_bytes(patch)
    (output / 'build.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    return receipt


def digest(binary):
    return hashlib.sha256(binary).hexdigest()


def proof_receipt():
    return json.loads((PROOF / 'build.json').read_bytes())


def proof_trace(variant):
    return replay.parse_trace((EXAMPLE / f'{variant}-replay.json').read_bytes())


def proof_binary(variant):
    return (PROOF / VARIANTS[variant]).read_bytes()


def recording_plan(stage, receipt):
    """Retarget the first five stages and check the new maze at its entry."""
    reference = proof_trace('target')
    original_symbols = proof_receipt()['target_symbols']
    symbols = receipt['target_symbols']
    relocated = {original_symbols[name]: symbols[name] for name in PINS}
    entry = stage_entries(reference)[-1]
    cells = ''.join(stage['map'])
    gems = cells.count('*')
    tile_id = {'#': 0x40, '-': 0x40, '*': 0x45, '.': art.FLOOR, **dict.fromkeys('SABC', 0x44)}

    def ram(**values):
        return [[symbols[name], value] for name, value in values.items()]

    checks = [
        {**check, 'memory': [[relocated[address], value] for address, value in check['memory']]}
        for check in reference['checks'] if check['frame'] < entry['frame']
    ]
    label = 'Stage 6 ' + stage['title']
    checks.append({
        'frame': entry['frame'], 'label': label + ' entered',
        'memory': ram(game_level=5, game_done=0, game_clear=0, game_lives=4,
                      items_collected=0, items_count=gems, player_all=4)
        + [[symbols['map'] + index, tile_id[cell]] for index, cell in enumerate(cells)],
    })
    return {
        'prefix': {
            'version': 2, 'rom_sha256': receipt['target_sha256'], 'frames': entry['frame'],
            'inputs': [[frame, replay.BUTTON_MASK.get(button, 0)]
                       for frame, button in reference['inputs'] if frame < entry['frame']],
            'checks': checks,
        },
        'clear': {'label': label + ' cleared', 'memory': ram(game_level=5, game_done=1, game_clear=1,
                                                            items_collected=gems, items_count=gems)},
        'lives_address': symbols['game_lives'],
        'ending': {
            'label': reference['checks'][-1]['label'],
            'nametable_sha256': reference['checks'][-1]['nametable_sha256'],
            'memory': ram(game_level=6),
        },
    }


def stage_entries(trace):
    return [check for check in trace['checks']
            if check['label'].startswith('Stage ') and check['label'].endswith(' entered')]


def describe():
    return {
        'name': NAME, 'source_revision': SOURCE_REVISION, 'mapper': 0,
        'legend': '# wall · - border void · . floor · * gem · S player · A, B, C pursuers',
        'manifest': json.loads(STAGE.read_bytes()),
        'build_available': shutil.which('cl65') is not None,
        'replay_available': shutil.which('node') is not None,
        'variants': {variant: {
            'filename': filename,
            'stages': [check['label'].removesuffix(' entered') for check in stage_entries(proof_trace(variant))],
        } for variant, filename in VARIANTS.items()},
    }


def preview_stage(variant, stage):
    if not isinstance(variant, str) or variant not in VARIANTS:
        raise ForgeError('Choose the base or extended Chase cartridge.')
    trace = proof_trace(variant)
    entries = stage_entries(trace)
    if type(stage) is not int or not 1 <= stage <= len(entries):
        raise ForgeError(f'Choose a stage from 1 to {len(entries)}.')
    binary = proof_binary(variant)
    return binary, replay.run(binary, trace, stop_at=entries[stage - 1]['frame'])


def verify_proof():
    base, target = (proof_binary(variant) for variant in VARIANTS)
    patched, format_name = patches.apply(base, (PROOF / PATCH_NAME).read_bytes())
    if format_name != 'bps' or patched != target:
        raise ForgeError('The packaged BPS patch does not reproduce the extension.')
    original_trace, extended_trace = (proof_trace(variant) for variant in VARIANTS)
    shared = [check for check in original_trace['checks'] if check['label'].startswith('Stage ')]
    through = shared[-1]['frame']
    if (shared != [check for check in extended_trace['checks'] if check['frame'] <= through]
            or [event for event in original_trace['inputs'] if event[0] < through]
            != [event for event in extended_trace['inputs'] if event[0] < through]):
        raise ForgeError('The Chase proof diverges before the original fifth-stage clear.')
    return {
        'patch_verified': True,
        'shared_through_frame': through,
        'shared_checkpoints': len(shared),
        'base': replay.run(base, original_trace),
        'target': replay.run(target, extended_trace),
    }
