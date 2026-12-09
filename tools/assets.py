"""Compile indexed artwork and a Tiled course into NES data."""

from pathlib import Path
import json

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / 'build'


def tile_bytes(image, x, y):
    return bytes(sum(((image.getpixel((x + col, y + row)) >> plane) & 1) << (7-col)
                     for col in range(8)) for plane in (0, 1) for row in range(8))


def load_indexed(path):
    image = Image.open(path)
    if image.mode != 'P' or image.width % 16 or image.height % 16 or image.getextrema()[1] > 3:
        raise ValueError(f'{path.name} needs indexed colors 0–3 and 16-pixel-aligned dimensions.')
    return image


def asm_bytes(name, values):
    return name + ':\n' + '\n'.join(
        '    .db ' + ','.join(f'${value:02x}' for value in values[start:start+24])
        for start in range(0, len(values), 24)) + '\n'


def asm_pointers(name, labels):
    return name + ':\n' + '\n'.join(
        '    .dw ' + ','.join(labels[start:start+12]) for start in range(0, len(labels), 12)) + '\n'


def columns(screen, attrs, prefix):
    names = [f'{prefix}_col_{i}' for i in range(len(screen[0]))]
    attribute_names = [f'{prefix}_attr_{i}' for i in range(len(attrs[0]))]
    chunks = [asm_bytes(name, [row[i] for row in screen]) for i, name in enumerate(names)]
    chunks += [asm_bytes(name, [row[i] for row in attrs]) for i, name in enumerate(attribute_names)]
    return (asm_pointers(prefix + '_column_ptrs', names)
            + asm_pointers(prefix + '_attribute_ptrs', attribute_names) + ''.join(chunks))


def metatile_properties(tiled):
    properties = [{item['name']: item['value'] for item in tile['properties']}
                  for tile in tiled['tilesets'][0]['tiles']]
    return [p['palette'] for p in properties], [int(p['solid']) for p in properties]


def expand(grid, metatiles, palettes):
    width = len(grid[0])
    rows = [bytearray(width * 2) for _ in range(30)]
    attrs = [bytearray(width // 2) for _ in range(8)]
    for y, row in enumerate(grid):
        for x, tile in enumerate(row):
            a, b, c, d = metatiles[tile]
            rows[y * 2][x * 2:x * 2 + 2] = bytes((a, b))
            rows[y * 2 + 1][x * 2:x * 2 + 2] = bytes((c, d))
            attrs[y // 2][x // 2] |= palettes[tile] << (2 * ((y % 2) * 2 + x % 2))
    return rows, attrs


def text_screen(metatiles, palettes, glyphs, entries, headline):
    base = [[0] * 16 for _ in range(15)]
    for y in range(11, 15):
        base[y] = [5 if x % 6 == 0 else 9 if y < 13 else 15 + (y == 14) for x in range(16)]
    base[2][12:14] = [21, 22]
    base[3][12:14] = [23, 24]
    rows, attrs = expand(base, metatiles, palettes)
    start = (32 - len(headline[1]) * 2) // 2
    for index, char in enumerate(headline[1]):
        top, right, bottom, corner = glyphs['large', char]
        x, y = start + index * 2, headline[0]
        rows[y][x:x+2] = bytes((top, right))
        rows[y+1][x:x+2] = bytes((bottom, corner))
    for y, line in entries:
        x = (32 - len(line)) // 2
        rows[y][x:x+len(line)] = bytes(glyphs[char] for char in line)
    return rows, attrs


def main():
    OUTPUT.mkdir(exist_ok=True)
    tiled = json.loads((ROOT / 'levels/tidebreak.tmj').read_text())
    data = tiled['layers'][0]['data']
    width = tiled['width']
    if (tiled['orientation'], tiled['height'], width, len(data)) != ('orthogonal', 15, 96, 1440):
        raise ValueError('The engine expects six 16-by-15 screens.')
    palettes, solid = metatile_properties(tiled)
    if any(type(gid) is not int or not 1 <= gid <= len(palettes) for gid in data):
        raise ValueError('Fill the terrain with unflipped tiles from this game.')

    image = load_indexed(ROOT / 'art/background.png')
    sprite = load_indexed(ROOT / 'art/sprites.png')
    metatiles, tiles = [], {bytes(16): 0}
    for n in range(len(palettes)):
        x, y = n % 8 * 16, n // 8 * 16
        metatiles.append([tiles.setdefault(raw, len(tiles))
                          for raw in (tile_bytes(image, x + dx, y + dy)
                                      for dy in (0, 8) for dx in (0, 8))])
    glyphs = {' ': 0}
    font = ImageFont.load_default(size=9)
    for char in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-':
        tile = Image.new('P', (8, 8))
        ImageDraw.Draw(tile).text((1, -2), char, font=font, fill=3)
        glyphs[char] = tiles.setdefault(tile_bytes(tile, 0, 0), len(tiles))
        if char in 'TIDEBRAK PUMONL':
            large = tile.resize((16, 16), Image.Resampling.NEAREST)
            glyphs['large', char] = [tiles.setdefault(raw, len(tiles)) for raw in
                                     (tile_bytes(large, x, y) for y in (0, 8) for x in (0, 8))]
    glyphs['large', ' '] = [0] * 4
    pattern = b''.join(tiles)
    if len(pattern) > 4096:
        raise ValueError('Background artwork exceeds the 256 NES patterns.')
    sprite_chr = b''.join(tile_bytes(sprite, x + dx, y + dy)
                          for y in range(0, sprite.height, 16) for x in range(0, sprite.width, 16)
                          for dy in (0, 8) for dx in (0, 8))
    if len(sprite_chr) > 4096:
        raise ValueError('Sprite artwork exceeds the 256 NES patterns.')
    (OUTPUT / 'game.chr').write_bytes(pattern.ljust(4096, b'\0') + sprite_chr.ljust(4096, b'\0'))
    grid = [[n-1 for n in data[x:x+width]] for x in range(0, len(data), width)]
    rows, attributes = expand(grid, metatiles, palettes)
    title, title_attrs = text_screen(metatiles, palettes, glyphs, [
        (11,'S T A T I O N'), (15,'RESTORE 3 POWER CELLS'),
        (18,'D-PAD MOVE   A JUMP'), (21,'PRESS START')], (8, 'TIDEBREAK'))
    clear, clear_attrs = text_screen(metatiles, palettes, glyphs, [
        (12,'TIDE GATES OPEN'), (16,'ALL 3 CELLS DELIVERED'), (21,'START TO REPLAY')], (8, 'PUMP ONLINE'))
    # The collision grid is column major with an extra row below the visible map.
    collision = [solid[grid[y][x]] if y < 15 else 0 for x in range(width) for y in range(16)]
    color = json.loads((ROOT / 'art/palettes.json').read_text())
    if len(color) != 8 or any(len(row) != 4 or any(not 0 <= value < 64 for value in row) for row in color):
        raise ValueError('Use eight four-color NES palettes.')
    objects = tiled['layers'][1]['objects']
    coords = {}
    for obj in objects:
        x, y = obj['x'], obj['y']
        if not 0 <= x < width * 16 or not 0 <= y < 224 or type(x) is not int or type(y) is not int:
            raise ValueError(f'Object {obj["id"]} must be an in-bounds integer coordinate.')
        coords.setdefault(obj['type'], []).append((x,y))
    for name, count in {'start':1,'checkpoint':1,'exit':1,'cell':3,'drone':2,'crawler':2}.items():
        if len(coords.get(name, ())) != count:
            raise ValueError(f'The course needs {count} {name} objects.')
    out = [asm_bytes('colors', sum(color, [])), columns(rows, attributes, 'level'),
           columns(title, title_attrs, 'title'), columns(clear, clear_attrs, 'clear'),
           asm_bytes('collision', collision)]
    for name, points in coords.items():
        out.extend(asm_bytes(name + suffix, [value(point) for point in points]) for suffix, value in (
            ('_xlo', lambda p:p[0]&255), ('_xhi', lambda p:p[0]>>8), ('_y', lambda p:p[1])))
    (OUTPUT / 'assets.inc').write_text('\n'.join(out))


if __name__ == '__main__':
    main()
