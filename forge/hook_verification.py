"""Require replay parity after an observed host call takes a no-op scene detour."""

import re

from . import host_analysis, mesen, rom, scene_mapper, terrain
from .project import ForgeError

SCRIPT = mesen.SCRIPT.with_name('mesen-verify-hook.lua')


class VerificationFailure(ForgeError):
    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


def verify(binary, trace, profile, program=None, *, first_frame=1, last_frame=None, watches=(), settle_frames=0):
    if type(settle_frames) is not int or not 0 <= settle_frames <= 3:
        raise ForgeError('Allow zero to three hook frames for video settling.')
    cart = rom.inspect(binary)
    window = terrain.replay_window(cart, trace, first_frame, last_frame)
    target = scene_mapper.install(binary, b'\x60', profile)
    padding = check_rts_padding(binary, trace, profile, program, through=window.last)
    site = profile['site']
    scan = host_analysis.scan(binary, trace, program, first_frame=window.first, last_frame=window.last,
                              watches=watches, site=site)
    hook = profile.get('hook', 'jsr')
    if hook == 'jsr':
        candidates = [row for row in scan['candidates'] if row['cpu_address'] == site]
    else:
        kind = {'jmp': 'JMP', 'jmp-indirect': 'JMP indirect', 'rts': 'RTS'}[hook]
        candidates = [row for row in scan['observed_transfers'] if row['cpu_address'] == site and row['kind'] == kind]
    fixed_in_bank = cart.mapper == 4 and 'scene_address' in profile
    if (len(candidates) != 1 or not (candidates[0]['fixed_window'] or candidates[0]['in_bank_window'])
            or not (candidates[0]['stable_resume_state'] or fixed_in_bank
                    and candidates[0]['entry_states'] and not scan['capture_capped']
                    and all(state['prg_offsets'][3] == cart.prg_bytes - 0x2000
                            for state in candidates[0]['entry_states']))):
        raise VerificationFailure('unstable-or-unobserved-transfer',
                                  'The replay needs a reviewed transfer with one observed resume state.')
    candidate = candidates[0]
    if candidate['target_cpu_address'] != profile['original']:
        raise VerificationFailure('target-mismatch', 'The observed call target differs from the profile.')
    for state in candidate['entry_states']:
        if not fixed_in_bank and state['resume_bank'] != profile['resume_bank']:
            raise VerificationFailure('resume-state-mismatch', 'The profile resume bank differs from the replay.')
        if cart.mapper == 1 and (state['mmc1_mode'] != 3 or state['mmc1_shift_count'] != 0
                                 or state['prg_ram_disabled'] != profile['prg_ram_disabled']):
            raise VerificationFailure('resume-state-mismatch',
                                      'MMC1 requires mode 3, an empty serial latch, and the observed PRG RAM flag.')
        if cart.mapper == 4 and not fixed_in_bank and state['mmc3_bank_select'] != profile['bank_select']:
            raise VerificationFailure('resume-state-mismatch', 'The profile MMC3 bank-select byte differs from the replay.')
    original_offset, entry, scene_offset = scene_mapper.locations(cart, profile)
    expanded = rom.inspect(target)
    patched_offset, _, _ = scene_mapper.locations(expanded, profile)
    original, original_hits, _ = capture(binary, window, site, watches, program, original_offset, entry, -1)
    patched, patched_hits, scenes = capture(target, window, site, watches, program, patched_offset, entry, scene_offset)
    scanned_hits = sum(state['observed_calls'] for state in candidate['entry_states'])
    if not (scanned_hits == original_hits == patched_hits == scenes and scenes > 0):
        raise VerificationFailure('hit-count-mismatch',
                                  f'Hook hit counts differ (scan {scanned_hits}, original {original_hits}, patched {patched_hits}, scene {scenes}).')
    allowed_until, video_differences = -1, []
    for index, (baseline, edited) in enumerate(zip(original, patched)):
        frame = window.first + index
        if baseline[3] and settle_frames:
            allowed_until = frame + settle_frames - 1
        if baseline[1:] != edited[1:]:
            raise VerificationFailure('runtime-trace-mismatch',
                                      f'No-op hook changed video register writes, watched RAM, or hook timing at frame {frame}.')
        if baseline[0] != edited[0]:
            if frame > allowed_until:
                raise VerificationFailure('pixel-mismatch', f'No-op hook changed rendered pixels at frame {frame}.')
            video_differences.append(frame)
    return {'status': 'verified-for-replay', 'mapper': cart.mapper, 'source_sha256': cart.sha256,
            'first_frame': window.first, 'last_frame': window.last, 'observed_scene_entries': scenes,
            'screen_register_writes': sum(row[2] for row in original), 'compared_frames': len(original),
            'watched_ram_addresses': list(watches), 'entry_states': candidate['entry_states'],
            'in_bank': 'scene_address' in profile, 'rts_padding_coverage': padding, 'settle_frames': settle_frames, 'video_differences_within_settle_window': video_differences}


def check_rts_padding(binary, trace, profile, program=None, *, through=None):
    if profile.get('hook', 'jsr') != 'rts':
        return None
    cart = rom.inspect(binary)
    if not isinstance(trace, dict) or type(trace.get('frames')) is not int:
        raise ForgeError('RTS hooks need a cold-boot coverage replay.')
    first = trace['frames'] if through is None else through
    window = terrain.replay_window(cart, trace, first, first)
    start, _, _ = scene_mapper.locations(cart, profile)
    offset = start + 1
    flags = mesen.cdl_span(binary, window.last, window.inputs, offset, 2, program)
    if any(flag & 3 for flag in flags):
        raise VerificationFailure('rts-padding-used',
                                  'The original replay logs code or data in the bytes after the RTS. Choose another hook.')
    return {'prg_offset': offset, 'length': 2, 'first_frame': 1, 'last_frame': window.last,
            'cdl_flags': list(flags)}


def capture(binary, window, site, watches, program, site_offset, entry, scene_offset):
    config = '\n'.join((
        f'local firstFrame, lastFrame, site = {window.first}, {window.last}, {site}',
        f'local siteOffset, sceneAddress, sceneOffset = {site_offset}, {entry}, {scene_offset}',
        'local inputs = ' + mesen.lua_inputs(window.inputs),
        'local watches = {' + ','.join(map(str, watches)) + '}',
    ))
    output = mesen.run_script(binary, config + '\n' + SCRIPT.read_text(encoding='utf-8'), program)
    frames, complete = [], None
    try:
        for row in output.splitlines():
            if not row.startswith('HOOK '):
                continue
            _, kind, *values = row.split()
            if complete is not None:
                raise ValueError()
            if kind == 'frame':
                frame, video, writes, count, hits, ram = values
                if (int(frame) != window.first + len(frames) or int(frame) > window.last
                        or not all(re.fullmatch('[0-9a-f]{16}', value) for value in (video, writes))
                        or min(int(count), int(hits)) < 0 or (watches and not re.fullmatch(f'[0-9a-f]{{{2 * len(watches)}}}', ram))
                        or (not watches and ram != '-')):
                    raise ValueError()
                frames.append((video, writes, int(count), int(hits), ram))
            elif kind == 'complete':
                hits, scenes = map(int, values)
                if min(hits, scenes) < 0:
                    raise ValueError()
                complete = hits, scenes
            else:
                raise ValueError()
    except ValueError as error:
        raise ForgeError('Mesen returned malformed hook verification output.') from error
    if complete is None or len(frames) != window.last - window.first + 1:
        raise ForgeError('Mesen did not finish hook verification.')
    return frames, *complete
