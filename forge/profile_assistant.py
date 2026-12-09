"""Propose resident scene resources from a replayed PPU and CPU RAM trace."""

from collections import defaultdict
from hashlib import sha256
import re

from . import graphics, mesen, rom, terrain
from .project import ForgeError, fields

SCRIPT = mesen.SCRIPT.with_name('mesen-profile.lua')
SUPPORTED_TEXT = set(graphics.FONT) | {' '}


def propose(binary, trace, spec, program=None):
    fields(spec, 'frame labels', 'Profile evidence')
    frame, labels = spec['frame'], spec['labels']
    cart = rom.inspect(binary)
    window = terrain.replay_window(cart, trace, frame, frame)
    if not isinstance(labels, list) or len(labels) > 16:
        raise ForgeError('Supply up to 16 optional visible text anchors.')
    for label in labels:
        fields(label, 'address text', 'Text anchor')
        address, text = label['address'], label['text']
        if (type(address) is not int or not 0x2000 <= address < 0x3000 or not isinstance(text, str)
                or not 1 <= len(text) <= 32 or set(text) - SUPPORTED_TEXT
                or address % 32 + len(text) > 32 or address % 1024 >= 960):
            raise ForgeError('Each anchor needs a visible nametable row address and supported uppercase text.')
    config = f'local lastFrame = {frame}\nlocal inputs = {mesen.lua_inputs(window.inputs)}\n'
    output = mesen.run_script(binary, config + SCRIPT.read_text(encoding='utf-8'), program)
    control, palette, chr_tiles, nametables, touched, shadows = parse(output)
    start = 0x1000 if control & 0x10 else 0
    pattern = chr_tiles[start:start + 0x1000]
    font, anchored = font_candidates(pattern, nametables, labels)
    return {'version': 1, 'status': 'review-required', 'rom_sha256': cart.sha256, 'frame': frame,
            'ppu_control': control, 'background_table': int(bool(control & 0x10)),
            'sprite_table': None if control & 0x20 else int(bool(control & 0x08)),
            'pattern_table_sha256': sha256(pattern).hexdigest(), 'palette': list(palette),
            'font': font, 'font_from_text_anchors': anchored,
            'untouched_zero_page_ranges': scratch_ranges(touched), 'ppu_control_shadow_candidates': shadows}


def parse(output):
    pattern = r'PROFILE state ([0-9a-f]{2}) ([0-9a-f]{64}) ([0-9a-f]{16384}) ([0-9a-f]{8192}) ([01]{256})'
    state, shadows = None, defaultdict(lambda: defaultdict(int))
    for line in output.splitlines():
        if line.startswith('PROFILE state '):
            match = re.fullmatch(pattern, line)
            if not match or state is not None:
                raise ForgeError('Mesen returned malformed PPU profile evidence.')
            state = (int(match[1], 16), *(bytes.fromhex(match[index]) for index in (2, 3, 4)), match[5])
        elif line.startswith('PROFILE shadow '):
            match = re.fullmatch(r'PROFILE shadow ([0-9]+) ([0-9]+) ([0-9]+)', line)
            if not match:
                raise ForgeError('Mesen returned malformed PPUCTRL shadow evidence.')
            address, value, count = map(int, match.groups())
            if not 0 <= address < 0x800 or not 0 <= value <= 255 or count < 1:
                raise ForgeError('Mesen returned an invalid PPUCTRL shadow observation.')
            shadows[address][value] += count
    if state is None:
        raise ForgeError('Mesen did not capture the requested PPU profile evidence.')
    control, palette, *_ = state
    if any(value >= 64 for value in palette):
        raise ForgeError('Mesen returned invalid NES palette values.')
    candidates = [{'address': address, 'writes': sum(values.values()), 'values': sorted(values),
                   'matches_snapshot': control in values} for address, values in shadows.items()]
    candidates.sort(key=lambda row: (-len(row['values']), -row['writes'], row['address']))
    return (*state, candidates)


def scratch_ranges(touched):
    return [{'address': match.start(), 'length': len(match[0])}
            for match in re.finditer(r'0{3,}', touched)]


def crop(points):
    if not points:
        return ()
    left, top = min(x for x, _ in points), min(y for _, y in points)
    return tuple((x - left, y - top) for x, y in points)


def tile_shape(tile):
    # Glyph masks ignore color and surrounding transparent pixels.
    return crop([(x, y) for y in range(8) for x in range(8)
                 if (tile[y] | tile[y + 8]) & (0x80 >> x)])


def font_candidates(pattern, nametables, labels):
    shapes = defaultdict(list)
    for index in range(256):
        shapes[tile_shape(pattern[index * 16:(index + 1) * 16])].append(index)
    visible = set(nametables)
    templates = {char: crop([(x, y) for y, row in enumerate(bytes.fromhex(encoded))
                            for x in range(5) if row & (16 >> x)]) for char, encoded in graphics.FONT.items()}
    templates[' '] = ()
    candidates = {}
    for char, shape in templates.items():
        matches = shapes.get(shape, [])
        used = [index for index in matches if index in visible]
        if len(used) == 1 or len(matches) == 1:
            candidates[char] = (used or matches)[0]
    hinted = defaultdict(set)
    for label in labels:
        start = label['address'] - 0x2000
        for char, index in zip(label['text'], nametables[start:start + len(label['text'])]):
            hinted[char].add(index)
    anchors = {char: next(iter(indices)) for char, indices in hinted.items() if len(indices) == 1}
    if len(anchors) != len(hinted) or len(set(anchors.values())) != len(anchors):
        raise ForgeError('Text anchors conflict. Check the replay frame and nametable row addresses.')
    for char in list(candidates):
        if candidates[char] in anchors.values() and char not in anchors:
            del candidates[char]
    return dict(sorted({**candidates, **anchors}.items())), sorted(anchors)
