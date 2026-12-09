"""Native map inspection for the revision-matched Moonwell layouts."""

from base64 import b64encode
from struct import pack
from zlib import compress, crc32

# File offsets for the 32px map, 16px tile definitions and tile attributes.
# CHR page order and RGB palette are from the supported cartridge in play.
STREET = (0x147f8, 0x14660, 0x14c1c, (72, 73, 112, 113),
          '000000 bc1900 f7b400 ffda9a 000000 0072a4 e7d5c4 8179ff '
          '000000 5b6a00 00ab00 f8f8f8 000000 000000 f7b400 ffffff')
CAVE = (0x14dac, 0x14c9c, 0x15344, (112, 113, 114, 115),
        '000000 525252 18e2e5 ffffff 000000 102f00 b15400 f7b400 '
        '000000 000000 5f0000 220edc 000000 000000 f7b400 ffffff')
SECTION_NAMES = ('Hillside Outskirts', 'Reservoir Tunnels', 'Warden Courtyard')
ROLES = {'t': 'ground', 's': 'overhead', 'j': 'jumping', 'w': 'fixed ranged',
         'f': 'airborne', 'b': 'boss', 'g': 'shielded ground'}
# Signals used by the extension engine. Cases begin at observed RAM states in
# the completion trace and run with controller inputs from a fresh boot.
GAMEPLAY = {
    'exit': [[0x41, 1], [0x9f, 1]],
    'cases': [
        {'id': 'hillside-rush', 'label': 'Hillside · repeat jump and fire',
         'enter': [[0x41, 0x39], [0x64, 0x13]], 'goal': [[0x41, 0x3a]],
         'frames': 2500, 'held': 128, 'pulses': [[1, 48, 24], [2, 10, 5]]},
        {'id': 'spillway-single-jump', 'label': 'Spillway · single jumps',
         'enter': [[0x41, 0x3a], [0x64, 0x4a]], 'goal': [[0x41, 0x3a], [0x64, 0x59, 0x8e]],
         'frames': 850, 'held': 128, 'pulses': [[1, 76, 27], [2, 10, 5]]},
        {'id': 'courtyard-no-fire', 'label': 'Courtyard · follow the route without firing',
         'enter': [[0x41, 0x3b], [0x64, 0x13]], 'goal': [[0x41, 0x3b], [0x64, 0x81, 0x8e]],
         'frames': 2800, 'keep': 253},
        {'id': 'warden-fixed-position', 'label': 'Warden · fight without directional inputs',
         'enter': [[0x41, 0x3b], [0x64, 0x83]], 'goal': [[0x9f, 1]], 'frames': 1650, 'keep': 3},
    ],
}


def with_spillway(approach, beyond):
    cases = [
        {**case, 'enter': [[0x41, 0x3a], [0x64, approach]],
         'goal': [[0x41, 0x3a], [0x64, beyond, 0x8e]]}
        if case['id'] == 'spillway-single-jump' else case for case in GAMEPLAY['cases']
    ]
    return {**GAMEPLAY, 'cases': cases}


def png(width, rows):
    def chunk(kind, payload):
        return pack('>I', len(payload)) + kind + payload + pack('>I', crc32(kind + payload))

    header = pack('>IIBBBBB', width, len(rows), 8, 2, 0, 0, 0)
    scanlines = b''.join(b'\0' + row for row in rows)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) + chunk(b'IDAT', compress(scanlines)) + chunk(b'IEND', b'')


def ground_heights(binary, terrain, kit):
    """Return the row of each 16px ground surface supported by the bottom row."""
    mega, _, attrs, _, _ = kit
    collision = []
    for row in terrain:
        upper, lower = [], []
        for tile in row:
            cells = binary[mega + tile * 4:mega + tile * 4 + 4]
            nw, sw, ne, se = (bool(binary[attrs + cell] & 0x80) for cell in cells)
            upper.extend((nw, ne))
            lower.extend((sw, se))
        collision.extend((upper, lower))
    return ground_surfaces(collision)


def ground_surfaces(collision):
    surfaces = []
    for column in zip(*collision):
        surface = None
        for y in range(len(column) - 1, -1, -1):
            if not column[y]:
                break
            surface = y
        surfaces.append(surface)
    return surfaces


def review_section(binary, terrain, actors, kit, name, chr_start):
    mega, small, attrs, banks, palette = kit
    patterns = b''.join(binary[chr_start + page * 1024:chr_start + (page + 1) * 1024] for page in banks)
    rgb = bytes.fromhex(palette)
    colors = [rgb[i:i + 3] for i in range(0, len(rgb), 3)]
    collision = []
    scanlines = [bytearray() for _ in range(len(terrain) * 32)]
    tiles = {}

    def native_tile(tile):
        pixels = [[b''] * 32 for _ in range(32)]
        cells = binary[mega + tile * 4:mega + tile * 4 + 4]
        for quadrant, cell in enumerate(cells):
            ox, oy = quadrant // 2 * 16, quadrant % 2 * 16
            color = 4 * (binary[attrs + cell] & 3)
            for square, pattern in enumerate(binary[small + 4 * cell:small + 4 * cell + 4]):
                bits = patterns[pattern * 16:pattern * 16 + 16]
                dx, dy = square % 2 * 8, square // 2 * 8
                for y in range(8):
                    for x in range(8):
                        index = (bits[y] >> (7 - x) & 1) | ((bits[y + 8] >> (7 - x) & 1) << 1)
                        pixels[oy + dy + y][ox + dx + x] = colors[color + index]
        return [b''.join(row) for row in pixels], [bool(binary[attrs + cell] & 0x80) for cell in cells]

    for y, row in enumerate(terrain):
        upper, lower = [], []
        for tile in row:
            if tile not in tiles:
                tiles[tile] = native_tile(tile)
            pixels, solid = tiles[tile]
            for scan, line in enumerate(pixels):
                scanlines[y * 32 + scan].extend(line)
            upper.extend((solid[0], solid[2]))
            lower.extend((solid[1], solid[3]))
        collision.extend((upper, lower))

    steps = ground_surfaces(collision)
    runs = []
    for left in range(0, len(steps), 16):
        floor = steps[left:left + 16]
        runs.append({'screen': left // 16 + 1, 'heights': len(set(floor) - {None}),
                     'gap_cells': floor.count(None)})
    findings = []
    flat_start, flat = longest_run(steps)
    if flat >= 24:
        first_screen = flat_start // 16 + 1
        last_screen = (flat_start + flat - 1) // 16 + 1
        findings.append(f'Longest level stretch of ground is {flat * 16} px (screens {first_screen}–{last_screen}).')
    roles = {ROLES[actor['marker']] for actor in actors if actor['marker'] != 'b'}
    if len(actors) >= 3 and len(roles) == 1:
        findings.append('One enemy role covers this entire section.')
    for actor in actors:
        x, y = actor['x'] // 16, actor['y'] // 16
        if collision[y][x]:
            findings.append(f'Spawn {actor["marker"]} starts in solid terrain on screen {x // 16 + 1}.')
    for left, right in zip(actors, actors[1:]):
        if right['x'] - left['x'] < 32 and abs(right['y'] - left['y']) < 32:
            findings.append(f'Check spawn spacing near screen {right["x"] // 256 + 1}.')
    return {
        'name': name, 'width': len(steps) * 16, 'height': len(collision) * 16,
        'image': b64encode(png(len(steps) * 16, scanlines)).decode('ascii'),
        'collision': [[x * 16, y * 16] for y, row in enumerate(collision) for x, solid in enumerate(row) if solid],
        'actors': actors, 'screens': runs, 'findings': findings, 'longest_flat_px': flat * 16,
        'longest_flat_start_px': flat_start * 16,
        'enemy_roles': sorted(roles),
    }


def longest_run(heights):
    start = best = run = 0
    previous = None
    for index, height in enumerate(heights):
        run = (run + 1 if height == previous else 1) if height is not None else 0
        if run > best:
            start, best = index + 1 - run, run
        previous = height
    return start, best


def review(stage, binary, cart, foes):
    sections = []
    for n, name in enumerate(SECTION_NAMES):
        start = 9 * n
        terrain = [bytes.fromhex(row) for row in stage['map'][start:start + 7]]
        actors = [{'x': x * 32 + 16, 'y': (foes[marker][1] - 0x10) * 16,
                   'marker': marker, 'role': ROLES[marker]}
                  for x, marker in enumerate(stage['map'][start + 8]) if marker != '.']
        sections.append(review_section(binary, terrain, actors, CAVE if n == 1 else STREET, name,
                                       cart.prg_offset + cart.prg_bytes))
    return {'sections': sections}
