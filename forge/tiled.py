"""Tiled JSON map import and export for room projects."""

import json

from .project import (CELLS, HEIGHT, MAX_HEIGHT, MAX_ROOMS, MAX_WIDTH, MIN_HEIGHT, MIN_WIDTH,
                      THEMES, WIDTH, ForgeError, validate)

# Flip, rotation and hex-rotation flags live above the tile ID.
FLAGS = 0xF0000000
DEFAULT_LEGEND = {'.': 1, '#': 2, 'S': 3, '*': 4, 'D': 5, 'X': 6, 'E': 7}


def read_legend(value):
    if not isinstance(value, dict) or not value:
        raise ForgeError('A legend maps Tiled tile IDs to room cells.')
    result = {}
    for key, cell in value.items():
        try:
            number = int(key)
        except (TypeError, ValueError):
            raise ForgeError(f'Legend key {key!r} must be a tile ID.') from None
        if number < 0 or not isinstance(cell, str) or len(cell) != 1 or cell not in CELLS:
            raise ForgeError('Legend values must be one of . # S * D X.')
        if number in result:
            raise ForgeError(f'Legend repeats tile ID {number}.')
        result[number] = cell
    return result


def map_properties(tiled):
    result = {}
    for item in tiled.get('properties') or []:
        if isinstance(item, dict) and isinstance(item.get('name'), str):
            result[item['name']] = item.get('value')
    return result


def json_list(value):
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError:
            return []
        return parsed if isinstance(parsed, list) else []
    return []


def layer_data(tiled, name=None):
    layers = tiled.get('layers')
    if not isinstance(layers, list):
        raise ForgeError('The Tiled map has no layers.')
    candidates = [layer for layer in layers if isinstance(layer, dict) and layer.get('type') == 'tilelayer']
    if name is not None:
        candidates = [layer for layer in candidates if layer.get('name') == name]
        if not candidates:
            raise ForgeError(f'The Tiled map has no tile layer named {name}.')
    elif len(candidates) > 1:
        raise ForgeError('Choose one tile layer with --layer.')
    if not candidates:
        raise ForgeError('The Tiled map has no tile layer.')
    data = candidates[0].get('data')
    if not isinstance(data, list) or len(data) != tiled['width'] * tiled['height']:
        raise ForgeError('The Tiled layer data does not match the map size.')
    return data


def import_map(tiled, legend=None, *, layer=None, title=None, theme=None, room_width=None, room_height=None):
    """Cut a finite orthogonal Tiled map into rooms, row-major."""
    if not isinstance(tiled, dict) or tiled.get('orientation') != 'orthogonal' or tiled.get('infinite') is not False:
        raise ForgeError('Use a finite orthogonal Tiled JSON map.')
    properties = map_properties(tiled)
    width, height = tiled.get('width'), tiled.get('height')
    if type(width) is not int or type(height) is not int or not width or not height:
        raise ForgeError('The Tiled map has no usable size.')
    room_width = room_width or properties.get('room_width') or WIDTH
    room_height = room_height or properties.get('room_height') or HEIGHT
    if type(room_width) is not int or not MIN_WIDTH <= room_width <= MAX_WIDTH:
        raise ForgeError(f'Room width must be {MIN_WIDTH}-{MAX_WIDTH}.')
    if type(room_height) is not int or not MIN_HEIGHT <= room_height <= MAX_HEIGHT:
        raise ForgeError(f'Room height must be {MIN_HEIGHT}-{MAX_HEIGHT}.')
    if width % room_width or height % room_height:
        raise ForgeError(f'The Tiled map needs a width divisible by {room_width} and a height divisible by {room_height}.')
    count = width // room_width * height // room_height
    if not 1 <= count <= MAX_ROOMS:
        raise ForgeError(f'This map cuts into {count} rooms; a project holds 1-{MAX_ROOMS}.')
    data = layer_data(tiled, layer)
    if legend is None:
        legend = json.loads(properties['legend']) if isinstance(properties.get('legend'), str) else None
    legend = read_legend(legend)
    title = title or properties.get('title') or 'TILED MAP'
    names = json_list(properties.get('room_names'))
    themes = json_list(properties.get('room_themes'))
    rooms = []
    index = 0
    for room_row in range(height // room_height):
        for room_column in range(width // room_width):
            rows = []
            for y in range(room_height):
                line = []
                for x in range(room_width):
                    value = data[(room_row * room_height + y) * width + room_column * room_width + x]
                    if type(value) is not int:
                        raise ForgeError('The Tiled layer contains a non-numeric tile entry.')
                    tile = value & ~FLAGS & 0xFFFFFFFF
                    if tile not in legend:
                        raise ForgeError(f'Tile ID {tile} is not in the legend.')
                    line.append(legend[tile])
                rows.append(''.join(line))
            name = names[index] if index < len(names) and isinstance(names[index], str) else f'ROOM {index + 1:02d}'
            room_theme = theme or (themes[index] if index < len(themes) and themes[index] in THEMES else 'tidal')
            rooms.append({'name': name, 'theme': room_theme, 'map': rows})
            index += 1
    project = {'version': 1, 'title': title, 'rooms': rooms}
    if room_width != WIDTH:
        project['room_width'] = room_width
    if room_height != HEIGHT:
        project['room_height'] = room_height
    return validate(project)


def export_map(project, legend=None):
    """Lay every room in one row of a Tiled map, with round-trip properties."""
    validate(project)
    if legend is None:
        pairs = dict(DEFAULT_LEGEND)
    else:
        pairs = {cell: number for number, cell in read_legend(legend).items()}
        missing = [cell for cell in CELLS if cell not in pairs]
        if missing:
            raise ForgeError(f'The export legend is missing {", ".join(missing)}.')
    rooms = project['rooms']
    room_width = project.get('room_width', WIDTH)
    room_height = project.get('room_height', HEIGHT)
    width, height = room_width * len(rooms), room_height
    data = [0] * (width * height)
    for index, room in enumerate(rooms):
        for y, row in enumerate(room['map']):
            for x, cell in enumerate(row):
                data[y * width + index * room_width + x] = pairs[cell]
    return {
        'type': 'map', 'version': '1.10', 'tiledversion': '1.10.2',
        'orientation': 'orthogonal', 'renderorder': 'right-down', 'infinite': False,
        'width': width, 'height': height, 'tilewidth': 8, 'tileheight': 8,
        'nextlayerid': 2, 'nextobjectid': 1,
        'layers': [{
            'id': 1, 'name': 'Level', 'type': 'tilelayer', 'x': 0, 'y': 0,
            'width': width, 'height': height, 'opacity': 1, 'visible': True, 'data': data,
        }],
        'tilesets': [{
            'firstgid': 1, 'name': 'forge-cells', 'tilewidth': 8, 'tileheight': 8,
            'tilecount': max(pairs.values()), 'columns': max(pairs.values()),
            'margin': 0, 'spacing': 0,
        }],
        'properties': [
            {'name': 'title', 'type': 'string', 'value': project['title']},
            {'name': 'room_width', 'type': 'int', 'value': room_width},
            {'name': 'room_height', 'type': 'int', 'value': room_height},
            {'name': 'legend', 'type': 'string', 'value': json.dumps({str(number): cell for cell, number in sorted(pairs.items())})},
            {'name': 'room_names', 'type': 'string', 'value': json.dumps([room['name'] for room in rooms])},
            {'name': 'room_themes', 'type': 'string', 'value': json.dumps([room['theme'] for room in rooms])},
        ],
    }
