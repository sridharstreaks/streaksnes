"""Original pattern-table artwork and text encoding."""

FONT = {
    'A': '0e11111f111111', 'B': '1e11111e11111e', 'C': '0f10101010100f',
    'D': '1e11111111111e', 'E': '1f10101e10101f', 'F': '1f10101e101010',
    'G': '0e11101711110e', 'H': '1111111f111111', 'I': '0e04040404040e',
    'J': '0702020202120c', 'K': '11121418141211', 'L': '1010101010101f',
    'M': '111b1515111111', 'N': '11191513111111', 'O': '0e11111111110e',
    'P': '1e11111e101010', 'Q': '0e11111115120d', 'R': '1e11111e141211',
    'S': '0f10100e01011e', 'T': '1f040404040404', 'U': '1111111111110e',
    'V': '11111111110a04', 'W': '11111115151b11', 'X': '11110a040a1111',
    'Y': '11110a04040404', 'Z': '1f01020408101f',
    '0': '0e11131519110e', '1': '040c040404040e', '2': '0e11010204081f',
    '3': '1e01010601011e', '4': '02060a121f0202', '5': '1f10101e01011e',
    '6': '0610101e11110e', '7': '1f010204080808', '8': '0e11110e11110e',
    '9': '0e11110f01010c', '.': '00000000000c0c', '!': '04040404040004',
    '?': '0e110102040004', '-': '0000000e000000',
}
FONT_INDEX = {char: 64 + i for i, char in enumerate(FONT)}
FONT_INDEX[' '] = 0

PLAYER = ('00333300', '03111330', '32222330', '33333330',
          '03033030', '03333300', '03330000', '03303300')
PLAYER_B = ('00333300', '03111330', '32222330', '33333330',
            '03033030', '03333300', '00333000', '03030300')
CORE_A = ('00020000', '00232000', '02333200', '23313320',
          '02333200', '00232000', '00020000', '00000000')
CORE_B = ('00010000', '00121000', '01232100', '12323210',
          '01232100', '00121000', '00010000', '00000000')
ENEMY_A = ('00333300', '03322330', '33233233', '33233233',
           '33333333', '03111130', '00333300', '00000000')
ENEMY_B = ('00333300', '03322330', '32332323', '32332323',
           '33333333', '03111130', '00333300', '00000000')


def tile(rows):
    return bytes(sum(((int(p) >> plane) & 1) << (7-x) for x, p in enumerate(row))
                 for plane in (0, 1) for row in rows)


def line(name, content):
    return byte_list(name, (FONT_INDEX[char] for char in content.center(32)))


def byte_list(name, values):
    return f'{name}:\n.byte ' + ','.join(str(v) for v in values)


def pattern_tiles():
    tiles = {17: tile(PLAYER), 18: tile(PLAYER_B), 21: tile(CORE_A), 22: tile(CORE_B),
             25: tile(ENEMY_A), 26: tile(ENEMY_B)}
    for base, pixel in ((1, floor), (5, wall), (9, exit_gate), (13, hazard)):
        for index in range(4):
            ox, oy = (index % 2) * 8, (index // 2) * 8
            tiles[base + index] = tile([[pixel(ox + x, oy + y) for x in range(8)] for y in range(8)])
    for char, encoded in FONT.items():
        glyph = [[0] + [3 * ((row >> bit) & 1) for bit in range(4, -1, -1)] + [0, 0]
                 for row in bytes.fromhex(encoded)]
        tiles[FONT_INDEX[char]] = tile(glyph + [[0] * 8])
    return b''.join(tiles.get(i, bytes(16)) for i in range(512))


def floor(x, y):
    return int((x, y) in ((4, 5), (11, 11), (2, 14), (12, 2), (15, 1)))


def wall(x, y):
    if y in (0, 8) or x == (0 if y < 8 else 8):
        return 2
    if y in (2, 3, 10, 11) and (x + y) % 7 < 4:
        return 2
    if (x, y) in ((2, 5), (13, 13)):
        return 3
    return 1


def exit_gate(x, y):
    if 3 <= x <= 12 and 2 <= y <= 13:
        if x in (3, 12) or y in (2, 13) or (x, y) in ((9, 7), (10, 7)):
            return 3
        return 1 + (x == 7)
    return 0


def hazard(x, y):
    if x in (1, 14) or y in (1, 14):
        return 1
    if 5 <= y <= 10 and 2 <= x <= 13:
        return 3 if (x + y) % 5 < 2 else 1
    return int((x + y) % 6 == 2) * 2
