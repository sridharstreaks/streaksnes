"""Compile text-only cartridge interludes and prove both story choices."""

from hashlib import sha256
import json

from . import asm, bps, build, embedded, replay, rom, scene_mapper
from .graphics import pattern_tiles
from .project import ForgeError, fields, label


def compile_interlude(spec, origin):
    extra = ''.join(f' {key}' for key in ('restore_ppuctrl', 'pattern_table')
                    if isinstance(spec, dict) and key in spec)
    fields(spec, 'pages font palette scratch stage_result choices' + extra, 'Interlude')
    font, palette = spec['font'], spec['palette']
    if (not isinstance(font, dict) or ' ' not in font
            or any(not isinstance(key, str) or len(key) != 1 or type(value) is not int or not 0 <= value <= 255
                   for key, value in font.items())):
        raise ForgeError('Supply a resident CHR font mapping with a blank tile.')
    if (not isinstance(palette, list) or len(palette) != 4
            or any(type(color) is not int or not 0 <= color <= 63 for color in palette)):
        raise ForgeError('Supply four NES palette indices.')
    scratch, result = spec['scratch'], spec['stage_result']
    if (type(scratch) is not int or not 0 <= scratch <= 0xfd
            or type(result) is not int or not 0 <= result < 0x800
            or 0x100 <= result < 0x200 or scratch <= result < scratch + 3):
        raise ForgeError('Reserve three zero-page scratch bytes and a separate internal RAM result byte outside the stack.')
    restore = spec.get('restore_ppuctrl')
    if 'restore_ppuctrl' in spec and (type(restore) is not int or not 0 <= restore < 0x800
                  or 0x100 <= restore < 0x200 or scratch <= restore < scratch + 3 or restore == result):
        raise ForgeError('Use a distinct, reviewed internal RAM shadow byte for PPUCTRL restoration.')
    pattern = spec.get('pattern_table', 0)
    if type(pattern) is not int or pattern not in (0, 1):
        raise ForgeError('Use background pattern table 0 or 1.')
    program = embedded.source('interlude.asm')
    if restore is not None:
        program = program.replace('    sta $2001\n    rts', f'    sta $2001\n    bit $2002\n    lda ${restore:04x}\n    sta $2000\n    rts', 1)
    pages = spec['pages']
    choices = spec['choices']
    if not isinstance(pages, list) or not 1 <= len(pages) <= 8:
        raise ForgeError('Use one to eight interlude pages.')
    if not isinstance(choices, list) or len(choices) != 2:
        raise ForgeError('Supply two stage choices for A and B.')
    for choice in choices:
        fields(choice, 'label stage', 'Stage choice')
        label(choice['label'], 'Stage choice label', 25)
        if type(choice['stage']) is not int or not 0 <= choice['stage'] <= 255:
            raise ForgeError('Stage choices need byte-sized result values.')
    if choices[0]['stage'] == choices[1]['stage']:
        raise ForgeError('Stage choices need distinct result values.')

    parts = [f'screen_control = {pattern << 4}', f'pointer = {scratch}', f'page_index = {scratch + 2}', f'stage_result = {result}',
             f'last_page = {len(pages) - 1}', f'blank = {font[" "]}',
             f'result_a = {choices[0]["stage"]}', f'result_b = {choices[1]["stage"]}',
             program, build.byte_list('palette', palette)]
    for index, page in enumerate(pages):
        fields(page, 'speaker line', 'Interlude page')
        label(page['speaker'], 'Speaker', 28)
        label(page['line'], 'Interlude line', 30)
        controls = (f'A {choices[0]["label"]}', f'B {choices[1]["label"]}') if index == len(pages) - 1 else ('', 'PRESS A')
        try:
            tiles = [font[char] for line in (page['speaker'], page['line'], *controls) for char in line.center(32)]
        except KeyError as error:
            raise ForgeError(f'The resident font has no tile for {error.args[0]!r}.') from error
        parts.append(build.byte_list(f'page_{index}', tiles))
    parts.extend(build.byte_list(f'page_{suffix}', (f'{operator}page_{index}' for index in range(len(pages))))
                 for suffix, operator in (('lo', '<'), ('hi', '>')))
    return asm.assemble('\n'.join(parts), origin=origin).code


def prove(program=None, *, mapper=2):
    base, symbols = embedded.host(2 if mapper in (3, 7) else mapper, story=True)
    if mapper == 3:
        base = base[:5] + bytes((1, 0x31)) + base[7:] + pattern_tiles()
    if mapper == 7:
        base = base[:4] + bytes((4, 0, 0x70)) + base[7:] + base[16:]
    cart = rom.inspect(base)
    spec = json.loads(embedded.source('interlude-example.json'))
    profile = {'source_sha256': cart.sha256, 'site': symbols['call_site'], 'original': symbols['original_step'],
               'cave': embedded.CAVE, 'resume_bank': 0}
    if mapper == 1:
        profile['prg_ram_disabled'] = False
    if mapper == 4:
        profile['bank_select'] = 6
    if mapper in (3, 7):
        profile['scene_address'] = 0xe800
    scene = compile_interlude(spec, profile.get('scene_address', scene_mapper.entry_address(mapper)))
    target = scene_mapper.install(base, scene, profile)
    patch = bps.create(base, target, append_from=cart.prg_offset)
    if bps.apply(base, patch) != target:
        raise ForgeError('The interlude patch did not rebuild the verified cartridge.')
    traces, reports = {}, {}
    for value, button in ((1, 1), (2, 2)):
        name = 'north' if value == 1 else 'south'
        trace = {
            'version': 2, 'rom_sha256': sha256(target).hexdigest(), 'frames': 290,
            'inputs': [[120, 8], [130, 0], [170, 1], [179, 0], [220, button], [229, 0]],
            'checks': [
                {'frame': 155, 'label': 'Interlude pauses host', 'memory': [[0x701, 0], [0x32, 0]]},
                {'frame': 200, 'label': 'Second page', 'memory': [[0x701, 0], [0x32, 1]]},
                {'frame': 290, 'label': 'Original host routes by scene result',
                 'memory': [[0x701, 1], [0x702, 0x65], [0x703, value], [0x750, value]]},
            ],
        }
        replay.run(target, trace)
        frames = embedded.mesen_frames(target, trace, (155, 200, 290), program)
        reports[name] = {str(frame): sha256(pixels).hexdigest() for frame, pixels in frames.items()}
        if reports[name]['155'] == reports[name]['200']:
            raise ForgeError('Mesen did not observe the second story page.')
        traces[name] = trace
    if reports['north']['290'] == reports['south']['290']:
        raise ForgeError('The original host did not render distinct route screens.')
    return base, target, patch, traces, {'mapper': mapper, 'engines': ['JSNES', 'Mesen'], 'frame_sha256': reports}
