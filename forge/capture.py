"""Capture a rendered screen and editable Tiled map from a replay frame."""

from base64 import b64decode
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from . import art, rom
from .project import ForgeError
from .resources import ROOT

RUNNER = ROOT / 'tools' / 'capture.cjs'
MAX_TRACE = 1024 * 1024
WIDTH, HEIGHT = 256, 240


def tile_pixel(patterns, tile, x, y):
    at = tile * 16 + y
    if at + 8 >= len(patterns):
        return 0
    bit = 7 - x
    return ((patterns[at] >> bit) & 1) | (((patterns[at + 8] >> bit) & 1) << 1)


def color(palette, subpalette, pixel):
    return art.NES_PALETTE[(palette[subpalette * 4 + pixel] if pixel else palette[0]) & 0x3F]


def render(nametable, palette, patterns):
    rows = []
    for y in range(HEIGHT):
        line = bytearray()
        for x in range(WIDTH):
            tile = nametable[(y // 8) * 32 + x // 8]
            attribute = nametable[960 + (y // 32) * 8 + x // 32]
            shift = (((y >> 4) & 1) << 2) | (((x >> 4) & 1) << 1)
            line.extend(color(palette, (attribute >> shift) & 3, tile_pixel(patterns, tile, x & 7, y & 7)))
        rows.append(line)
    return rows


def tile_sheet(palette, patterns):
    rows = []
    for y in range(128):
        line = bytearray()
        for x in range(128):
            line.extend(color(palette, 0, tile_pixel(patterns, (y // 8) * 16 + x // 8, x & 7, y & 7)))
        rows.append(line)
    return rows


def tiled_map(nametable):
    return {
        'type': 'map', 'version': '1.10', 'tiledversion': '1.10.2',
        'orientation': 'orthogonal', 'renderorder': 'right-down', 'infinite': False,
        'width': 32, 'height': 30, 'tilewidth': 8, 'tileheight': 8,
        'nextlayerid': 2, 'nextobjectid': 1,
        'layers': [{'id': 1, 'name': 'Screen', 'type': 'tilelayer', 'x': 0, 'y': 0,
                    'width': 32, 'height': 30, 'opacity': 1, 'visible': True,
                    'data': [value + 1 for value in nametable[:960]]}],
        'tilesets': [{'firstgid': 1, 'name': 'captured', 'tilewidth': 8, 'tileheight': 8,
                      'tilecount': 256, 'columns': 16, 'margin': 0, 'spacing': 0,
                      'image': 'tiles.png', 'imagewidth': 128, 'imageheight': 128}],
    }


def run(binary, trace, frame):
    cart = rom.inspect(binary)
    if not isinstance(trace, dict):
        raise ForgeError('Supply a replay JSON object.')
    if type(frame) is not int or not 0 <= frame <= 100000:
        raise ForgeError('Choose a capture frame between 0 and 100,000.')
    node = shutil.which('node')
    if node is None:
        raise ForgeError('Install Node.js 18 or later and put node on PATH to capture screens.')
    data = json.dumps(trace, separators=(',', ':')).encode('utf-8')
    if len(data) > MAX_TRACE:
        raise ForgeError('Replay JSON exceeds 1 MiB.')
    with tempfile.TemporaryDirectory(prefix='streaksnes-capture-') as directory:
        rom_path = Path(directory) / 'game.nes'
        trace_path = Path(directory) / 'replay.json'
        rom_path.write_bytes(binary)
        trace_path.write_bytes(data)
        try:
            completed = subprocess.run([node, str(RUNNER), str(rom_path), str(trace_path), str(frame)],
                                       capture_output=True, text=True, timeout=45, check=False)
        except subprocess.TimeoutExpired as error:
            raise ForgeError('The capture exceeded the 45-second run limit.') from error
        except OSError as error:
            raise ForgeError(f'Could not start the capture runner. {error}') from error
    if completed.returncode:
        raise ForgeError('Capture failed. ' + completed.stderr.strip()[:800])
    dump = json.loads(completed.stdout)
    patterns = (binary[cart.chr_offset:cart.chr_offset + cart.chr_bytes]
                if cart.chr_bytes else b64decode(dump['chr']))
    table = dump.get('bg_pattern_table', 0) * 0x1000
    if table and len(patterns) > table:
        patterns = patterns[table:]
    nametable, palette = dump['nametable'], dump['palette']
    return {
        'frame': dump['frame'],
        'rom_sha256': cart.sha256,
        'nametable_sha256': hashlib.sha256(bytes(nametable)).hexdigest(),
        'nametable': nametable[:960],
        'palette': palette,
        'png': art.encode_png(WIDTH, HEIGHT, render(nametable, palette, patterns)),
        'tiles': art.encode_png(128, 128, tile_sheet(palette, patterns)),
        'map': tiled_map(nametable),
    }
