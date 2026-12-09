"""Run SHA-256-bound controller traces with the bundled JSNES runner."""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from . import rom
from .project import ForgeError
from .resources import ROOT

RUNNER = ROOT / 'tools' / 'replay.cjs'
REVIEW_RUNNER = RUNNER.with_name('review.cjs')
MAX_TRACE = 1024 * 1024
BUTTON_MASK = {button: 1 << bit for bit, button in enumerate(('A', 'B', 'SELECT', 'START', 'UP', 'DOWN', 'LEFT', 'RIGHT'))}


def parse_trace(raw):
    if len(raw) > MAX_TRACE:
        raise ForgeError('Replay JSON exceeds 1 MiB.')
    return json.loads(raw)


def run(binary, trace, *, stop_at=None, review=None):
    cartridge = rom.inspect(binary)
    if cartridge.has_trainer or cartridge.format == 'NES 2.0':
        raise ForgeError('JSNES replay requires an iNES cartridge without a trainer.')
    if not isinstance(trace, dict) or trace.get('rom_sha256') != cartridge.sha256:
        raise ForgeError('Replay cartridge SHA-256 mismatch.')
    node = shutil.which('node')
    if node is None:
        raise ForgeError('Install Node.js 18 or later and put node on PATH to run replays.')
    data = json.dumps(trace, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    if len(data) > MAX_TRACE:
        raise ForgeError('Replay JSON exceeds 1 MiB.')
    with tempfile.TemporaryDirectory(prefix='streaksnes-replay-') as directory:
        cartridge_path = Path(directory) / 'game.nes'
        trace_path = Path(directory) / 'replay.json'
        cartridge_path.write_bytes(binary)
        trace_path.write_bytes(data)
        runner = REVIEW_RUNNER if review is not None else RUNNER
        command = [node, str(runner), str(cartridge_path), str(trace_path)]
        limit = 45
        if review is not None:
            profile = Path(directory) / 'review.json'
            profile.write_text(json.dumps(review), encoding='utf-8')
            command.append(str(profile))
            limit = 120
        if stop_at is not None:
            command.extend(['--until', str(stop_at)])
        try:
            completed = subprocess.run(command, capture_output=True, text=True, timeout=limit, check=False)
        except subprocess.TimeoutExpired as error:
            raise ForgeError(f'Replay exceeded the {limit}-second run limit.') from error
        except OSError as error:
            raise ForgeError(f'Could not start the replay runner. {error}') from error
    if completed.returncode:
        raise ForgeError('Replay failed. ' + completed.stderr.strip()[:800])
    return json.loads(completed.stdout)
