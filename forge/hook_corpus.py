"""Run replay-bound hook experiments and report successes and blockers by mapper."""

from collections import Counter
import json
from pathlib import Path
from pathlib import Path

from . import hook_verification, host_analysis, replay, rom, scene_mapper
from .project import ForgeError, fields


def run(manifest_path, program=None):
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    fields(manifest, 'version cases', 'Hook corpus')
    cases = manifest['cases']
    if type(manifest['version']) is not int or manifest['version'] != 1 or not isinstance(cases, list) or not 1 <= len(cases) <= 128:
        raise ForgeError('Use a version 1 corpus with 1–128 cases.')
    entries = [run_case(case, manifest_path.parent, program) for case in cases]
    groups = sorted({(entry['kind'], entry['mapper']) for entry in entries if 'mapper' in entry})
    coverage = []
    for mapper in (1, 2, 3, 4, 7):
        released = [row for row in entries if row['kind'] == 'released' and row.get('mapper') == mapper]
        revisions = {row['rom_sha256'] for row in released}
        passed = {row['rom_sha256'] for row in released if row['result'] == 'verified-for-replay'}
        coverage.append({'mapper': mapper, 'released_revisions': len(revisions), 'verified_revisions': len(passed),
                         'remaining_to_ten': max(0, 10 - len(revisions))})
    return {'version': 1, 'cases': entries, 'released_coverage': coverage,
            'blockers': dict(Counter(row['reason'] for row in entries if 'reason' in row)), 'counts': [
        {'kind': kind, 'mapper': mapper,
         **dict(Counter(entry['result'] for entry in entries
                        if entry['kind'] == kind and entry.get('mapper') == mapper))}
        for kind, mapper in groups
    ]}


def contained_path(directory, value):
    root = directory.resolve()
    requested = Path(value)
    if requested.is_absolute() or '..' in requested.parts:
        raise ForgeError('Corpus inputs must stay inside the manifest folder.')
    try:
        path = (root / requested).resolve()
    except RuntimeError as error:
        raise ForgeError('Corpus input has an invalid symlink.') from error
    if path == root or not path.is_relative_to(root):
        raise ForgeError('Corpus inputs must stay inside the manifest folder.')
    return path


def run_case(case, directory, program):
    fields(case, 'name kind rom replay profile first_frame last_frame watches', 'Corpus case')
    if (not isinstance(case['name'], str) or not case['name'].strip() or case['kind'] not in ('released', 'fixture')
            or any(not isinstance(case[key], str) or not case[key] for key in ('rom', 'replay'))):
        raise ForgeError('Each corpus case needs a name, kind, ROM and replay.')
    row = {'name': case['name'], 'kind': case['kind']}
    profile = case['profile']
    phase = 'rom-input'
    try:
        path = contained_path(directory, case['rom'])
        if path.stat().st_size > rom.MAX_ROM:
            raise ForgeError('ROM exceeds the inspection limit.')
        binary = path.read_bytes()
        cart = rom.inspect(binary)
        row.update(mapper=cart.mapper, rom_sha256=cart.sha256)
        phase = 'replay-input'
        replay_path = contained_path(directory, case['replay'])
        if replay_path.stat().st_size > replay.MAX_TRACE:
            raise ForgeError('Replay exceeds the verification limit.')
        trace = replay.parse_trace(replay_path.read_bytes())
        options = {key: case[key] for key in ('first_frame', 'last_frame', 'watches')}
        phase = 'scan'
        report = host_analysis.scan(binary, trace, program, **options)
        row.update(first_frame=report['first_frame'], last_frame=report['last_frame'],
                   complete_scan=not report['capture_capped'], candidate_count=len(report['candidates']),
                   stable_candidates=sum((call['fixed_window'] or call['in_bank_window']) and call['stable_resume_state']
                                         for call in report['candidates']))
        if profile is None:
            reason = ('scan-capped' if not row['complete_scan'] else 'no-stable-site' if not row['stable_candidates']
                      else 'profile-required')
            return {**row, 'result': 'scan-only', 'reason': reason,
                    'detail': 'A reviewed site and padding span are required.'}
        phase = 'profile-install'
        scene_mapper.install(binary, b'\x60', profile)
        row['hook_site'] = profile['site']
        phase = 'verification'
        proof = hook_verification.verify(binary, trace, profile, program, **options)
        return {**row, 'result': proof['status'], 'frames': proof['compared_frames'], 'in_bank': proof['in_bank'],
                'scene_entries': proof['observed_scene_entries'], 'video_writes': proof['screen_register_writes']}
    except OSError as error:
        return {**row, 'result': 'unavailable', 'reason': phase + '-unavailable', 'detail': error.strerror or str(error)}
    except hook_verification.VerificationFailure as error:
        return {**row, 'result': 'rejected', 'reason': error.reason, 'detail': str(error)}
    except ValueError as error:
        return {**row, 'result': 'rejected', 'reason': phase + '-rejected', 'detail': str(error)}
