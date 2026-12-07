"""Rank stable internal RAM changes across labeled level transitions."""

import json
import re

from . import hook_corpus, mesen, replay, rom, terrain
from .project import ForgeError

SCRIPT = mesen.SCRIPT.with_name('mesen-level-ram.lua')
RAM_BYTES = 0x800
MAX_SAMPLES = 256


def load_comparisons(path):
    spec = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(spec, list) or not 1 <= len(spec) <= 16:
        raise ForgeError('Provide 1–16 before/after replay comparisons.')
    result = []
    for pair in spec:
        if not isinstance(pair, dict) or set(pair) != {'before', 'after'}:
            raise ForgeError('Each comparison needs before and after replay windows.')
        resolved = {}
        for label, value in pair.items():
            if (not isinstance(value, dict) or set(value) != {'replay', 'first_frame', 'last_frame'}
                    or not isinstance(value['replay'], str)):
                raise ForgeError('Each comparison window needs a replay path and two explicit frame numbers.')
            source = hook_corpus.contained_path(path.parent, value['replay'])
            if source.stat().st_size > replay.MAX_TRACE:
                raise ForgeError('Replay exceeds the verification limit.')
            resolved[label] = {'trace': replay.parse_trace(source.read_bytes()),
                               'first_frame': value['first_frame'], 'last_frame': value['last_frame']}
        result.append(resolved)
    return result


def discover(binary, transitions, program=None):
    cart = rom.inspect(binary)
    if not isinstance(transitions, list) or not 1 <= len(transitions) <= 16:
        raise ForgeError('Provide 1–16 before/after replay comparisons.')
    snapshots, pairs = {}, []
    for comparison in transitions:
        if not isinstance(comparison, dict) or set(comparison) != {'before', 'after'}:
            raise ForgeError('Each comparison needs before and after replay windows.')
        keys = []
        for label in ('before', 'after'):
            window = comparison[label]
            if not isinstance(window, dict) or set(window) != {'trace', 'first_frame', 'last_frame'}:
                raise ForgeError('Each comparison window needs a trace and explicit start and end frames.')
            first, last = window['first_frame'], window['last_frame']
            if type(first) is not int or type(last) is not int:
                raise ForgeError('Use explicit integer frame boundaries.')
            replay = terrain.replay_window(cart, window['trace'], first, last)
            if not 2 <= replay.last - replay.first + 1 <= 32:
                raise ForgeError('Use 2–32 contiguous frames in each stable comparison window.')
            keys.append((tuple(tuple(event) for event in replay.inputs), replay.first, replay.last))
        pairs.append(keys)
    replays = group_samples(pairs)
    if sum(map(len, replays.values())) > MAX_SAMPLES:
        raise ForgeError('One comparison run supports at most 256 RAM samples.')
    for inputs, frames in replays.items():
        snapshots[inputs] = capture(binary, inputs, sorted(frames), program)
    captures = [[[snapshots[inputs][frame] for frame in range(first, last + 1)]
                 for inputs, first, last in pair] for pair in pairs]
    candidates = rank(captures)
    return {'version': 1, 'rom_sha256': cart.sha256, 'comparisons': len(pairs),
            'sample_count': sum(map(len, replays.values())), 'candidate_count': len(candidates),
            'candidates': candidates[:64]}


def group_samples(pairs):
    # Windows with identical trimmed input sequences share one cold boot.
    replays = {}
    ordered = sorted({key for pair in pairs for key in pair}, key=lambda key: -key[2])
    for inputs, first, last in ordered:
        replays.setdefault(inputs, set()).update(range(first, last + 1))
    return replays


def capture(binary, inputs, frames, program):
    source = ('local sampleFrames = {' + ','.join(map(str, frames)) + '}\nlocal inputs = '
              + mesen.lua_inputs(inputs) + '\n' + SCRIPT.read_text(encoding='utf-8'))
    output = mesen.run_script(binary, source, program)
    found = {}
    for line in output.splitlines():
        if not line.startswith('RAM '):
            continue
        match = re.fullmatch(r'RAM ([0-9]{1,5}) ([0-9a-f]{4096})', line)
        if not match or int(match[1]) in found:
            raise ForgeError('Mesen returned an invalid RAM sample.')
        found[int(match[1])] = bytes.fromhex(match[2])
    if list(found) != frames:
        raise ForgeError('Mesen did not return every RAM snapshot.')
    return found


def rank(captures):
    windows = [[list(zip(*before)), list(zip(*after))] for before, after in captures]
    candidates = []
    for address in range(RAM_BYTES):
        changes = []
        for before, after in windows:
            left, right = before[address], after[address]
            if len(set(left)) != 1 or len(set(right)) != 1 or left[0] == right[0]:
                break
            changes.append({'before': left[0], 'after': right[0]})
        if len(changes) == len(windows):
            unit = sum(change['after'] == change['before'] + 1 for change in changes)
            contiguous = sum(left['after'] == right['before'] for left, right in zip(changes, changes[1:]))
            candidates.append({'address': address, 'changes': changes, 'unit_steps': unit,
                               'contiguous_steps': contiguous})
    return sorted(candidates, key=lambda row: (-row['unit_steps'], -row['contiguous_steps'], row['address']))
