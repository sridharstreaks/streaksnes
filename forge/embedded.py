"""Build the opt-in UxROM embedded-stage proof and its controller replays."""

from collections import deque
from hashlib import sha256
import json
import struct

from . import asm, bps, build, mesen, replay, rom, scene_mapper, uxrom
from .graphics import FONT_INDEX, pattern_tiles, tile
from .project import ForgeError, HEIGHT, THEMES, WIDTH, fields, label, validate
from .resources import ROOT

EXAMPLE = ROOT / 'examples' / 'embedded'
STAGE = EXAMPLE / 'relay-switchroom.json'
SELECTED_BANK_MARKER = 0x65
CAVE = 0xff00
SCREEN_SIZE = 1024
PATROL = ('00011000', '00122100', '01333310', '13311331',
          '13333331', '01333310', '01100110', '10000001')
WIDE_WIDTH = 24
MAX_SCROLL = 160


def source(name):
    return (EXAMPLE / name).read_text(encoding='utf-8')


def image(lines, room=None, *, page=0, art=None):
    font = FONT_INDEX if art is None else art.font
    tiles = bytearray([font[' ']] * 960 + [0] * 64)
    for row, line in lines:
        tiles[row * 32:(row + 1) * 32] = bytes(font[char] for char in line.center(32))
    if room is not None:
        for y, line in enumerate(room):
            for x, cell in enumerate(line):
                column = 4 + x * 2 - page * 32
                if not 0 <= column < 32:
                    continue
                at = (6 + y * 2) * 32 + column
                base = build.GAME_TILE[cell]
                pieces = (21, 1, 3, 4) if cell == '*' else tuple(range(base, base + 4))
                if art is not None:
                    pieces, palette = art.metatiles[cell]
                    tile_row = 6 + y * 2
                    attr = 960 + (tile_row // 4) * 8 + column // 4
                    shift = 4 * ((tile_row // 2) % 2) + 2 * ((column // 2) % 2)
                    tiles[attr] |= palette << shift
                tiles[at:at + 2] = bytes(pieces[:2])
                tiles[at + 32:at + 34] = bytes(pieces[2:])
    return tiles


def host(mapper=2, *, story=False):
    title = image([(6, 'SIGNAL DEPOT'), (13, 'DEPOT RELAY OFFLINE'), (22, 'PRESS START')])
    restored = image([(6, 'SIGNAL DEPOT'), (13, 'DEPOT RESTORED'), (22, 'ORIGINAL ROUTE RESUMED')])
    entry = scene_mapper.entry_address(mapper)
    origin = 0xe000 if mapper == 4 else 0xc000
    host_source = source('depot-host.asm')
    init = ''
    if mapper == 1:
        init = scene_mapper.mmc1_write(0) + '\n' + scene_mapper.mmc1_write(0x0e, 0x8000)
    elif mapper == 4:
        init = scene_mapper.mmc3_write(0, 0) + '\nlda #6\nsta $8000\nlda #0\nsta $8001\nsta $a000'
    if init:
        host_source = host_source.replace('stx bank_zero', init).replace('lda $8000', f'lda ${entry:04x}')
    story_image = ''
    if story:
        host_source = host_source.replace('    stx $0702', '    stx $0702\n    stx $0750\n    stx $0703')
        host_source = host_source.replace('restored:\n', '''restored:
    lda $0750
    sta $0703
    cmp #2
    bne default_route
    lda #<south_image
    sta $00
    lda #>south_image
    sta $01
    jmp draw
default_route:
''')
        restored = image([(6, 'SIGNAL DEPOT'), (13, 'NORTH DEPOT READY'), (22, 'ORIGINAL ROUTE RESUMED')])
        story_image = build.byte_list('south_image',
            image([(6, 'SIGNAL DEPOT'), (13, 'SOUTH DEPOT READY'), (22, 'ORIGINAL ROUTE RESUMED')]))
    program = asm.assemble('\n'.join((host_source, source('ppu.asm'), story_image,
                                     build.byte_list('title_image', title),
                                     build.byte_list('restored_image', restored))), origin=origin, prefer_zero_page=False)
    if len(program.code) > CAVE - origin:
        raise ForgeError('The original host overlaps the reviewed hook space.')
    fixed_size = 0x10000 - origin
    fixed = bytearray(program.code.ljust(fixed_size, b'\xff'))
    reset, interrupt = (program.symbols[label] for label in ('reset', 'interrupt'))
    struct.pack_into('<HHH', fixed, fixed_size - 6, interrupt, reset, interrupt)
    patterns = bytearray(pattern_tiles()[:0x800])
    patterns[23 * 16:24 * 16] = tile(PATROL)
    bank = bytes([SELECTED_BANK_MARKER]).ljust(0x100, b'\xff') + patterns
    header = b'NES\x1a\x02\x00' + bytes([(mapper << 4) | 1]) + bytes(9)
    return header + bank.ljust(2 * uxrom.BANK - fixed_size, b'\xff') + fixed, program.symbols


def stage_program(project, host_symbols, *, origin=0x8000, art=None):
    if not isinstance(project, dict) or not isinstance(project.get('rooms'), list):
        raise ForgeError('Choose an embedded room project.')
    room_fields = {'name', 'theme', 'map'}
    for room in project['rooms']:
        if not isinstance(room, dict) or set(room) - room_fields - {'message', 'patrol', 'dialogue'}:
            raise ForgeError('Embedded rooms support the standard room fields, message, dialogue and patrol.')
    base_project = {key: value for key, value in project.items() if key != 'next_stage'}
    validate({**base_project, 'rooms': [{key: value for key, value in room.items() if key in room_fields}
                                   for room in project['rooms']]}, room_widths=(WIDTH, WIDE_WIDTH))
    result = stage_result(project)
    finish = f'lda #{result["id"]}\nsta ${result["address"]:04x}\nrts' if result is not None else 'rts'
    finish_size = len(asm.assemble(finish, origin=origin).code)
    address = origin + 3 * len(project['rooms']) + finish_size
    code, maps, calls = [], [], []
    for number, room in enumerate(project['rooms'], 1):
        calls.append(f'jsr ${address:04x}')
        section, cells = compile_room(project['title'], room, number, host_symbols, address, art=art)
        code.append(section)
        maps.append(cells)
        address += len(section)
    launcher = asm.assemble('\n'.join((*calls, finish)), origin=origin).code
    return launcher + b''.join(code), maps



def stage_result(project):
    if 'next_stage' not in project:
        return None
    result = project['next_stage']
    fields(result, 'address id', 'Next stage')
    if (type(result['address']) is not int or not 0 <= result['address'] < 0x800
            or 0x100 <= result['address'] < 0x200
            or type(result['id']) is not int or not 0 <= result['id'] <= 255):
        raise ForgeError('The next stage needs a reviewed RAM address and byte-sized ID.')
    return result


def compile_room(title, room, number, host_symbols, address, *, art=None):
    cells = ''.join(room['map'])
    if cells.count('*') != 1:
        raise ForgeError('Each embedded room needs one relay core.')
    width = len(room['map'][0])
    wide = width == WIDE_WIDTH
    if wide and cells.index('S') % width > 5:
        raise ForgeError('Put the spawn in the visible opening of a wide room.')
    core_y, core_x = divmod(cells.index('*'), width)
    core_page, core_column = divmod(4 + core_x * 2, 32)
    core_tile = 0x2000 + core_page * 0x400 + (6 + core_y * 2) * 32 + core_column
    text = [(2, title), (4, room['name']), (27, 'D-PAD COLLECT CORE THEN EXIT')]
    if 'message' in room:
        label(room['message'], 'Room message', 28)
        text.append((26, room['message']))
    dialogue = room.get('dialogue', [])
    if not isinstance(dialogue, list) or len(dialogue) > 6:
        raise ForgeError('Use up to six dialogue pages per room.')
    for page in dialogue:
        fields(page, 'speaker line', 'Dialogue page')
        label(page['speaker'], 'Dialogue speaker', 26)
        label(page['line'], 'Dialogue line', 30)
    patrol = patrol_cells(room, cells, width)
    # Build a completion route that can be verified regardless of patrol timing.
    safe = ''.join('#' if index in patrol else value for index, value in enumerate(cells))
    route(safe, safe.index('S'), safe.index('*'), width)
    route(safe, safe.index('*'), safe.index('D'), width)
    symbols = [f'{name} = ${host_symbols[name]:04x}' for name in ('frame_image', 'upload_image', 'vblank', 'controller')]
    symbols.extend((f'spawn = {cells.index("S")}', f'room_number = {number}',
                    f'core_tile = ${core_tile:04x}', f'room_width = {width}', f'wide_room = {int(wide)}',
                    f'patrol_left = {min(patrol, default=255)}', f'patrol_right = {max(patrol, default=255)}',
                    f'dialogue_count = {len(dialogue)}'))
    pages = range(len(dialogue))
    font = FONT_INDEX if art is None else art.font
    panels = [
        build.byte_list(label_name, [font[char] for char in text.center(32)])
        for index, page in enumerate(dialogue)
        for label_name, text in ((f'page_{index}', page['speaker'] + ' - A'),
                                 (f'page_line_{index}', page['line']))
    ]
    if dialogue:
        page = dialogue[0]
        text = [line for line in text if line[0] not in (26, 27)]
        text.extend(((26, page['speaker'] + ' - A'), (27, page['line'])))
    rendered = image(text, room['map'], art=art)
    far_image = image([], room['map'], page=1, art=art) if wide else [0]
    player_x = [36 + i % width * 16 for i in range(len(cells))]
    camera = [max(0, min(MAX_SCROLL, x - 116)) if wide else 0 for x in player_x]
    panel = image([(26, room.get('message', '')), (27, 'D-PAD COLLECT CORE THEN EXIT')], art=art)[26*32:28*32]
    runtime = source('depot-stage.asm')
    if art is not None:
        runtime = art.room_runtime(runtime)
    colors = THEMES[room['theme']][0] if art is None else art.palette[1:4]
    compiled = asm.assemble('\n'.join((*symbols, runtime, *panels,
                                     build.byte_list('dialogue_lo', [f'<page_{i}' for i in pages] or [0]),
                                     build.byte_list('dialogue_hi', [f'>page_{i}' for i in pages] or [0]),
                                     build.byte_list('room_panel', panel),
                                     build.byte_list('stage_colors', colors),
                                     build.byte_list('stage_cells', (build.GAME_TILE[cell] for cell in cells)),
                                     build.byte_list('stage_image', rendered),
                                     build.byte_list('far_image', far_image),
                                     build.byte_list('camera_goal', camera),
                                     build.byte_list('player_x', (x & 255 for x in player_x)),
                                     build.byte_list('player_x_hi', (x >> 8 for x in player_x)),
                                     build.byte_list('player_y', (51 + i // width * 16 for i in range(len(cells)))))),
                            origin=address, prefer_zero_page=False)
    return compiled.code, (safe, len(dialogue), width)


def patrol_cells(room, cells, width):
    if 'patrol' not in room:
        return range(0)
    spec = room['patrol']
    fields(spec, 'row left right', 'Room patrol')
    y, left, right = (spec[key] for key in ('row', 'left', 'right'))
    if (not all(type(value) is int for value in (y, left, right))
            or not 1 <= y < HEIGHT - 1 or not 1 <= left < right < width - 1):
        raise ForgeError('A patrol needs two or more interior floor tiles in one row.')
    start, stop = y * width + left, y * width + right + 1
    if set(cells[start:stop]) != {'.'}:
        raise ForgeError('A patrol needs a clear floor lane.')
    return range(start, stop)


def install(binary, project):
    cart = rom.inspect(binary)
    original, symbols = host(cart.mapper, story=isinstance(project, dict) and 'next_stage' in project)
    if binary != original:
        raise ForgeError('The prototype hook is reviewed for the generated Signal Depot host only.')
    program, rooms = stage_program(project, symbols, origin=scene_mapper.entry_address(cart.mapper))
    options = {1: {'prg_ram_disabled': False}, 4: {'bank_select': 6}}
    target = scene_mapper.install(binary, program, {
        'source_sha256': cart.sha256, 'site': symbols['call_site'],
        'original': symbols['original_step'], 'cave': CAVE, 'resume_bank': 0, **options.get(cart.mapper, {}),
    })
    patch = bps.create(binary, target, append_from=cart.prg_offset)
    if bps.apply(binary, patch) != target:
        raise ForgeError('The embedded-stage BPS patch did not reproduce the target.')
    return target, patch, rooms


def route(cells, start, goal, width):
    pending = deque([(start, [])])
    seen = {start}
    while pending:
        position, path = pending.popleft()
        if position == goal:
            return path
        for mask, delta in ((128, 1), (64, -1), (16, -width), (32, width)):
            next_position = position + delta
            if next_position not in seen and cells[next_position] not in '#X':
                seen.add(next_position)
                pending.append((next_position, [*path, mask]))
    raise ForgeError('The verified route cannot reach its goal.')


def traces(base, target, rooms, *, result=None):
    inputs = [[120, 8], [126, 0]]
    at = 180
    checks = [{'frame': 100, 'label': 'Host intro ready', 'memory': [[0x700, 0x51], [0x701, 0]]}]
    for number, (cells, dialogue_count, width) in enumerate(rooms, 1):
        spawn, core, exit_cell = (cells.index(marker) for marker in 'S*D')
        checks.append({'frame': at - 25, 'label': f'Embedded room {number} entered',
                       'memory': [[0x700, 0x51], [0x701, 0], [0x740, 1], [0x741, spawn],
                                  [0x742, 1], [0x744, number]]})
        for page in range(dialogue_count):
            inputs.extend(([at, 1], [at + 6, 0]))
            checks.append({'frame': at + 12, 'label': f'Room {number} dialogue advanced to {page + 1}',
                           'memory': [[0x741, spawn], [0x744, number], [0x748, page + 1]]})
            at += 18
        for button in route(cells, spawn, core, width):
            inputs.extend(([at, button], [at + 4, 0]))
            at += 12
        checks.append({'frame': at, 'label': f'Room {number} relay core collected',
                       'memory': [[0x740, 1], [0x741, core], [0x742, 0], [0x744, number]]})
        if width == WIDE_WIDTH:
            camera = max(0, min(MAX_SCROLL, (core % width) * 16 - 80))
            checks[-1]['memory'].append([0x749, camera])
        for button in route(cells, core, exit_cell, width):
            inputs.extend(([at, button], [at + 4, 0]))
            at += 12
        at += 45
    completed = {'frame': at, 'label': 'Original host resumed with bank 0 restored',
                 'memory': [[0x700, 0x51], [0x701, 1], [0x702, SELECTED_BANK_MARKER]]}

    def trace(binary, entries):
        return {'version': 2, 'rom_sha256': sha256(binary).hexdigest(), 'frames': completed['frame'],
                'inputs': inputs, 'checks': entries}

    final_memory = [*completed['memory'], [0x740, 2], [0x741, exit_cell], [0x744, len(rooms)]]
    if result is not None:
        final_memory.extend(([0x703, result['id']], [result['address'], result['id']]))
    return trace(base, [checks[0], completed]), trace(target, [*checks, {**completed, 'memory': final_memory}])


def mesen_frames(binary, trace, frames, program):
    entries = {check['frame']: check['memory'] for check in trace['checks']}
    checks = ','.join(f'[{frame}]={mesen.lua_inputs(memory)}' for frame, memory in entries.items())
    screens = ','.join(f'[{frame}]=true' for frame in frames)
    script = (f"local lastFrame = {trace['frames']}\nlocal inputs = {mesen.lua_inputs(trace['inputs'])}\n"
              f"local checks = {{{checks}}}\nlocal screens = {{{screens}}}\n" + source('proof.lua'))
    output = mesen.run_script(binary, script, program)
    checked, pixels = [], {frame: bytearray() for frame in frames}
    for line in output.splitlines():
        if not line.startswith('PROOF '):
            continue
        _, event, data = line.split(' ', 2)
        if event == 'fail':
            raise ForgeError(f'Mesen embedded replay failed at {data}.')
        if event == 'checked':
            checked.append(int(data))
        elif event == 'row':
            frame, row = data.split(' ', 1)
            pixels[int(frame)].extend(bytes.fromhex(row))
    if checked != list(entries) or any(len(image) != 256 * 240 * 4 for image in pixels.values()):
        raise ForgeError('Mesen did not return all embedded-stage checkpoints and full frames.')
    return pixels


def prove(project, program=None, *, mapper=2):
    result = stage_result(project) if isinstance(project, dict) else None
    if result is not None and (result['address'] != 0x750 or result['id'] not in (1, 2)):
        raise ForgeError('The original demo host reads stage 1 or 2 from $0750.')
    base, _ = host(mapper, story=result is not None)
    target, patch, rooms = install(base, project)
    baseline, extension = traces(base, target, rooms, result=result)
    for binary, spec in ((base, baseline), (target, extension)):
        replay.run(binary, spec)
    intro, resumed = 100, extension['frames']
    room_frames = [entry['frame'] for entry in extension['checks']
                   if entry['label'].endswith('entered') or any(address == 0x749 for address, _ in entry['memory'])]
    frames = (intro, *room_frames, resumed)
    original = mesen_frames(base, baseline, frames, program)
    patched = mesen_frames(target, extension, frames, program)
    different_route = result is not None and result['id'] == 2
    if (original[intro] != patched[intro] or (original[resumed] != patched[resumed]) != different_route
            or any(original[frame] == patched[frame] for frame in room_frames)
            or original[intro] == original[resumed]):
        raise ForgeError('Mesen frames did not demonstrate a distinct stage and identical surrounding host screens.')
    report = {
        'mapper': mapper, 'original_sha256': baseline['rom_sha256'], 'patched_sha256': extension['rom_sha256'],
        'original_prg_bytes': rom.inspect(base).prg_bytes, 'patched_prg_bytes': rom.inspect(target).prg_bytes,
        'rooms': len(rooms), 'next_stage': result, 'patch_bytes': len(patch), 'bps_round_trip': True, 'cold_boot_replays': ['JSNES', 'Mesen'],
        'stage_checkpoints': extension['checks'],
        'mesen_argb_sha256': [
            {'frame': frame, 'original': sha256(original[frame]).hexdigest(),
             'patched': sha256(patched[frame]).hexdigest()} for frame in frames
        ],
    }
    return base, target, patch, baseline, extension, report
