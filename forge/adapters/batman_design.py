"""Compile a short expansion brief into playable Batman encounters."""

import hashlib
from itertools import groupby
import random
import re

from ..project import ForgeError, fields
from . import batman_art, batman_relay

DEFAULT_BRIEF = ('Create a stormwater cistern with a wall-jump shaft, a flooded trench, '
                 'an upper route, and mixed enemy encounters.')
THEME_WORDS = {
    'cistern': ('cistern', 'sewer', 'water', 'flood', 'drain', 'reservoir'),
    'substation': ('substation', 'electric', 'power', 'reactor', 'generator', 'relay'),
    'rooftop': ('roof', 'skyline', 'tower', 'gotham', 'aerial'),
    'foundry': ('foundry', 'forge', 'factory', 'furnace', 'steel', 'industrial'),
}
TITLES = {'cistern': 'Stormwater Cistern', 'substation': 'Blackout Substation',
          'rooftop': 'Midnight Rooftops', 'foundry': 'Ironworks at Midnight'}
ROOMS = ('trench', 'catwalk', 'terrace')
FOCUS = {
    'precision': 'Place fewer enemies and give the player room to judge the jumps.',
    'combat': 'Place the densest encounter across several terrain heights.',
    'recovery': 'Leave a respite before the next demanding section.',
}
ENEMIES = {5: (0, 3, -1), 7: (0, 5, -1), 9: (0, 1, -1), 10: (0x40, 3, 7)}
ENCOUNTER_COUNT = len(batman_relay.ACTORS)


def design_context():
    room = {
        'type': 'object', 'additionalProperties': False, 'required': ['layout', 'focus'],
        'properties': {'layout': {'enum': list(ROOMS)}, 'focus': {'enum': list(FOCUS)}},
    }
    schema = {
        '$schema': 'https://json-schema.org/draft/2020-12/schema',
        'type': 'object', 'additionalProperties': False,
        'required': ['version', 'title', 'theme', 'rooms'],
        'properties': {
            'version': {'const': 1},
            'title': {'type': 'string', 'maxLength': 24, 'pattern': '^[A-Za-z0-9]+(?: [A-Za-z0-9]+)*$'},
            'theme': {'enum': list(THEME_WORDS)},
            'rooms': {'type': 'array', 'minItems': 3, 'maxItems': 3, 'items': room, 'allOf': [
                {'contains': {'type': 'object', 'required': [key], 'properties': {key: {'const': value}}}, 'maxContains': 1}
                for key, values in (('layout', ROOMS), ('focus', FOCUS)) for value in values
            ]},
        },
    }
    return {
        'game': 'Batman: The Video Game (USA)',
        'constraints': [
            'Eight screen widths. A wall-jump shaft always comes first. Your rooms follow in order.',
            'Trench is a recessed floor, catwalk has a raised deck, and terrace uses stepped landings.',
            'Use each layout and focus once. Order them to introduce a skill, vary pressure, and give a respite.',
            'Themes supply background art. Combat uses native enemies. Water, electricity, and machinery are decorative. '
            'The stage cannot add damaging terrain, new weapon mechanics, or a boss.',
            'Choose from the available features. Studio places tiles and actors and verifies the build locally.',
        ],
        'focus': FOCUS, 'schema': schema, 'example': local_plan(DEFAULT_BRIEF),
    }


def clean_brief(brief):
    if not isinstance(brief, str) or not 1 <= len(brief.strip()) <= 800:
        raise ForgeError('Describe the expansion in 1–800 characters.')
    return brief.strip()


def local_plan(brief):
    lower = brief.casefold()
    theme = max(THEME_WORDS, key=lambda name: sum(word in lower for word in THEME_WORDS[name]))
    positions = {room: lower.find(room) for room in ROOMS}
    rooms = sorted(ROOMS, key=lambda room: positions[room] if positions[room] >= 0 else len(lower))
    quoted_title = re.search(r'\b(?:called|named|titled)\s+["“]([A-Za-z0-9]+(?: [A-Za-z0-9]+)*)["”]', brief, re.I)
    title = quoted_title[1] if quoted_title and len(quoted_title[1]) <= 24 else TITLES[theme]
    focus = {'trench': 'recovery', 'catwalk': 'precision', 'terrace': 'combat'}
    for layout in rooms:
        if re.search(rf'\b(?:quiet|safe|restful)\s+{layout}\b', lower):
            former = next(room for room, role in focus.items() if role == 'recovery')
            focus[former], focus[layout] = focus[layout], 'recovery'
    return {'version': 1, 'title': title, 'theme': theme,
            'rooms': [{'layout': layout, 'focus': focus[layout]} for layout in rooms]}


def validate_plan(plan):
    fields(plan, 'version title theme rooms', 'Expansion design')
    if type(plan['version']) is not int or plan['version'] != 1:
        raise ForgeError('Expansion design version must be 1.')
    if not isinstance(plan['theme'], str) or plan['theme'] not in batman_art.THEMES:
        raise ForgeError('Choose a supported theme for this ROM.')
    rooms = plan['rooms']
    if not isinstance(rooms, list) or len(rooms) != len(ROOMS):
        raise ForgeError('Expansion design needs three rooms.')
    for room in rooms:
        fields(room, 'layout focus', 'Each room')
    for key, values in (('layout', ROOMS), ('focus', FOCUS)):
        entries = [room[key] for room in rooms]
        if any(value not in values for value in entries) or any(entries.count(value) != 1 for value in values):
            raise ForgeError(f'Use each room {key} exactly once: {", ".join(values)}.')
    if (not isinstance(plan['title'], str) or len(plan['title']) > 24
            or not re.fullmatch(r'[A-Za-z0-9]+(?: [A-Za-z0-9]+)*', plan['title'])):
        raise ForgeError('Use a title of up to 24 letters, digits and spaces.')
    return plan


def native_encounters(design):
    focused = isinstance(design, dict) and 'focus' in design
    fields(design, 'theme rooms encounters focus' if focused else 'theme rooms encounters', 'Generated stage design')
    theme, rooms = design['theme'], design['rooms']
    if not isinstance(theme, str) or theme not in batman_art.THEMES:
        raise ForgeError('Choose a supported theme for this ROM.')
    if not isinstance(rooms, list) or len(rooms) != len(ROOMS) or any(rooms.count(room) != 1 for room in ROOMS):
        raise ForgeError('Use each room layout exactly once.')
    if focused:
        focus = design['focus']
        if not isinstance(focus, list) or len(focus) != len(FOCUS) or any(focus.count(role) != 1 for role in FOCUS):
            raise ForgeError('Use each room focus exactly once.')
    placements = design['encounters']
    if not isinstance(placements, list) or len(placements) != ENCOUNTER_COUNT:
        raise ForgeError('A generated stage needs nine encounter placements.')
    actors = []
    previous_x = 399
    for placement in placements:
        if (not isinstance(placement, list) or len(placement) != 2
                or any(type(value) is not int for value in placement)):
            raise ForgeError('Give each encounter a horizontal position and enemy type.')
        x, enemy = placement
        if not previous_x + 1 <= x < 1984 or enemy not in ENEMIES:
            raise ForgeError('Keep encounters in increasing order after the shaft and before the exit.')
        actors.append((x, enemy, *ENEMIES[enemy]))
        previous_x = x
    return actors


def validate(stage):
    actors = native_encounters(stage['design'])
    rows = batman_relay.validate_map(stage['map'], actors=actors, tall=True)
    if (any(rows[y][5] != '#' for y in range(3, 9))
            or any(rows[y][7] != '#' for y in range(7, 13))
            or any(rows[y][6] in batman_relay.SOLID for y in range(3, 12))):
        raise ForgeError('Keep the two shaft walls and the open gap between them.')
    return stage


def tiled_map(stage):
    """Export geometry and pacing as a self-contained Tiled inspection map."""
    width, height = 32, 16
    next_object = 1

    def rectangle(name, x, y, w, h, *, kind=''):
        nonlocal next_object
        obj = {'id': next_object, 'name': name, 'type': kind, 'x': x, 'y': y,
               'width': w, 'height': h, 'rotation': 0, 'visible': True}
        next_object += 1
        return obj

    solids, scenery = [], []
    for y, row in enumerate(stage['map']):
        x = 0
        for tile, run in groupby(row):
            length = sum(1 for _ in run)
            if tile != '.':
                solid = tile in batman_relay.SOLID
                objects = solids if solid else scenery
                objects.append(rectangle(tile, x * width, y * height, length * width, height,
                                         kind='Solid' if solid else 'Decoration'))
            x += length

    actors = []
    for x, action, _, _, offset in native_encounters(stage['design']):
        y = (batman_relay.surface(stage['map'], x // width) - 1) * height + offset
        actors.append(rectangle(f'Enemy {action}', x, y, 0, 0, kind='Enemy') | {'point': True})

    design = stage['design']
    rooms = [rectangle(layout.title(), (14 + index * 14) * width, 0, 14 * width, height * batman_relay.HEIGHT,
                       kind=focus) for index, (layout, focus) in enumerate(
                           zip(design['rooms'], design.get('focus', ['', '', ''])))]
    layers = [
        {'id': index, 'type': 'objectgroup', 'name': name, 'color': color, 'objects': objects,
         'opacity': opacity, 'visible': True, 'draworder': 'topdown'}
        for index, (name, color, opacity, objects) in enumerate((
            ('Rooms', '#4da6ca', 0.4, rooms), ('Decoration', '#8b7cab', 0.7, scenery),
            ('Solid terrain', '#e9a153', 1, solids), ('Enemy spawns', '#e06472', 1, actors),
        ), 1)
    ]
    return {'type': 'map', 'version': '1.10', 'orientation': 'orthogonal', 'renderorder': 'right-down',
            'infinite': False, 'width': batman_relay.WIDTH, 'height': batman_relay.HEIGHT,
            'tilewidth': width, 'tileheight': height, 'tilesets': [], 'nextlayerid': len(layers) + 1,
            'nextobjectid': next_object, 'layers': layers}


def create(brief, plan=None, *, variation=0):
    plan = validate_plan(plan if plan is not None else local_plan(clean_brief(brief)))
    # The same design can be reproduced from the exported plan alone.
    seed_material = (plan['title'].casefold(), plan['theme'], [(room['layout'], room['focus']) for room in plan['rooms']])
    seed = int.from_bytes(hashlib.sha256(repr(seed_material).encode()).digest()[:8], 'big')
    rng = random.Random(seed + variation)
    grid = [['.'] * batman_relay.WIDTH for _ in range(batman_relay.HEIGHT)]

    def fill(column, height, marker='#'):
        grid[height][column] = marker
        for y in range(height + 1, min(height + 3, batman_relay.HEIGHT)):
            grid[y][column] = '='

    for column, height in enumerate([12] * 7 + [7] * 4 + [9, 10, 11]):
        fill(column, height)
    for y in range(3, 9):
        grid[y][5] = '#'
    for y in range(7, 13):
        for column in range(7, 11):
            grid[y][column] = '#'

    profiles = {
        'trench': [12, 11, 11, 13, 13, 13, 11, 11, 10, 10, 11, 12, 12, 12],
        'catwalk': [12, 11, 10, 10, 12, 12, 12, 12, 12, 10, 10, 11, 12, 12],
        'terrace': [12, 12, 11, 10, 10, 11, 12, 11, 11, 9, 9, 11, 12, 12],
    }
    encounters = {'precision': ((3, 7), (8, 9)), 'combat': ((2, 5), (5, 7), (8, 10), (11, 9)),
                  'recovery': ((1, 9), (4, 5), (7, 7))}
    placements = []
    for room_index, room in enumerate(plan['rooms']):
        start = 14 + 14 * room_index
        layout, focus = room['layout'], room['focus']
        heights = profiles[layout]
        if rng.randrange(2):
            heights = heights[::-1]
        for offset, height in enumerate(heights):
            fill(start + offset, height)
        if layout == 'catwalk':
            for offset in range(4, 9):
                grid[8][start + offset] = 'P'
        for offset, enemy in encounters[focus]:
            while heights[offset] == 13 or (placements and (start + offset) * 32 + 16 - placements[-1][0] < 64):
                offset += 1
            x = (start + offset) * 32 + 16
            placements.append([x, enemy])
    for column in range(56, 64):
        fill(column, 12 if column < 59 else 11)

    motif = {'foundry': 'ugs', 'cistern': 'wli', 'substation': 'ssg', 'rooftop': 'uwl'}[plan['theme']]
    for start in (1, 12, 18, 29, 39, 50, 56):
        y = rng.randrange(2, 7)
        width = rng.randrange(3, 8)
        for offset in range(width):
            if grid[y][start + offset] == '.':
                grid[y][start + offset] = motif[offset % len(motif)]
        for column in (start, start + width - 1):
            for row in range(y + 1, min(y + 4, 9)):
                if grid[row][column] == '.':
                    grid[row][column] = 'w'
    for y in range(5, 11):
        grid[y][59] = 'w'
        grid[y][63] = 'w'
    for x in range(59, 64):
        grid[5][x] = 's'

    design = {'theme': plan['theme'], 'rooms': [room['layout'] for room in plan['rooms']],
              'focus': [room['focus'] for room in plan['rooms']], 'encounters': placements}
    return validate({'title': plan['title'], 'map': [''.join(row) for row in grid], 'design': design})
