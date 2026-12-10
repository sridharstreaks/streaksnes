"""PNG decoding and CHR pattern conversion for image imports."""

import binascii
import struct
import zlib

from .project import ForgeError

SIGNATURE = b'\x89PNG\r\n\x1a\n'
MAX_IMAGE = 16 * 1024 * 1024
MAX_PIXELS = 4 * 1024 * 1024
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}

# NTSC colors from the bundled JSNES core, indexed like the PPU palette.
NES_PALETTE = (
    (82, 82, 82), (180, 0, 0), (160, 0, 0), (177, 0, 61),
    (116, 0, 105), (0, 0, 91), (0, 0, 95), (0, 24, 64),
    (0, 47, 16), (8, 74, 8), (0, 103, 0), (18, 66, 0),
    (109, 40, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    (196, 213, 231), (255, 64, 0), (220, 14, 34), (255, 71, 107),
    (215, 0, 159), (104, 10, 215), (0, 25, 188), (0, 84, 177),
    (0, 106, 91), (0, 140, 3), (0, 171, 0), (44, 136, 0),
    (164, 114, 0), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    (248, 248, 248), (255, 171, 60), (255, 121, 129), (255, 91, 197),
    (255, 72, 242), (223, 73, 255), (71, 109, 255), (0, 180, 247),
    (0, 224, 255), (0, 227, 117), (3, 244, 43), (120, 184, 46),
    (229, 226, 24), (120, 120, 120), (0, 0, 0), (0, 0, 0),
    (255, 255, 255), (255, 242, 190), (248, 184, 184), (248, 184, 216),
    (255, 182, 255), (255, 195, 255), (199, 209, 255), (154, 218, 255),
    (136, 237, 248), (131, 255, 221), (184, 248, 184), (245, 248, 172),
    (255, 255, 176), (248, 216, 248), (0, 0, 0), (0, 0, 0),
)


def chunks(data):
    if not data.startswith(SIGNATURE):
        raise ForgeError('Expected a PNG image.')
    at = len(SIGNATURE)
    while at + 12 <= len(data):
        length, kind = struct.unpack('>I4s', data[at:at + 8])
        end = at + 8 + length
        if end + 4 > len(data):
            raise ForgeError('The PNG is truncated.')
        payload = data[at + 8:end]
        crc = struct.unpack('>I', data[end:end + 4])[0]
        if binascii.crc32(kind + payload) & 0xFFFFFFFF != crc:
            raise ForgeError('The PNG has a damaged chunk.')
        yield kind, payload
        at = end + 4


def unfilter(kind, line, previous, bpp):
    if kind == 0:
        return
    if kind not in (1, 2, 3, 4):
        raise ForgeError('The PNG uses an unknown row filter.')
    for at in range(len(line)):
        left = line[at - bpp] if at >= bpp else 0
        up = previous[at]
        corner = previous[at - bpp] if at >= bpp else 0
        if kind == 1:
            line[at] = (line[at] + left) & 255
        elif kind == 2:
            line[at] = (line[at] + up) & 255
        elif kind == 3:
            line[at] = (line[at] + (left + up) // 2) & 255
        else:
            estimate = left + up - corner
            distances = (abs(estimate - left), abs(estimate - up), abs(estimate - corner))
            line[at] = (line[at] + (left, up, corner)[distances.index(min(distances))]) & 255


def decode_png(data):
    """Decode a non-interlaced 8-bit PNG into width, height and RGBA bytes."""
    if len(data) > MAX_IMAGE:
        raise ForgeError('Use a PNG no larger than 16 MiB.')
    header = palette = transparency = None
    compressed = []
    for kind, payload in chunks(data):
        if kind == b'IHDR':
            header = payload
        elif kind == b'PLTE':
            palette = payload
        elif kind == b'tRNS':
            transparency = payload
        elif kind == b'IDAT':
            compressed.append(payload)
        elif kind == b'IEND':
            break
    if header is None or len(header) != 13:
        raise ForgeError('The PNG is missing its image header.')
    width, height, depth, color, compression, filtering, interlace = struct.unpack('>IIBBBBB', header)
    if not width or not height or width * height > MAX_PIXELS:
        raise ForgeError('PNG dimensions are outside the supported image size.')
    if depth != 8 or color not in CHANNELS or compression or filtering or interlace:
        raise ForgeError('Use a non-interlaced 8-bit PNG.')
    if color == 3 and not palette:
        raise ForgeError('The indexed PNG is missing its palette.')
    if not compressed:
        raise ForgeError('The PNG has no image data.')
    try:
        raw = zlib.decompress(b''.join(compressed))
    except zlib.error as error:
        raise ForgeError('The PNG image data is damaged.') from error
    channels = CHANNELS[color]
    stride = width * channels
    if len(raw) != height * (stride + 1):
        raise ForgeError('The PNG image data is incomplete.')
    rows = []
    previous = bytearray(stride)
    at = 0
    for _ in range(height):
        kind = raw[at]
        line = bytearray(raw[at + 1:at + 1 + stride])
        at += stride + 1
        unfilter(kind, line, previous, channels)
        rows.append(line)
        previous = line
    rgba = bytearray(width * height * 4)
    out = 0
    for line in rows:
        at = 0
        for _ in range(width):
            if color == 0:
                value = line[at]
                at += 1
                pixel = (value, value, value, 0 if transparency and len(transparency) >= 2
                         and value == transparency[1] else 255)
            elif color == 2:
                red, green, blue = line[at:at + 3]
                at += 3
                pixel = (red, green, blue, 0 if transparency and len(transparency) >= 6
                         and (red, green, blue) == (transparency[1], transparency[3], transparency[5]) else 255)
            elif color == 3:
                index = line[at]
                at += 1
                pixel = (*palette[index * 3:index * 3 + 3],
                         transparency[index] if transparency and index < len(transparency) else 255)
            elif color == 4:
                value, alpha = line[at], line[at + 1]
                at += 2
                pixel = (value, value, value, alpha)
            else:
                pixel = tuple(line[at:at + 4])
                at += 4
            rgba[out:out + 4] = bytes(pixel)
            out += 4
    return width, height, rgba


def encode_png(width, height, rows):
    """Encode RGB rows (three components per pixel) as a PNG."""
    header = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)

    def chunk(kind, payload):
        return (struct.pack('>I', len(payload)) + kind + payload
                + struct.pack('>I', binascii.crc32(kind + payload) & 0xFFFFFFFF))

    body = b''.join(b'\x00' + bytes(row) for row in rows)
    return (SIGNATURE + chunk(b'IHDR', header) + chunk(b'IDAT', zlib.compress(body))
            + chunk(b'IEND', b''))


def parse_palette(data):
    """Normalize a 192-byte or 1,536-byte RGB palette to 64 RGB triples."""
    if len(data) in (192, 1536):
        return data[:192]
    raise ForgeError('The palette must be a 192-byte or 1,536-byte RGB file.')


def slot_colors(slots, palette=None):
    if (not isinstance(slots, (list, tuple)) or len(slots) != 4
            or any(type(slot) is not int or not 0 <= slot <= 0x3F for slot in slots)):
        raise ForgeError('Choose four NES color indices between $00 and $3F.')
    if palette is None:
        return [NES_PALETTE[slot] for slot in slots]
    return [tuple(palette[slot * 3:slot * 3 + 3]) for slot in slots]


def png_to_chr(data, slots, palette=None):
    """Convert a PNG sheet to 2bpp CHR tiles in row-major order."""
    width, height, rgba = decode_png(data)
    if width % 8 or height % 8:
        raise ForgeError('PNG width and height must each be a multiple of 8.')
    colors = slot_colors(slots, palette)
    tiles = bytearray()
    for tile_y in range(0, height, 8):
        for tile_x in range(0, width, 8):
            low, high = bytearray(8), bytearray(8)
            for y in range(8):
                for x in range(8):
                    at = ((tile_y + y) * width + tile_x + x) * 4
                    red, green, blue, alpha = rgba[at:at + 4]
                    index = 0
                    if alpha >= 128:
                        index = min(range(4), key=lambda slot: (
                            (colors[slot][0] - red) ** 2 + (colors[slot][1] - green) ** 2
                            + (colors[slot][2] - blue) ** 2))
                    low[y] |= (index & 1) << (7 - x)
                    high[y] |= (index >> 1) << (7 - x)
            tiles.extend(low)
            tiles.extend(high)
    return bytes(tiles)
