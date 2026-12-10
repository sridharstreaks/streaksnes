"""Turn edited captured maps into reviewed PRG edit plans."""

from . import prg, rom
from .project import ForgeError

CHUNK = 256


def layer_data(tiled):
    if not isinstance(tiled, dict) or tiled.get('orientation') != 'orthogonal' or tiled.get('infinite') is not False:
        raise ForgeError('Use a finite orthogonal Tiled JSON map.')
    layers = [layer for layer in tiled.get('layers') or []
              if isinstance(layer, dict) and layer.get('type') == 'tilelayer']
    if len(layers) != 1:
        raise ForgeError('The edited map needs exactly one tile layer.')
    data = layers[0].get('data')
    if not isinstance(data, list) or len(data) != 960:
        raise ForgeError('The edited map needs 32 x 30 tile entries.')
    for value in data:
        if type(value) is not int or not 1 <= value <= 256:
            raise ForgeError('Edited tiles must be Tiled tile IDs from 1 to 256.')
    return [value - 1 for value in data]


def locate(payload, nametable):
    """Find PRG offsets for each nametable tile, whole-screen first, then rows."""
    whole = payload.find(bytes(nametable))
    if whole >= 0:
        return list(range(whole, whole + 960))
    mapping = [None] * 960
    for row in range(30):
        pattern = bytes(nametable[row * 32:(row + 1) * 32])
        first = payload.find(pattern)
        if first < 0 or payload.find(pattern, first + 1) >= 0:
            continue  # Missing or ambiguous rows are left unmapped.
        mapping[row * 32:(row + 1) * 32] = range(first, first + 32)
    return mapping


def plan(capture_doc, edited, binary, *, offset=None):
    cart = rom.inspect(binary)
    if not isinstance(capture_doc, dict) or capture_doc.get('rom_sha256') != cart.sha256:
        raise ForgeError('The capture was made from a different ROM revision.')
    nametable = capture_doc.get('nametable')
    if (not isinstance(nametable, list) or len(nametable) < 960
            or any(type(value) is not int or not 0 <= value <= 0xFF for value in nametable[:960])):
        raise ForgeError('The capture has no usable nametable.')
    nametable = nametable[:960]
    edited_tiles = layer_data(edited)
    payload = prg.prg_bytes(binary, cart)
    if offset is not None:
        if type(offset) is not int or not 0 <= offset <= cart.prg_bytes - 960:
            raise ForgeError('The PRG offset must leave room for the 960-byte nametable.')
        if payload[offset:offset + 960] != bytes(nametable):
            raise ForgeError('The captured nametable does not match at that PRG offset.')
        mapping = list(range(offset, offset + 960))
    else:
        mapping = locate(payload, nametable)
        if all(value is None for value in mapping):
            raise ForgeError('The captured nametable was not found in this cartridge. '
                             'Locate it with Mesen evidence and pass --offset, or map the edit manually.')
    changes = [(index, nametable[index], edited_tiles[index])
               for index in range(960)
               if edited_tiles[index] != nametable[index] and mapping[index] is not None]
    unmapped = sum(1 for index in range(960)
                   if edited_tiles[index] != nametable[index] and mapping[index] is None)
    if not changes:
        raise ForgeError('No changed tile could be mapped to the cartridge.' if unmapped
                         else 'The edited map does not differ from the capture.')
    edits = []
    run_start = run_end = changes[0][0]
    for index, _, _ in changes[1:]:
        contiguous = (index == run_end + 1 and mapping[index] == mapping[run_end] + 1
                      and index - run_start < CHUNK)
        if contiguous:
            run_end = index
            continue
        edits.append((run_start, run_end))
        run_start = run_end = index
    edits.append((run_start, run_end))
    result = []
    for start, end in edits:
        at = mapping[start]
        result.append({'offset': at,
                       'before': bytes(nametable[start:end + 1]).hex(),
                       'after': bytes(edited_tiles[start:end + 1]).hex()})
    plan = {'source_sha256': cart.sha256, 'edits': result}
    prg.edit(binary, plan)
    return plan, unmapped
