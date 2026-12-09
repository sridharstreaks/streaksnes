"""Compare map structure and observed sprite pressure without a game adapter."""

import hashlib
import json
import re

from . import mesen, movie_checkpoints, movies, rom, terrain
from .project import ForgeError

SCRIPT = mesen.SCRIPT.with_name('mesen-quality.lua')
METHOD = 'mesen-oam-sprite-pressure-v1'
RUNTIME_METRICS = ('peak_sprites_per_scanline', 'over_budget_frame_share')
MAP_METRICS = ('solid_cell_share', 'spawns_per_screen_area', 'peak_spawn_markers_per_viewport')


def sprite_report(output, window):
    hotspots = []
    complete = None
    previous_frame = window.first - 1
    try:
        for line in output.splitlines():
            if not line.startswith('QUALITY '):
                continue
            _, kind, *values = line.split()
            if complete is not None:
                raise ValueError()
            if kind == 'complete':
                frame, sampled, enabled, overflow, peak = map(int, values)
                if (frame != window.last or sampled != window.last - window.first + 1
                        or not 0 <= overflow <= enabled <= sampled or not 0 <= peak <= 64
                        or len(hotspots) != min(24, overflow) or bool(overflow) != (peak > 8)
                        or (not enabled and peak) or any(hit['sprites'] > peak for hit in hotspots)):
                    raise ValueError()
                complete = enabled, overflow, peak
                continue
            frame, y, count, lines = map(int, values)
            if (kind != 'hotspot' or not previous_frame < frame <= window.last or len(hotspots) == 24
                    or not 9 <= count <= 64 or not 1 <= lines <= 239 or not 1 <= y <= 239):
                raise ValueError()
            previous_frame = frame
            hotspots.append({'frame': frame, 'peak_scanline': y, 'sprites': count, 'over_budget_scanlines': lines})
    except ValueError as error:
        raise ForgeError('Mesen returned malformed sprite telemetry.') from error
    if complete is None:
        raise ForgeError('Mesen did not finish sprite telemetry. Use Mesen 2 with Lua OAM and PPU state support.')
    sampled, overflow, peak = complete
    return {'sprite_enabled_frames': sampled, 'over_budget_frames': overflow,
            'peak_sprites_per_scanline': peak if sampled else None,
            'over_budget_frame_share': round(overflow / sampled, 6) if sampled else None,
            'first_hotspots': hotspots}


def audit(binary, trace, program=None, *, first_frame=1, last_frame=None, tiled=None):
    return measure(binary, trace, program, first_frame, last_frame, tiled)


def audit_movie(binary, raw, format_name, program=None, *, first_frame=1, last_frame=None, tiled=None, checks=None):
    trace, movie = movies.import_movie(binary, raw, format_name)
    return measure(binary, trace, program, first_frame, last_frame, tiled, movie=movie, checks=checks)


def measure(binary, trace, program, first_frame, last_frame, tiled, *, movie=None, checks=None):
    cart = rom.inspect(binary)
    window = terrain.replay_window(cart, trace, first_frame, last_frame)
    static = inspect_map(tiled) if tiled is not None else None
    config = (f'local firstFrame, lastFrame = {window.first}, {window.last}\n'
              f'local inputs = {mesen.lua_inputs(window.inputs)}\n')
    if movie is not None:
        witness, expected, profile = movie_checkpoints.configuration(cart, checks, window.last)
        config += witness
    else:
        config += 'local movieChecks, movieProfile = {}, nil\n'
    output = mesen.run_script(binary, config + SCRIPT.read_text(encoding='utf-8'), program)
    report = {'version': 1, 'method': METHOD, 'rom_sha256': cart.sha256,
              'first_frame': window.first, 'last_frame': window.last,
              'runtime': sprite_report(output, window), 'map': static,
              'unmeasured': ['collision reachability', 'damage reaction time', 'active enemy slots', 'softlocks']}
    if movie is not None:
        verification = movie_checkpoints.verified(output, expected, profile, window.last)
        trace = {**trace, 'frames': window.last, 'inputs': window.inputs, 'checks': verification['checks']}
        report.update(movie=movie, verification=verification, replay=trace)
    report['replay_sha256'] = hashlib.sha256(json.dumps(trace, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return report


def integer(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


def viewport_peak(points):
    peak = 0
    for left in {x for x, _ in points}:
        rows = sorted(y for x, y in points if left <= x < left + 256)
        top = 0
        for bottom, y in enumerate(rows):
            while y - rows[top] >= 240:
                top += 1
            peak = max(peak, bottom - top + 1)
    return peak


def inspect_map(tiled):
    if not isinstance(tiled, dict) or tiled.get('orientation') != 'orthogonal' or tiled.get('infinite') is not False:
        raise ForgeError('Use a finite orthogonal Tiled JSON map.')
    columns, rows, tile_w, tile_h = (tiled.get(key) for key in ('width', 'height', 'tilewidth', 'tileheight'))
    if (not all(integer(n, 1, 8192) for n in (columns, rows)) or columns * rows > 65536
            or not all(integer(n, 1, 128) for n in (tile_w, tile_h))):
        raise ForgeError('Tiled maps must fit within 65,536 cells, with tile sizes from 1 to 128 pixels.')
    layers = tiled.get('layers')
    if not isinstance(layers, list) or any(not isinstance(layer, dict) for layer in layers):
        raise ForgeError('Tiled map layers are missing or invalid.')
    selected = {}
    for name in ('Solid terrain', 'Enemy spawns'):
        matches = [layer for layer in layers if layer.get('name') == name]
        if len(matches) != 1 or any(matches[0].get(key, 0) != 0 for key in ('offsetx', 'offsety', 'x', 'y')):
            raise ForgeError(f'Use one unshifted, top-level Tiled layer named {name}.')
        selected[name] = matches[0]
    solids = selected['Solid terrain']
    width, height = columns * tile_w, rows * tile_h
    if solids.get('type') == 'tilelayer':
        cells = solids.get('data')
        if (not isinstance(cells, list) or len(cells) != columns * rows
                or any(not integer(n, 0, 0xffffffff) for n in cells)
                or (solids.get('width'), solids.get('height')) != (columns, rows)):
            raise ForgeError('Use uncompressed tile IDs in the Solid terrain layer.')
        occupied = sum(bool(n & 0x0fffffff) for n in cells)
    else:
        stride = columns + 1
        changes = [0] * (stride * (rows + 1))
        for obj in objects(solids, 65536):
            x, y, w, h = (obj.get(key) for key in ('x', 'y', 'width', 'height'))
            if (not all(integer(n, 0, size) for n, size in zip((x, y, w, h), (width, height, width, height)))
                    or not w or not h or x + w > width or y + h > height
                    or (x % tile_w or w % tile_w or y % tile_h or h % tile_h)
                    or obj.get('rotation', 0) != 0
                    or any(key in obj for key in ('gid', 'template', 'ellipse', 'point', 'polygon', 'polyline', 'text'))):
                raise ForgeError('Solid terrain objects must be unrotated, grid-aligned rectangles inside the map.')
            left, right = x // tile_w, (x + w) // tile_w
            top, bottom = y // tile_h * stride, (y + h) // tile_h * stride
            changes[top + left] += 1
            changes[top + right] -= 1
            changes[bottom + left] -= 1
            changes[bottom + right] += 1
        occupied = 0
        vertical = [0] * columns
        for row in range(rows):
            overlap = 0
            for column in range(columns):
                vertical[column] += changes[row * stride + column]
                overlap += vertical[column]
                occupied += overlap > 0
    points = []
    for obj in objects(selected['Enemy spawns'], 512):
        x, y = obj.get('x'), obj.get('y')
        if not integer(x, 0, width - 1) or not integer(y, 0, height - 1):
            raise ForgeError('Enemy spawn coordinates must be whole pixels inside the map.')
        points.append((x, y))
    return {'width_pixels': width, 'height_pixels': height, 'placed_spawns': len(points),
            'solid_cell_share': round(occupied / (columns * rows), 6),
            'spawns_per_screen_area': round(len(points) * (256 * 240) / (width * height), 6),
            'peak_spawn_markers_per_viewport': viewport_peak(points)}


def objects(layer, limit):
    entries = layer.get('objects')
    if (layer.get('type') != 'objectgroup' or not isinstance(entries, list) or len(entries) > limit
            or any(not isinstance(entry, dict) for entry in entries)):
        raise ForgeError(f'Use a Tiled {layer["name"]} object layer with up to {limit:,} objects.')
    return entries


def compare(candidate, baselines):
    if not isinstance(baselines, list) or not 1 <= len(baselines) <= 8:
        raise ForgeError('Supply 1–8 original-stage audit reports.')
    for report in [candidate, *baselines]:
        if (not isinstance(report, dict) or report.get('version') != 1 or report.get('method') != METHOD
                or not re.fullmatch(r'[0-9a-f]{64}', str(report.get('rom_sha256', '')))
                or not isinstance(report.get('runtime'), dict)
                or (report.get('map') is not None and not isinstance(report['map'], dict))):
            raise ForgeError('Use version 1 quality reports from the same capture method.')
    if len({baseline['rom_sha256'] for baseline in baselines}) != 1:
        raise ForgeError('All original-stage baselines must use the same original ROM revision.')
    results = []
    for section, metrics in (('runtime', RUNTIME_METRICS), ('map', MAP_METRICS)):
        for metric in metrics:
            subject = metric_value(candidate, section, metric)
            samples = [value for item in baselines if (value := metric_value(item, section, metric)) is not None]
            low, high = (min(samples), max(samples)) if samples else (None, None)
            status = 'unmeasured'
            if subject is not None and samples:
                status = 'below_reference' if subject < low else 'above_reference' if subject > high else 'within_reference'
            results.append({'metric': metric, 'candidate': subject, 'reference_min': low, 'reference_max': high,
                            'reference_count': len(samples), 'status': status})
    return {'version': 1, 'candidate_sha256': candidate['rom_sha256'], 'original_sha256': baselines[0]['rom_sha256'],
            'metrics': results}


def metric_value(report, section, key):
    value = (report.get(section) or {}).get(key)
    limit = {'peak_sprites_per_scanline': 64, 'spawns_per_screen_area': 256 * 240 * 512,
             'peak_spawn_markers_per_viewport': 512}.get(key, 1)
    if value is not None and not (type(value) in (int, float) and 0 <= value <= limit):
        raise ForgeError(f'Quality report has an invalid {key} value.')
    return value
