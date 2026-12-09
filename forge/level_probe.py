"""Verify candidate stage IDs by changing RAM at one replayed PRG instruction."""

import re

from . import mesen, rom, terrain
from .project import ForgeError, fields

SCRIPT = mesen.SCRIPT.with_name('mesen-level-probe.lua')


def ram_address(address):
    return type(address) is int and (0 <= address < 0x800 or 0x6000 <= address < 0x8000)


def byte(value):
    return type(value) is int and 0 <= value <= 255


def verify(binary, trace, spec, program=None):
    cart = rom.inspect(binary)
    fields(spec, 'source_sha256 site prg_offset trigger_frame observe_frame candidates trials', 'Level probe')
    if spec['source_sha256'] != cart.sha256:
        raise ForgeError('The level probe was reviewed for a different cartridge.')
    site, offset, trigger, frame, candidates, trials = (spec[key] for key in (
        'site', 'prg_offset', 'trigger_frame', 'observe_frame', 'candidates', 'trials'))
    if (not all(type(value) is int for value in (site, offset, trigger, frame))
            or not 0x8000 <= site <= 0xffff or not 0 <= offset < cart.prg_bytes or not 1 <= trigger < frame):
        raise ForgeError('Supply a physical PRG hook, its exact replay frame, and a later observation frame.')
    window = terrain.replay_window(cart, trace, frame, frame)
    if (not isinstance(candidates, list) or not 1 <= len(candidates) <= 8
            or any(not isinstance(group, list) or not 1 <= len(group) <= 2
                   or not all(ram_address(address) for address in group)
                   or len(set(group)) != len(group) for group in candidates)
            or any(len(group) != len(candidates[0]) for group in candidates)
            or len({tuple(group) for group in candidates}) != len(candidates)):
        raise ForgeError('Supply up to eight distinct one- or two-byte RAM candidates of the same width.')
    if not isinstance(trials, list) or not trials or len(candidates) * len(trials) > 24:
        raise ForgeError('Supply at least one trial and at most 24 candidate/value combinations.')
    candidate_bytes = {address for group in candidates for address in group}
    checkpoints, seen = set(), set()
    for trial in trials:
        fields(trial, 'value expect', 'Level trial')
        values, checks = trial['value'], trial['expect']
        if (not isinstance(values, list) or len(values) != len(candidates[0]) or not all(map(byte, values))
                or tuple(values) in seen):
            raise ForgeError('Each trial needs a distinct byte value for every candidate address.')
        seen.add(tuple(values))
        if (not isinstance(checks, list) or not 1 <= len(checks) <= 8
                or any(not isinstance(pair, list) or len(pair) != 2 or not ram_address(pair[0])
                       or pair[0] in candidate_bytes or not byte(pair[1]) for pair in checks)
                or len({pair[0] for pair in checks}) != len(checks)):
            raise ForgeError('Supply independent RAM checks for the expected stage and gameplay state.')
        checkpoints.update(pair[0] for pair in checks)
    if len(checkpoints) > 16:
        raise ForgeError('Use up to 16 distinct checkpoint bytes.')
    addresses = sorted(checkpoints)
    outcomes = []
    for group in candidates:
        baseline = capture(binary, window, site, offset, trigger, group, [], addresses, program)
        for trial in trials:
            values, checks = trial['value'], trial['expect']
            row = {'candidate': group, 'value': values, 'baseline': baseline, 'expected': checks}
            try:
                changed = capture(binary, window, site, offset, trigger, group, values, addresses, program)
                row.update(status=classify(baseline, changed, values, checks), observed=changed)
            except mesen.TraceFailure as error:
                row.update(status='emulator-error', observed=None, detail=str(error))
            outcomes.append(row)
    return {'version': 1, 'rom_sha256': cart.sha256, 'site': site, 'prg_offset': offset,
            'trigger_frame': trigger, 'observe_frame': frame, 'trials': outcomes}


def classify(baseline, observed, values, checks):
    if baseline is None or observed is None:
        return 'hook-not-observed'
    if not baseline['mapped'] or not observed['mapped']:
        return 'ram-not-mapped'
    if observed['old'] != baseline['old']:
        return 'baseline-diverged'
    if not all(observed['ram'].get(address) == value for address, value in checks):
        return 'checkpoint-mismatch'
    if all(baseline['ram'].get(address) == value for address, value in checks):
        return 'baseline-confirmed' if baseline['old'] == values else 'no-distinct-route-evidence'
    return 'verified-for-replay'


def capture(binary, window, site, offset, trigger, candidate, values, watches, program):
    def table(items):
        return '{' + ','.join(map(str, items)) + '}'
    config = '\n'.join((f'local site, siteOffset, triggerFrame, lastFrame = {site}, {offset}, {trigger}, {window.last}',
                        f'local candidate, values, watches = {table(candidate)}, {table(values)}, {table(watches)}',
                        'local inputs = ' + mesen.lua_inputs(window.inputs)))
    output = mesen.run_script(binary, config + '\n' + SCRIPT.read_text(encoding='utf-8'), program)
    lines = [line for line in output.splitlines() if line.startswith('LEVEL ')]
    if lines == ['LEVEL missed']:
        return None
    if lines == ['LEVEL unmapped']:
        return {'mapped': False}
    pattern = rf'LEVEL done ([0-9a-f]{{{2 * len(candidate)}}}) ([0-9a-fx]{{{2 * len(watches)}}}) ([0-9a-f]{{16}})'
    match = re.fullmatch(pattern, lines[0]) if len(lines) == 1 else None
    if not match:
        raise ForgeError('Mesen did not return a complete stage probe.')
    raw = [match[2][index:index+2] for index in range(0, len(match[2]), 2)]
    if any('x' in value and value != 'xx' for value in raw):
        raise ForgeError('Mesen reported invalid stage checkpoint bytes.')
    return {'mapped': True, 'old': list(bytes.fromhex(match[1])),
            'ram': dict(zip(watches, (None if item == 'xx' else int(item, 16) for item in raw))),
            'framebuffer': match[3]}
