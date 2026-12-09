"""Search for replayable gameplay checkpoints from a cartridge alone."""

import json
import shutil
import subprocess

from . import rom
from .project import ForgeError
from .resources import ROOT

RUNNER = ROOT / 'tools' / 'discover.cjs'
DEFAULT_BUDGET = 32_000
DEFAULT_DEPTH = 3_600


def run(binary, *, budget=DEFAULT_BUDGET, depth=DEFAULT_DEPTH):
    if type(budget) is not int or not 1_000 <= budget <= 120_000:
        raise ForgeError('Choose a search budget between 1,000 and 120,000 frames.')
    if type(depth) is not int or not 500 <= depth <= 36_000:
        raise ForgeError('Choose a route depth between 500 and 36,000 frames.')
    cartridge = rom.inspect(binary)
    if cartridge.has_trainer or cartridge.format == 'NES 2.0':
        raise ForgeError('JSNES discovery requires an iNES cartridge without a trainer.')
    node = shutil.which('node')
    if node is None:
        raise ForgeError('Install Node.js 18 or later and put node on PATH to run discovery.')
    command = [node, str(RUNNER), str(budget), str(depth)]
    try:
        completed = subprocess.run(command, input=binary, capture_output=True, timeout=180, check=False)
    except subprocess.TimeoutExpired as error:
        raise ForgeError('Discovery exceeded the 180-second run limit. Try a smaller budget.') from error
    if completed.returncode:
        detail = completed.stderr.decode('utf-8', errors='replace').strip()[:800]
        raise ForgeError(f'Discovery failed. {detail}')
    return json.loads(completed.stdout)
