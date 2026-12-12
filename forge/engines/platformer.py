"""Side-view platformer engine."""

from pathlib import Path

from ..graphics import FONT_INDEX, byte_list, line
from ..project import CELLS, HEIGHT, THEMES, WIDTH

RUNTIME = Path(__file__).with_name('platformer') / 'runtime.asm'
GAME_TILE = dict(zip(CELLS, (0, 5, 0, 21, 9, 13, 25)))


def make_data(project):
    rooms = project['rooms']
    width = project.get('room_width', WIDTH)
    height = project.get('room_height', HEIGHT)
    blocks = [f'room_width = {width}', f'room_height = {height}', f'room_cells = {width * height}',
              f'room_pixel_width = {width * 16}', f'room_pixel_height = {height * 16}',
              f'room_count = {len(rooms)}', f'digit_zero = {FONT_INDEX["0"]}', f'digit_one = {FONT_INDEX["1"]}']
    for name, text in {
        'title_line': project['title'], 'card_line': 'N E S   F O R G E',
        'mission_line': 'COLLECT ALL CORES', 'cleared_line': 'ALL CORES COLLECTED!',
        'start_line': 'PRESS START', 'controls_line': 'D-PAD MOVE  A JUMP',
    }.items():
        blocks.append(line(name, text))
    for index, room in enumerate(rooms):
        blocks.append(line(f'name_{index}', f'{index + 1:02d}  {room["name"]}'))
        blocks.append(byte_list(f'map_{index}', (GAME_TILE[c] for c in ''.join(room['map']))))
    for table, label in (('name', 'name'), ('maps', 'map')):
        for suffix, operator in (('lo', '<'), ('hi', '>')):
            blocks.append(byte_list(f'{table}_{suffix}', (f'{operator}{label}_{i}' for i in range(len(rooms)))))
    spawns = [''.join(room['map']).index('S') for room in rooms]
    blocks.extend([
        byte_list('row_base', (y * width for y in range(height))),
        byte_list('room_spawn', spawns),
        byte_list('spawn_col', (spawn % width for spawn in spawns)),
        byte_list('spawn_row', (spawn // width for spawn in spawns)),
        byte_list('room_cores', (''.join(r['map']).count('*') for r in rooms)),
        byte_list('room_theme', (list(THEMES).index(r['theme']) for r in rooms)),
        *[byte_list(f'palette_{letter}', (subpalette[i] for theme in THEMES.values() for subpalette in theme))
          for i, letter in enumerate('abc')],
        byte_list('cell_x', (36 + i % width * 16 for i in range(height * width))),
        byte_list('cell_y', (35 + i // width * 16 for i in range(height * width))),
    ])
    return '\n'.join(blocks)
