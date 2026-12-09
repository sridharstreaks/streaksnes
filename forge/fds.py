"""Inspect and edit headered or headerless fwNES Famicom Disk System images."""

from dataclasses import dataclass
import hashlib

from .project import ForgeError
from .rom import MAX_ROM

HEADER = b'FDS\x1a'
SIDE_BYTES = 65500
SIGNATURE = b'\x01*NINTENDO-HVC*'
KINDS = {0: 'Program', 1: 'Character', 2: 'Nametable'}


@dataclass(frozen=True)
class DiskFile:
    index: int
    number: int
    id: int
    name: str
    address: int
    kind: str
    size: int
    offset: int
    extra: bool


@dataclass(frozen=True)
class DiskSide:
    index: int
    game: str
    revision: int
    side: int
    disk: int
    boot_id: int
    declared_count: int
    trailing_nonzero: bool
    files: list[DiskFile]


@dataclass(frozen=True)
class DiskImage:
    headered: bool
    sha256: str
    sides: list[DiskSide]


def text_field(raw):
    return ''.join(chr(b) if 32 <= b <= 126 else '?' for b in raw.rstrip(b'\x00 '))


def inspect(data):
    headered = data.startswith(HEADER)
    start = 16 if headered else 0
    sides, remainder = divmod(len(data) - start, SIDE_BYTES)
    if len(data) > MAX_ROM or sides < 1 or remainder:
        raise ForgeError('Expected whole 65,500-byte fwNES disk sides, with or without the 16-byte FDS header.')
    if headered and data[4] != sides:
        raise ForgeError('FDS header side count differs from the image size.')
    parsed = [read_side(data, number, start + number * SIDE_BYTES) for number in range(sides)]
    return DiskImage(headered, hashlib.sha256(data).hexdigest(), parsed)


def read_side(data, index, start):
    side = data[start:start + SIDE_BYTES]
    if not side.startswith(SIGNATURE) or side[56] != 2:
        raise ForgeError(f'Disk image side {index + 1} lacks the expected FDS information or file-count block.')
    expected = side[57]
    at = 58
    files = []
    while at < SIDE_BYTES and side[at] == 3:
        file_index = len(files)
        if at + 17 > SIDE_BYTES:
            raise ForgeError(f'Incomplete file header on side {index + 1}.')
        size = int.from_bytes(side[at + 13:at + 15], 'little')
        end = at + 17 + size
        if side[at + 16] != 4 or end > SIDE_BYTES:
            raise ForgeError(f'Invalid data block for file {file_index + 1} on side {index + 1}.')
        addr = int.from_bytes(side[at + 11:at + 13], 'little')
        kind = side[at + 15]
        files.append(DiskFile(file_index, side[at + 1], side[at + 2], text_field(side[at + 3:at + 11]),
                              addr, KINDS.get(kind, f'Unknown ({kind})'), size, start + at + 17,
                              file_index >= expected))
        at = end
    if len(files) < expected:
        raise ForgeError(f'Side {index + 1} declares {expected} files but contains only {len(files)} readable files.')
    return DiskSide(index, text_field(side[0x10:0x13]), side[0x14], side[0x15], side[0x16],
                    side[0x19], expected, any(side[at:]), files)


def selected(image, side, index):
    if type(side) is not int or not 0 <= side < len(image.sides):
        raise ForgeError('Select an existing disk side.')
    files = image.sides[side].files
    if type(index) is not int or not 0 <= index < len(files):
        raise ForgeError('Select an existing file on this disk side.')
    return files[index]


def extract(data, side, index):
    file = selected(inspect(data), side, index)
    return data[file.offset:file.offset + file.size]


def replace(data, side, index, payload, source_sha256):
    image = inspect(data)
    if source_sha256 != image.sha256:
        raise ForgeError('Disk edit is for a different base image (SHA-256 mismatch).')
    file = selected(image, side, index)
    if len(payload) != file.size:
        raise ForgeError(f'The replacement must be exactly {file.size} bytes to preserve disk layout.')
    return data[:file.offset] + payload + data[file.offset + file.size:]
