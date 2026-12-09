"""Generate and verify a bounded controller replay using a known engine profile."""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from . import build, rom
from .adapters import batman, mitsume
from .project import ForgeError
from .resources import ROOT

RUNNER = ROOT / 'tools' / 'complete.cjs'
DEFAULT_BUDGET = 24_000
PROFILES = ('mitsume', 'signal', 'batman')


def run(binary, profile, *, budget=DEFAULT_BUDGET):
    if type(budget) is not int or not 1000 <= budget <= 48000:
        raise ForgeError('Choose a completion budget between 1,000 and 48,000 frames.')
    cart = rom.inspect(binary)
    if cart.has_trainer or cart.format == 'NES 2.0':
        raise ForgeError('JSNES completion search requires an iNES cartridge without a trainer.')
    if profile == 'mitsume':
        config = mitsume.completion_profile(binary, cart)
    elif profile == 'batman':
        config = batman.completion_profile(binary, cart)
    elif profile == 'signal':
        config = {'rooms': [room['name'] for room in build.reopen(binary)['rooms']]}
    else:
        raise ForgeError('Choose a supported completion profile.')
    node = shutil.which('node')
    if node is None:
        raise ForgeError('Install Node.js 18 or later and put node on PATH to generate completion replays.')
    with tempfile.TemporaryDirectory(prefix='streaksnes-completion-') as directory:
        cartridge = Path(directory) / 'game.nes'
        settings = Path(directory) / 'profile.json'
        cartridge.write_bytes(binary)
        settings.write_text(json.dumps(config), encoding='utf-8')
        command = [node, str(RUNNER), str(cartridge), profile, str(settings), str(budget)]
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=180, check=False)
        except subprocess.TimeoutExpired as error:
            raise ForgeError('Completion search exceeded 180 seconds. Use a smaller frame budget.') from error
        except OSError as error:
            raise ForgeError(f'Could not start the completion runner. {error}') from error
    if result.returncode:
        raise ForgeError('Completion search failed. ' + result.stderr.strip()[:800])
    return json.loads(result.stdout)
