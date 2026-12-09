"""Cartridge layout inspection and fixed-size CHR-ROM editing."""

from dataclasses import dataclass
import hashlib

from .project import ForgeError, fields

MAX_ROM = 8 * 1024 * 1024


@dataclass(frozen=True)
class Cartridge:
    format: str
    mapper: int
    submapper: int | None
    mirroring: str
    has_trainer: bool
    battery: bool
    prg_offset: int
    prg_bytes: int
    chr_offset: int
    chr_bytes: int
    trailing_bytes: int
    sha256: str

    @property
    def tiles(self):
        return self.chr_bytes // 16


def size(lsb, msb, unit):
    if msb == 15:
        return (1 << (lsb >> 2)) * (2 * (lsb & 3) + 1)
    return ((msb << 8) | lsb) * unit


def inspect(data):
    if len(data) > MAX_ROM:
        raise ForgeError('This release accepts ROMs up to 8 MiB.')
    if len(data) < 16 or data[:4] != b'NES\x1a':
        raise ForgeError('Expected a headered iNES or NES 2.0 cartridge.')
    header = data[:16]
    flags6, flags7 = header[6:8]
    nes2 = flags7 & 12 == 8
    # Old tools sometimes filled the reserved bytes with text such as DiskDude!.
    legacy = not nes2 and (flags7 & 12 != 0 or any(header[12:16]))
    mapper = flags6 >> 4
    submapper = None
    if not legacy:
        mapper |= flags7 & 0xF0
    if nes2:
        mapper |= (header[8] & 15) << 8
        submapper = header[8] >> 4
    prg = size(header[4], header[9] & 15 if nes2 else 0, 16384)
    chr_size = size(header[5], header[9] >> 4 if nes2 else 0, 8192)
    trainer = bool(flags6 & 4)
    start = 16 + 512 * trainer
    chr_start = start + prg
    end = chr_start + chr_size
    if prg == 0 or end > len(data):
        raise ForgeError('The cartridge payload does not match the sizes declared in its header.')
    return Cartridge('NES 2.0' if nes2 else 'iNES (legacy)' if legacy else 'iNES',
                     mapper, submapper, 'Four-screen' if flags6 & 8 else 'Vertical' if flags6 & 1 else 'Horizontal',
                     trainer, bool(flags6 & 2), start, prg, chr_start, chr_size, len(data) - end,
                     hashlib.sha256(data).hexdigest())


def read_tiles(data, start, count=64):
    cart = inspect(data)
    if (type(start) is not int or start < 0 or start > cart.tiles
            or type(count) is not int or not 1 <= count <= 128):
        raise ForgeError('Tile request is outside the cartridge CHR range.')
    result = []
    for index in range(start, min(start + count, cart.tiles)):
        base = cart.chr_offset + index * 16
        low, high = data[base:base + 8], data[base + 8:base + 16]
        result.append([[(low[y] >> (7-x) & 1) | ((high[y] >> (7-x) & 1) << 1) for x in range(8)]
                       for y in range(8)])
    return result


def edit_tiles(data, plan):
    cart = inspect(data)
    fields(plan, 'source_sha256 tiles', 'Tile edit')
    if plan['source_sha256'] != cart.sha256:
        raise ForgeError('Tile edit is for a different base ROM (SHA-256 mismatch).')
    edits = plan['tiles']
    if not isinstance(edits, list) or not 1 <= len(edits) <= 128:
        raise ForgeError('Submit 1–128 tile edits.')
    updated = bytearray(data)
    seen = set()
    for edit in edits:
        fields(edit, 'index pixels', 'Tile')
        index = edit['index']
        if type(index) is not int or not 0 <= index < cart.tiles or index in seen:
            raise ForgeError('Tile index must be unique and refer to an existing CHR-ROM tile.')
        seen.add(index)
        pixels = edit['pixels']
        if (not isinstance(pixels, list) or len(pixels) != 8
                or any(not isinstance(row, list) or len(row) != 8
                       or any(type(p) is not int or not 0 <= p <= 3 for p in row) for row in pixels)):
            raise ForgeError('Tile pixels must be an 8 × 8 array with integer values 0–3.')
        offset = cart.chr_offset + index * 16
        updated[offset:offset + 16] = bytes(
            sum(((pixel >> plane) & 1) << (7-x) for x, pixel in enumerate(row))
            for plane in (0, 1) for row in pixels
        )
    return bytes(updated)


def raw_chr(data, start, count):
    cart = inspect(data)
    if (type(start) is not int or type(count) is not int or count < 1
            or start < 0 or start + count > cart.tiles):
        raise ForgeError('The requested tile span is outside CHR-ROM.')
    offset = cart.chr_offset + 16 * start
    return data[offset:offset + 16 * count]


def replace_chr(data, start, payload, source_sha256):
    cart = inspect(data)
    if source_sha256 != cart.sha256:
        raise ForgeError('CHR edit is for a different base ROM (SHA-256 mismatch).')
    if not payload or len(payload) % 16:
        raise ForgeError('Raw CHR must contain whole 16-byte tiles.')
    before = raw_chr(data, start, len(payload) // 16)
    offset = cart.chr_offset + 16 * start
    return data[:offset] + payload + data[offset + len(before):]
