"""Validated, portable source projects and edit transactions."""

from collections import deque
from copy import deepcopy
import re

WIDTH, HEIGHT = 12, 10
MIN_WIDTH, MAX_WIDTH = 12, 24
MIN_HEIGHT, MAX_HEIGHT = 10, 20
MAX_ROOMS = 64
# Each theme supplies four background subpalettes (a, b, c per entry):
# floor, wall, exit and hazard.
THEMES = {
    'tidal': ((0x01, 0x1C, 0x2C), (0x01, 0x11, 0x21), (0x01, 0x14, 0x24), (0x01, 0x16, 0x26)),
    'foundry': ((0x06, 0x16, 0x27), (0x06, 0x17, 0x28), (0x06, 0x1A, 0x2A), (0x06, 0x15, 0x25)),
    'canopy': ((0x09, 0x19, 0x29), (0x09, 0x1A, 0x2A), (0x09, 0x12, 0x22), (0x09, 0x16, 0x26)),
    'lunar': ((0x02, 0x13, 0x33), (0x02, 0x14, 0x34), (0x02, 0x15, 0x35), (0x02, 0x16, 0x26)),
}
CELLS = '.#S*DXE'
ENGINES = ('room', 'platformer')
TITLE = r'[A-Z0-9 .!?-]+'
MAX_ENEMIES = 8
MAX_TILES = 512


def validate_tiles(tiles):
    if not isinstance(tiles, list) or not 1 <= len(tiles) <= MAX_TILES:
        raise ForgeError(f'A graphic edit needs 1–{MAX_TILES} tiles.')
    seen = set()
    for edit in tiles:
        fields(edit, 'index pixels', 'Tile')
        index = edit['index']
        if type(index) is not int or not 0 <= index < MAX_TILES or index in seen:
            raise ForgeError('Tile indexes must be unique and between 0 and 511.')
        seen.add(index)
        pixels = edit['pixels']
        if (not isinstance(pixels, list) or len(pixels) != 8
                or any(not isinstance(row, list) or len(row) != 8
                       or any(type(p) is not int or not 0 <= p <= 3 for p in row) for row in pixels)):
            raise ForgeError('Tile pixels must be an 8 × 8 array with integer values 0–3.')


class ForgeError(ValueError):
    pass


def fields(obj, expected, context):
    if not isinstance(obj, dict) or set(obj) != set(expected.split()):
        raise ForgeError(f'{context} requires these fields: {expected}')


def label(text, context, limit):
    if not isinstance(text, str) or len(text) > limit or not re.fullmatch(TITLE, text) or not text.strip():
        raise ForgeError(f'{context} needs 1–{limit} characters from A–Z, 0–9, spaces or .!?-')


def validate(project, *, room_widths=None):
    if (not isinstance(project, dict) or set(project) - {'room_width', 'room_height', 'tiles', 'engine'}
            != {'version', 'title', 'rooms'}):
        raise ForgeError('Project requires these fields: version title rooms')
    if 'engine' in project and project['engine'] not in ENGINES:
        raise ForgeError(f'Engine must be one of {", ".join(ENGINES)}.')
    width = project.get('room_width', WIDTH)
    height = project.get('room_height', HEIGHT)
    if type(width) is not int or not MIN_WIDTH <= width <= MAX_WIDTH:
        raise ForgeError(f'Room width must be {MIN_WIDTH}-{MAX_WIDTH}.')
    if type(height) is not int or not MIN_HEIGHT <= height <= MAX_HEIGHT:
        raise ForgeError(f'Room height must be {MIN_HEIGHT}-{MAX_HEIGHT}.')
    if width * height > 255:
        raise ForgeError('Room width times height must stay within 255 cells.')
    if width > WIDTH and height > HEIGHT:
        raise ForgeError('Rooms scroll on one axis: use a wider room or a taller room, not both.')
    if 'tiles' in project:
        validate_tiles(project['tiles'])
    if type(project['version']) is not int or project['version'] != 1:
        raise ForgeError('Project version must be 1.')
    label(project['title'], 'Game title', 22)
    rooms = project['rooms']
    if not isinstance(rooms, list) or not 1 <= len(rooms) <= MAX_ROOMS:
        raise ForgeError(f'A project needs 1–{MAX_ROOMS} rooms.')
    for index, room in enumerate(rooms, 1):
        validate_room(room, index, widths=room_widths or (width,), height=height)
    return project


def validate_room(room, index, *, widths=(WIDTH,), height=HEIGHT):
    context = f'Room {index}'
    fields(room, 'name theme map', context)
    label(room['name'], f'{context} name', 20)
    if not isinstance(room['theme'], str) or room['theme'] not in THEMES:
        raise ForgeError(f'{context} theme must be one of {", ".join(THEMES)}.')
    rows = room['map']
    width = len(rows[0]) if isinstance(rows, list) and rows and isinstance(rows[0], str) else 0
    if (width not in widths or not isinstance(rows, list) or len(rows) != height
            or any(not isinstance(row, str) or len(row) != width or set(row) - set(CELLS) for row in rows)):
        raise ForgeError(f'{context} needs {height} rows of {" or ".join(map(str, widths))} cells using {CELLS}.')
    flat = ''.join(rows)
    if flat.count('S') != 1 or flat.count('D') != 1 or not 1 <= flat.count('*') <= 12:
        raise ForgeError(f'{context} needs exactly one spawn, one exit and 1–12 cores.')
    if flat.count('E') > MAX_ENEMIES:
        raise ForgeError(f'{context} can hold at most {MAX_ENEMIES} enemies.')
    if any(row.count('*') > 5 for row in rows):
        raise ForgeError(f'{context} can show up to five cores on one row.')
    if (rows[0] != '#' * width or rows[-1] != '#' * width
            or any(row[0] != '#' or row[-1] != '#' for row in rows)):
        raise ForgeError(f'{context} needs walls along its entire border.')

    # The exit tile can be crossed before it is unlocked, just as in the game.
    start = divmod(flat.index('S'), width)
    visited = {start}
    queue = deque([start])
    while queue:
        y, x = queue.popleft()
        for pos in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            ny, nx = pos
            if pos not in visited and rows[ny][nx] not in '#X':
                visited.add(pos)
                queue.append(pos)
    if any(divmod(i, width) not in visited for i, tile in enumerate(flat) if tile in '*D'):
        raise ForgeError(f'{context} has a core or exit unreachable from the spawn.')


def apply_plan(project, plan):
    validate(project)
    width = project.get('room_width', WIDTH)
    height = project.get('room_height', HEIGHT)
    fields(plan, 'summary operations', 'Plan')
    if not isinstance(plan['summary'], str) or not 1 <= len(plan['summary'].strip()) <= 400:
        raise ForgeError('Plan summary needs 1–400 characters.')
    operations = plan['operations']
    if not isinstance(operations, list) or not 1 <= len(operations) <= 32:
        raise ForgeError('A plan needs 1–32 operations.')
    updated = deepcopy(project)
    for operation in operations:
        if not isinstance(operation, dict):
            raise ForgeError('Each operation must be an object.')
        action = operation.get('op')
        if action == 'set_title':
            fields(operation, 'op title', action)
            updated['title'] = operation['title']
            continue
        if action == 'append_room':
            fields(operation, 'op room', action)
            updated['rooms'].append(deepcopy(operation['room']))
            continue
        if action not in ('replace_room', 'set_theme', 'set_cell'):
            raise ForgeError(f'Unknown operation {action!r}.')
        allowed = {'replace_room': 'room', 'set_theme': 'theme', 'set_cell': 'x y tile'}
        fields(operation, f'op index {allowed[action]}', action)
        index = operation['index']
        if type(index) is not int or not 0 <= index < len(updated['rooms']):
            raise ForgeError('Room index is zero-based and must refer to an existing room.')
        if action == 'replace_room':
            updated['rooms'][index] = deepcopy(operation['room'])
        elif action == 'set_theme':
            updated['rooms'][index]['theme'] = operation['theme']
        else:
            # A preceding replace/append operation may have proposed malformed source.
            room = updated['rooms'][index]
            fields(room, 'name theme map', f'Room {index + 1}')
            rows = room['map']
            x, y, tile = (operation[key] for key in ('x', 'y', 'tile'))
            if (type(x) is not int or not 0 <= x < width or type(y) is not int or not 0 <= y < height
                    or not isinstance(tile, str) or len(tile) != 1 or tile not in CELLS):
                raise ForgeError('set_cell requires a zero-based coordinate and one valid tile.')
            if (not isinstance(rows, list) or len(rows) != height
                    or any(not isinstance(row, str) or len(row) != width for row in rows)):
                raise ForgeError(f'set_cell requires a {width} × {height} room map.')
            rows[y] = rows[y][:x] + tile + rows[y][x + 1:]
    return validate(updated)
