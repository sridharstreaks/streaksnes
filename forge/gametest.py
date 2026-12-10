"""Run scripted controller, RAM and frame assertions against a cartridge."""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from .project import ForgeError
from .resources import ROOT

RUNNER = ROOT / 'tools' / 'test-game.cjs'
MAX_SCRIPT = 256 * 1024


def run(binary, script):
    if not isinstance(script, dict) or not isinstance(script.get('tests'), list):
        raise ForgeError('A game test script needs a tests array.')
    data = json.dumps(script, separators=(',', ':')).encode('utf-8')
    if len(data) > MAX_SCRIPT:
        raise ForgeError('The game test script exceeds 256 KiB.')
    node = shutil.which('node')
    if node is None:
        raise ForgeError('Install Node.js 18 or later and put node on PATH to run game tests.')
    with tempfile.TemporaryDirectory(prefix='streaksnes-test-') as directory:
        rom_path = Path(directory) / 'game.nes'
        script_path = Path(directory) / 'tests.json'
        rom_path.write_bytes(binary)
        script_path.write_bytes(data)
        try:
            completed = subprocess.run([node, str(RUNNER), str(rom_path), str(script_path)],
                                       capture_output=True, text=True, timeout=120, check=False)
        except subprocess.TimeoutExpired as error:
            raise ForgeError('The game test run exceeded 120 seconds.') from error
        except OSError as error:
            raise ForgeError(f'Could not start the game test runner. {error}') from error
    if not completed.stdout.strip():
        raise ForgeError('The game test runner failed. ' + completed.stderr.strip()[:800])
    return json.loads(completed.stdout)
