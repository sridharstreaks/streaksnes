"""Original Chase-style tile art and nametable encoding for stage six."""

from ..graphics import tile

WIDTH, HEIGHT = 16, 13
FLOOR, WALL, CORE, SIX = 0xA0, 0xA4, 0xA8, 0xB8
PALETTE = (
    0x0F, 0x11, 0x32, 0x30,
    0x0F, 0x04, 0x24, 0x35,
    0x0F, 0x07, 0x27, 0x38,
    0x0F, 0x12, 0x22, 0x32,
)


def floor(x, y):
    return int((x + 2 * y) % 5 < 2 or (2 * x - y) % 7 == 0)


def wall(x, y):
    if x in (0, 15) or y in (0, 15):
        return 0
    if x <= 2 or y <= 2:
        return 3
    if x >= 13 or y >= 13:
        return 1
    if x == 4 and y in (4, 5, 6) or y == 4 and x in (4, 5, 6):
        return 3
    if x == 11 or y == 11:
        return 1
    return 2


def core(x, y):
    if (x, y) == (7, 6):
        return 3
    distance = abs(x - 7) + abs(y - 7)
    if distance <= 2:
        return 2
    if distance == 3:
        return 3 if y <= 7 else 2
    return floor(x, y)


def digit_six(x, y):
    if not (2 <= x <= 13 and 1 <= y <= 22):
        return 0
    if 2 <= x <= 4 or 1 <= y <= 4 or 10 <= y <= 13 or 20 <= y <= 22 or x >= 11 and y >= 11:
        return 3 if (x + y) % 8 else 2
    return 0


def install_art(original, used_tiles):
    result = bytearray(original)
    if len(result) != 8192:
        raise ValueError('Chase expects two 4 KiB pattern tables.')

    def paint(first, pixels, height, bank):
        for ty in range(height // 8):
            for tx in range(2):
                number = first + ty * 2 + tx
                at = bank * 4096 + number * 16
                if number in used_tiles or any(original[at:at + 16]):
                    raise ValueError(f'Chase tile ${number:02X} is already in use.')
                result[at:at + 16] = tile([[pixels(tx * 8 + x, ty * 8 + y)
                                           for x in range(8)] for y in range(8)])

    for bank in (0, 1):
        for index, pixels, height in ((FLOOR, floor, 16), (WALL, wall, 16), (CORE, core, 16), (SIX, digit_six, 24)):
            paint(index, pixels, height, bank)
    return bytes(result)


def name_table(stage):
    data = bytearray(1024)
    cells = {'#': (WALL, 0x40), '.': (FLOOR, FLOOR), '*': (CORE, 0x45),
             'S': (FLOOR, 0x10), 'A': (FLOOR, 0x11), 'B': (FLOOR, 0x12), 'C': (FLOOR, 0x13)}
    for y, line in enumerate(stage['map'], 2):
        for x, cell in enumerate(line):
            if cell == '-':
                continue
            top, marker = cells[cell]
            palette = (1 if (x + y) % 2 == 0 else 3) if cell == '#' else 2
            pos = y * 64 + x * 2
            data[pos:pos + 2] = bytes((marker, top + 1))
            data[pos + 32:pos + 34] = bytes((top + 2, top + 3))
            attr = 960 + (y // 2) * 8 + x // 2
            data[attr] |= palette << ((y % 2) * 4 + (x % 2) * 2)
    return bytes(data)


def pack_name_table(data):
    """Shiru's tagged RLE keeps the first byte of a run literal."""
    tag = next(value for value in range(256) if value not in data)
    result = bytearray((tag,))
    at = 0
    while at < len(data):
        end = at + 1
        while end < len(data) and end - at < 256 and data[at] == data[end]:
            end += 1
        count = end - at - 1
        result.append(data[at])
        if count == 1:
            result.append(data[at])
        elif count > 1:
            result.extend((tag, count))
        at = end
    return bytes(result + bytes((tag, 0)))
