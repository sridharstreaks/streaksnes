"""Check the cartridge header and replay the controller proof in headless Mesen."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parent.parent


def cartridge(path):
    data = path.read_bytes()
    if len(data) != 16 + 32768 + 8192 or data[:16] != b'NES\x1a\x02\x01\x01' + bytes(9):
        raise ValueError('Expected 32 KiB PRG, 8 KiB CHR, and vertical iNES NROM mirroring.')
    vectors = [int.from_bytes(data[16+offset:18+offset], 'little') for offset in range(32762, 32768, 2)]
    if any(not 0x8000 <= vector < 0xfffa for vector in vectors):
        raise ValueError('Every interrupt vector must point into the program.')
    return sha256(data).hexdigest()


def arrays(source, name, length):
    return [[int(value, 16) for value in re.findall(r'\$([0-9a-f]{2})', body)]
            for body in re.findall(fr'^{name}_\d+:\n((?:    \.db [^\n]+\n)+)', source, re.M)
            if len(re.findall(r'\$[0-9a-f]{2}', body)) == length]


def lua_table(rows):
    return '{' + ','.join('{' + ','.join(map(str, row)) + '}' for row in rows) + '}'


def run_mesen(program, rom, setup):
    with tempfile.TemporaryDirectory(prefix='tidebreak-mesen-') as name:
        path = Path(name)
        settings = path / 'Mesen2'
        settings.mkdir()
        (settings / 'settings.json').write_text('{"Nes":{"Port1":{"Type":"NesController"}}}')
        script = path / 'verify.lua'
        script.write_text(setup + (ROOT / 'tools/verify.lua').read_text())
        env = {**os.environ, 'XDG_CONFIG_HOME': str(path), 'SDL_VIDEODRIVER': 'dummy',
               'SDL_AUDIODRIVER': 'dummy', 'DOTNET_SYSTEM_GLOBALIZATION_INVARIANT': '1'}
        result = subprocess.run([program, '--testrunner', '--enableStdout', '--timeout=30',
                                 str(rom.resolve()), str(script)], capture_output=True, text=True,
                                cwd=path, env=env, timeout=40)
        messages = [line for line in result.stdout.splitlines() if 'PASS ' in line or 'FAIL ' in line]
        if result.returncode or not messages or any('FAIL ' in line for line in messages):
            raise ValueError('\n'.join(messages) or result.stderr or result.stdout or 'Mesen verification failed.')
        print(messages[-1])


def replay(program, path):
    program = shutil.which(program)
    if not program:
        raise ValueError('Install Mesen 2 and select its executable with make verify MESEN=/path/to/Mesen.')
    program = str(Path(program).resolve())
    trace = json.loads((ROOT / 'levels/clear-input.json').read_text())
    if cartridge(path) != trace['rom_sha256']:
        raise ValueError('The clear replay belongs to a different ROM build.')
    generated = (ROOT / 'build/assets.inc').read_text()
    tiles = arrays(generated, 'level_col', 30)
    attrs = arrays(generated, 'level_attr', 8)
    if len(tiles) != 192 or len(attrs) != 48:
        raise ValueError('Build the map and graphics before verification.')
    base = 'local terrain = ' + lua_table(tiles) + '\nlocal attributes = ' + lua_table(attrs) + '\n'
    run_mesen(program, path, base + 'local inputs = ' + lua_table(trace['inputs']) +
              f'\nlocal retry, budget = false, {trace["frames"]}\n')
    before_gap = [event for event in trace['inputs'] if event[0] < 225]
    before_gap.append([225, 128])
    run_mesen(program, path, base + 'local inputs = ' + lua_table(before_gap) +
              '\nlocal retry, budget = true, 390\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    actions.add_parser('cartridge').add_argument('rom', type=Path)
    player = actions.add_parser('replay')
    player.add_argument('mesen')
    player.add_argument('rom', type=Path)
    args = parser.parse_args()
    try:
        if args.action == 'cartridge':
            print('iNES NROM SHA-256 ' + cartridge(args.rom))
        else:
            replay(args.mesen, args.rom)
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        parser.exit(1, str(error) + '\n')
