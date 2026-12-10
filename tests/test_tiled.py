"""Tiled map import and export for room projects."""

import json
import unittest

from forge import tiled
from forge.project import ForgeError
from forge.resources import ROOT

EXAMPLE = json.loads((ROOT / 'examples' / 'signal-below.json').read_text(encoding='utf-8'))
LEGEND = {'1': '.', '2': '#', '3': 'S', '4': '*', '5': 'D'}


def sample_room(number):
    rows = ['#' * 12] + ['#' + '.' * 10 + '#'] * 8 + ['#' * 12]
    rows[1] = '#S' + '.' * 9 + '#'
    rows[4] = '#' + '.' * 4 + '*' + '.' * 5 + '#'
    rows[8] = '#' + '.' * 9 + 'D#'
    return rows


def grid_map(room_columns, room_rows):
    width, height = 12 * room_columns, 10 * room_rows
    data = [2] * (width * height)
    for room_row in range(room_rows):
        for room_column in range(room_columns):
            for y, line in enumerate(sample_room(room_row * room_columns + room_column)):
                for x, cell in enumerate(line):
                    data[(room_row * 10 + y) * width + room_column * 12 + x] = {
                        '.': 1, '#': 2, 'S': 3, '*': 4, 'D': 5}[cell]
    return {'type': 'map', 'orientation': 'orthogonal', 'infinite': False,
            'width': width, 'height': height, 'tilewidth': 8, 'tileheight': 8,
            'layers': [{'type': 'tilelayer', 'name': 'Level', 'width': width, 'height': height, 'data': data}]}


class TiledTest(unittest.TestCase):
    def test_example_project_round_trips(self):
        exported = tiled.export_map(EXAMPLE)
        self.assertEqual((exported['width'], exported['height']), (24, 10))
        self.assertEqual(len(exported['layers'][0]['data']), 240)
        self.assertEqual(tiled.import_map(exported), EXAMPLE)

    def test_custom_legend_round_trips_through_map_properties(self):
        legend = {'10': '.', '11': '#', '12': 'S', '13': '*', '14': 'D', '15': 'X', '16': 'E'}
        exported = tiled.export_map(EXAMPLE, legend)
        self.assertEqual(exported['tilesets'][0]['tilecount'], 16)
        self.assertEqual(tiled.import_map(exported), EXAMPLE)

    def test_map_slices_into_a_room_grid_and_ignores_flip_flags(self):
        source = grid_map(2, 2)
        source['layers'][0]['data'][0] |= 0x80000000
        source['layers'][0]['data'][1] |= 0x40000000
        imported = tiled.import_map(source, LEGEND, title='GRID TEST', theme='lunar')
        self.assertEqual(len(imported['rooms']), 4)
        self.assertEqual([room['name'] for room in imported['rooms']], ['ROOM 01', 'ROOM 02', 'ROOM 03', 'ROOM 04'])
        self.assertTrue(all(room['theme'] == 'lunar' for room in imported['rooms']))
        self.assertEqual(imported['rooms'][2]['map'], sample_room(2))

    def test_rejects_bad_maps_and_rooms(self):
        exported = tiled.export_map(EXAMPLE)
        with self.assertRaisesRegex(ForgeError, 'finite orthogonal'):
            tiled.import_map({**exported, 'infinite': True})
        with self.assertRaisesRegex(ForgeError, 'divisible'):
            tiled.import_map({**exported, 'width': 13})
        with self.assertRaisesRegex(ForgeError, 'not in the legend'):
            tiled.import_map({**exported, 'layers': [{**exported['layers'][0], 'data': [99] * 240}]})
        with self.assertRaisesRegex(ForgeError, 'tile layer'):
            tiled.import_map(exported, LEGEND, layer='Missing')
        with self.assertRaisesRegex(ForgeError, 'Choose one tile layer'):
            tiled.import_map({**exported, 'layers': exported['layers'] * 2})
        broken = json.loads(json.dumps(EXAMPLE))
        broken['rooms'][0]['map'][8] = '#.........#.'  # drop the exit
        with self.assertRaisesRegex(ForgeError, 'exactly one spawn, one exit'):
            tiled.import_map(tiled.export_map(broken))

    def test_room_capacity_limit_is_enforced(self):
        with self.assertRaisesRegex(ForgeError, '1-64'):
            tiled.import_map(grid_map(8, 9), LEGEND)  # 72 rooms

    def test_wide_project_round_trips(self):
        width = 24
        rows = ['#' * width] + ['#' + '.' * (width - 2) + '#'] * 8 + ['#' * width]
        rows[1] = '#S' + '.' * (width - 3) + '#'
        rows[4] = '#' + '.' * 10 + '*' + '.' * (width - 13) + '#'
        rows[8] = '#' + '.' * (width - 3) + 'D#'
        wide = {'version': 1, 'room_width': width, 'title': 'WIDE RELAY',
                'rooms': [{'name': 'WIDE HALL', 'theme': 'foundry', 'map': rows}]}
        exported = tiled.export_map(wide)
        self.assertEqual(exported['width'], width)
        self.assertEqual(tiled.import_map(exported), wide)

    def test_tall_project_round_trips(self):
        height = 20
        rows = ['#' * 12] + ['#' + '.' * 10 + '#'] * (height - 2) + ['#' * 12]
        rows[1] = '#S' + '.' * 9 + '#'
        rows[height // 2] = '#' + '.' * 4 + '*' + '.' * 5 + '#'
        rows[height - 2] = '#' + '.' * 9 + 'D#'
        tall = {'version': 1, 'room_height': height, 'title': 'TALL RELAY',
                'rooms': [{'name': 'TALL HALL', 'theme': 'lunar', 'map': rows}]}
        exported = tiled.export_map(tall)
        self.assertEqual(exported['height'], height)
        self.assertEqual(tiled.import_map(exported), tall)
