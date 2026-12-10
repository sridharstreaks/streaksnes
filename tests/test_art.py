"""PNG decoding and PNG-to-CHR conversion."""

import struct
import unittest
import zlib

from forge import art
from forge.project import ForgeError


def chunk(kind, payload):
    return struct.pack('>I', len(payload)) + kind + payload + struct.pack('>I', zlib.crc32(kind + payload) & 0xFFFFFFFF)


def png(width, height, color_type, rows, palette=None, depth=8):
    header = struct.pack('>IIBBBBB', width, height, depth, color_type, 0, 0, 0)
    body = b''.join(b'\x00' + bytes(row) for row in rows)
    data = art.SIGNATURE + chunk(b'IHDR', header)
    if palette is not None:
        data += chunk(b'PLTE', palette)
    return data + chunk(b'IDAT', zlib.compress(body)) + chunk(b'IEND', b'')


def rgb_rows(width, height, pixel):
    return [[component for x in range(width) for component in pixel(x, y)] for y in range(height)]


SLOTS = (0x0F, 0x21, 0x11, 0x30)
COLORS = [art.NES_PALETTE[slot] for slot in SLOTS]


def expected_chr(indices, width):
    """Independent reference encoder: index grid in, 2bpp tiles out."""
    tiles = bytearray()
    for tile_y in range(0, len(indices) // width, 8):
        for tile_x in range(0, width, 8):
            low, high = bytearray(8), bytearray(8)
            for y in range(8):
                for x in range(8):
                    index = indices[(tile_y + y) * width + tile_x + x]
                    low[y] |= (index & 1) << (7 - x)
                    high[y] |= (index >> 1) << (7 - x)
            tiles.extend(low)
            tiles.extend(high)
    return bytes(tiles)


class ArtTest(unittest.TestCase):
    def test_rgb_sheet_maps_to_rows_of_tiles(self):
        indices = {(x, y): (x // 4 + y // 4) % 4 for x in range(16) for y in range(8)}
        rows = rgb_rows(16, 8, lambda x, y: COLORS[indices[(x, y)]])
        converted = art.png_to_chr(png(16, 8, 2, rows), SLOTS)
        self.assertEqual(converted, expected_chr([indices[(x, y)] for y in range(8) for x in range(16)], 16))
        self.assertEqual(len(converted), 32)

    def test_transparent_pixels_use_slot_zero(self):
        rows = []
        for _ in range(8):
            line = []
            for x in range(8):
                line.extend(COLORS[2] + ((0,) if x == 0 else (255,)))
            rows.append(line)
        converted = art.png_to_chr(png(8, 8, 6, rows), SLOTS)
        self.assertEqual(converted, expected_chr([0 if x == 0 else 2 for x in range(8)] * 8, 8))

    def test_indexed_and_grayscale_images(self):
        palette = bytes(component for color in COLORS for component in color)
        indexed = art.png_to_chr(png(8, 8, 3, [[1, 2, 3, 0, 1, 2, 3, 0]] * 8, palette), SLOTS)
        self.assertEqual(indexed, expected_chr([1, 2, 3, 0, 1, 2, 3, 0] * 8, 8))
        grayscale = [[255 if x < 4 else 0 for x in range(8)] for _ in range(8)]
        converted = art.png_to_chr(png(8, 8, 0, grayscale), SLOTS)
        self.assertEqual(converted, expected_chr([3 if x < 4 else 0 for x in range(8)] * 8, 8))

    def test_custom_palette_file(self):
        palette = bytes(64 * 3)
        self.assertEqual(art.parse_palette(palette), palette)
        self.assertEqual(art.parse_palette(bytes(1536)), bytes(192))
        with self.assertRaisesRegex(ForgeError, '192-byte'):
            art.parse_palette(b'\0' * 100)

    def test_rejects_bad_images_and_arguments(self):
        with self.assertRaisesRegex(ForgeError, 'PNG'):
            art.decode_png(b'not a png')
        with self.assertRaisesRegex(ForgeError, 'multiple of 8'):
            art.png_to_chr(png(12, 8, 2, rgb_rows(12, 8, lambda x, y: COLORS[0])), SLOTS)
        with self.assertRaisesRegex(ForgeError, 'four NES color'):
            art.png_to_chr(png(8, 8, 2, rgb_rows(8, 8, lambda x, y: COLORS[0])), SLOTS[:3])
        with self.assertRaisesRegex(ForgeError, 'truncated'):
            art.decode_png(png(8, 8, 2, rgb_rows(8, 8, lambda x, y: COLORS[0]))[:50])
        with self.assertRaisesRegex(ForgeError, '8-bit'):
            art.decode_png(png(8, 8, 2, rgb_rows(8, 8, lambda x, y: COLORS[0]), depth=4))
