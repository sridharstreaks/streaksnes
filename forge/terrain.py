"""Rank observed terrain-data candidates and test controlled ROM edits locally."""

from dataclasses import dataclass
from itertools import groupby

from . import mesen, prg, rom
from .project import ForgeError

SCRIPT = mesen.SCRIPT.with_name('mesen-terrain.lua')
WINDOW = 8
MIN_CHANGES = 8
MAX_FRAMES = 3600
PAIR_LIMIT = 100000
RESULT_LIMIT = 32
NAMETABLE_ROWS = 30
TILES_PER_PAGE = NAMETABLE_ROWS * 32


@dataclass(frozen=True)
class ReplayWindow:
    first: int
    last: int
    inputs: list

    @property
    def frames(self):
        return sorted(set(range(self.first + WINDOW - 1, self.last + 1, WINDOW)) | {self.last})


def replay_window(cart, trace, first_frame, last_frame):
    if not isinstance(trace, dict) or trace.get('rom_sha256') != cart.sha256:
        raise ForgeError('Replay cartridge SHA-256 mismatch.')
    if trace.get('version') != 2 or type(trace.get('frames')) is not int or not isinstance(trace.get('inputs'), list):
        raise ForgeError('Choose a version 2 controller replay with a frame count and inputs.')
    frames = trace['frames']
    if not 1 <= frames <= 36000:
        raise ForgeError('Choose a replay with 1–36,000 frames.')
    if last_frame is None and type(first_frame) is int:
        last_frame = min(frames, first_frame + MAX_FRAMES - 1)
    if (type(first_frame) is not int or type(last_frame) is not int
            or not 1 <= first_frame <= last_frame <= frames
            or last_frame - first_frame + 1 > MAX_FRAMES):
        raise ForgeError('Choose up to 3,600 frames of the replay within frames 1–36,000.')
    # Validate all supplied events before trimming them to the capture endpoint.
    _, _, _, _, inputs = mesen.specification({'frames': frames, 'inputs': trace['inputs']})
    return ReplayWindow(first_frame, last_frame, [event for event in inputs if event[0] < last_frame])


def capture(binary, cart, window, program, *, rank_reads):
    config = '\n'.join([
        f'local firstFrame, lastFrame, windowSize = {window.first}, {window.last}, {WINDOW}',
        f'local prgSize, pairLimit, minChanges = {cart.prg_bytes}, {PAIR_LIMIT}, {MIN_CHANGES}',
        'local rankReads = ' + ('true' if rank_reads else 'false'),
        'local inputs = ' + mesen.lua_inputs(window.inputs),
    ])
    output = mesen.run_script(binary, config + '\n' + SCRIPT.read_text(encoding='utf-8'), program)
    return parse_output(output, cart, window, rank_reads=rank_reads)


def parse_output(output, cart, window, *, rank_reads):
    reads, samples, complete = {}, {}, None
    limit = len(window.frames)
    try:
        for line in output.splitlines():
            if not line.startswith('TERRAIN '):
                continue
            _, kind, *fields = line.split()
            if complete is not None:
                raise ValueError()
            if kind == 'complete':
                frame, active, capped = map(int, fields)
                if not (frame == window.last and 0 <= active <= limit and capped in (0, 1)):
                    raise ValueError()
                complete = active, bool(capped)
            elif kind == 'read' and rank_reads:
                reader, offset, active, quiet = map(int, fields)
                key = reader, offset
                if not (0 <= reader < cart.prg_bytes and 0 <= offset < cart.prg_bytes
                        and 1 <= active <= active + quiet <= limit and quiet >= 0
                        and key not in reads and len(reads) < PAIR_LIMIT):
                    raise ValueError()
                reads[key] = active, quiet
            else:
                frame_text, value = fields
                frame = int(frame_text)
                if frame in samples or len(samples) == limit:
                    raise ValueError()
                if kind == 'window' and rank_reads and 0 <= int(value) <= 4 * TILES_PER_PAGE:
                    samples[frame] = int(value)
                elif kind == 'tiles' and not rank_reads and len(value) == 8 * TILES_PER_PAGE:
                    samples[frame] = bytes.fromhex(value)
                    if len(samples[frame]) != 4 * TILES_PER_PAGE:
                        raise ValueError()
                else:
                    raise ValueError()
    except ValueError as error:
        raise ForgeError('Mesen returned a malformed terrain trace.') from error
    if complete is None or list(samples) != window.frames:
        raise ForgeError('Mesen did not finish the terrain trace. Use Mesen 2 with Lua PPU callbacks and CDL support.')
    active, capped = complete
    if active != sum(value >= MIN_CHANGES for value in samples.values() if isinstance(value, int)):
        raise ForgeError('Mesen terrain window counts disagree.')
    return reads, samples, capped


def rank_candidates(reads, cart):
    ranked = []
    for reader, addresses in groupby(sorted(reads), key=lambda key: key[0]):
        # Within each reader, split whenever the physical data offsets stop being consecutive.
        for _, run in groupby(enumerate(addresses), key=lambda entry: entry[1][1] - entry[0]):
            keys = [key for _, key in run]
            length = len(keys)
            if length < 4:
                continue
            offset = keys[0][1]
            active = sum(reads[key][0] for key in keys)
            quiet = sum(reads[key][1] for key in keys)
            affinity = active / (active + quiet)
            score = round(min(length, 256) ** 0.5 * affinity ** 2, 3)
            ranked.append({'prg_offset': offset, 'file_offset': cart.prg_offset + offset, 'length': length,
                           'reader_prg_offset': reader, 'active_observations': active, 'quiet_observations': quiet,
                           'score': score})
    ranked.sort(key=lambda entry: (-entry['score'], -entry['length'], entry['prg_offset'], entry['reader_prg_offset']))
    return ranked[:RESULT_LIMIT]


def find(binary, trace, program=None, *, first_frame=1, last_frame=None):
    cart = rom.inspect(binary)
    window = replay_window(cart, trace, first_frame, last_frame)
    reads, samples, capped = capture(binary, cart, window, program, rank_reads=True)
    return {'version': 1, 'engine': 'Mesen', 'rom_sha256': cart.sha256, 'mapper': cart.mapper,
            'first_frame': window.first, 'last_frame': window.last,
            'replay_frames': trace['frames'], 'window_frames': WINDOW, 'capture_capped': capped,
            'background_windows': [{'frame': frame, 'changed_addresses': count} for frame, count in samples.items()
                                   if count >= MIN_CHANGES],
            'candidates': rank_candidates(reads, cart)}


def compare_samples(base, target):
    differences = []
    for frame, original in base.items():
        cells = [i for i, (left, right) in enumerate(zip(original, target[frame])) if left != right]
        if cells:
            addresses = [0x2000 + (index // TILES_PER_PAGE) * 0x400 + index % TILES_PER_PAGE for index in cells[:16]]
            differences.append({'frame': frame, 'changed_addresses': len(cells), 'sample_ppu_addresses': addresses})
    return differences


def verify(binary, trace, plan, program=None, *, first_frame=1, last_frame=None):
    cart = rom.inspect(binary)
    window = replay_window(cart, trace, first_frame, last_frame)
    target = prg.edit(binary, plan)
    _, original, _ = capture(binary, cart, window, program, rank_reads=False)
    _, edited, _ = capture(target, rom.inspect(target), window, program, rank_reads=False)
    differences = compare_samples(original, edited)
    return {'version': 1, 'engine': 'Mesen', 'rom_sha256': cart.sha256, 'target_sha256': rom.inspect(target).sha256,
            'first_frame': window.first, 'last_frame': window.last, 'sampled_frames': len(original),
            'status': 'background-changed' if differences else 'no-background-change-observed',
            'first_difference': differences[0] if differences else None,
            'largest_difference': max(differences, key=lambda entry: entry['changed_addresses']) if differences else None,
            'changed_frames': len(differences)}
