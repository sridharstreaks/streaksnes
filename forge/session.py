"""One-command level session: capture a frame and gather edit evidence."""

import json

from . import capture, mapback, prg, rom, terrain


def run(binary, trace, frame, output, *, mesen=None):
    cart = rom.inspect(binary)
    result = capture.run(binary, trace, frame)
    payload = prg.prg_bytes(binary, cart)
    nametable = result['nametable']
    mapping = mapback.locate(payload, nametable)
    mapped = sum(1 for value in mapping if value is not None)
    offset = payload.find(bytes(nametable))
    candidates = []
    if offset < 0 and mesen is not None:
        report = terrain.find(binary, trace, mesen)
        candidates = [{key: row[key] for key in ('prg_offset', 'reads', 'windows') if key in row}
                      for row in report.get('candidates', [])[:8]]
    if offset >= 0:
        next_steps = [f'Edit {output}/level.tmj in Tiled, then run '
                      f'map-plan {output}/capture.json EDITED.tmj ROM.nes plan.json']
    elif candidates:
        next_steps = ['Review the candidate PRG offsets, then rerun map-plan with --offset']
    else:
        next_steps = ['Run again with --mesen to gather runtime evidence, or locate the level data in ROM Lab']
    session = {
        'rom_sha256': cart.sha256,
        'frame': frame,
        'nametable_offset': offset if offset >= 0 else None,
        'mapped_tiles': mapped,
        'candidates': candidates,
        'files': {'screen': 'screen.png', 'tiles': 'tiles.png', 'map': 'level.tmj', 'capture': 'capture.json'},
        'next': next_steps,
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / 'screen.png').write_bytes(result['png'])
    (output / 'tiles.png').write_bytes(result['tiles'])
    (output / 'level.tmj').write_text(json.dumps(result['map'], indent=2) + '\n', encoding='utf-8')
    (output / 'capture.json').write_text(json.dumps(
        {'frame': result['frame'], 'rom_sha256': result['rom_sha256'],
         'nametable_sha256': result['nametable_sha256'], 'nametable': nametable,
         'palette': result['palette']}, indent=2) + '\n', encoding='utf-8')
    (output / 'session.json').write_text(json.dumps(session, indent=2) + '\n', encoding='utf-8')
    return session
