"""Read-only runtime evidence from Mesen's official Lua test runner."""

import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from . import rom
from .project import ForgeError
from .resources import ROOT

SCRIPT = ROOT / 'tools' / 'mesen-trace.lua'


class TraceFailure(ForgeError):
    """The emulator started but did not finish the trace."""


def executable():
    configured = os.environ.get('STREAKSNES_MESEN')
    return shutil.which(configured) if configured else shutil.which('Mesen') or shutil.which('mesen')


def specification(spec):
    if not isinstance(spec, dict) or set(spec) - {
        'frames', 'first_frame', 'sample_every', 'watches', 'inputs', 'prg_reads', 'ram_writes'
    }:
        raise ForgeError('Mesen tracing accepts frames, first_frame, sample_every, watches, inputs, '
                         'prg_reads and ram_writes.')
    last = spec.get('frames', 300)
    first = spec.get('first_frame', 1)
    every = spec.get('sample_every', 60)
    if (not all(type(n) is int for n in (first, last, every))
            or not 1 <= first <= last <= 36000 or not 1 <= every <= 36000
            or (last - first) // every > 2000):
        raise ForgeError('Use a trace window within frames 1–36,000 and at most 2,002 samples.')
    watches = spec.get('watches', [])
    if (not isinstance(watches, list) or len(watches) > 32
            or any(type(n) is not int or not 0 <= n <= 0x7ff for n in watches)
            or len(set(watches)) != len(watches)):
        raise ForgeError('Use up to 32 distinct internal CPU RAM addresses ($0000–$07FF).')
    inputs = spec.get('inputs', [])
    if not isinstance(inputs, list) or len(inputs) > 36000:
        raise ForgeError('Mesen controller inputs must be [frame, button mask] pairs.')
    previous = -1
    for event in inputs:
        if (not isinstance(event, list) or len(event) != 2 or not all(type(n) is int for n in event)
                or not previous < event[0] < last or not 0 <= event[1] <= 255):
            raise ForgeError('Use increasing controller frames starting at 0, with masks from 0 to 255.')
        previous = event[0]
    return first, last, every, watches, inputs


def read_window(spec, prg_bytes):
    if 'prg_reads' not in spec:
        return None
    options = spec['prg_reads']
    if not isinstance(options, dict) or set(options) - {'offset', 'length', 'limit'}:
        raise ForgeError('PRG read capture accepts offset, length and limit.')
    start, length, limit = options.get('offset'), options.get('length'), options.get('limit', 256)
    if (not all(type(n) is int for n in (start, length, limit))
            or not 0 <= start < start + length <= prg_bytes or not 1 <= limit <= 4096):
        raise ForgeError('Choose a PRG span within the cartridge and a capture limit from 1 to 4,096.')
    return start, length, limit


def write_window(spec):
    if 'ram_writes' not in spec:
        return None
    options = spec['ram_writes']
    if not isinstance(options, dict) or set(options) - {'addresses', 'limit', 'reads', 'lookback_frames'}:
        raise ForgeError('RAM write capture accepts addresses, limit, reads and lookback_frames.')
    addresses = options.get('addresses')
    if (not isinstance(addresses, list) or not 1 <= len(addresses) <= 32
            or any(type(address) is not int or not 0 <= address <= 0x7ff for address in addresses)
            or len(set(addresses)) != len(addresses)):
        raise ForgeError('Choose 1–32 distinct RAM write addresses ($0000–$07FF).')
    limit, reads, lookback = options.get('limit', 32), options.get('reads', 12), options.get('lookback_frames', 2)
    if (not all(type(n) is int for n in (limit, reads, lookback))
            or not 1 <= limit <= 128 or not 0 <= reads <= 128 or not 0 <= lookback <= 8):
        raise ForgeError('Choose 1–128 RAM writes, 0–128 preceding PRG reads and a lookback of 0–8 frames.')
    return addresses, limit, reads, lookback


def read_event(numbers, cart):
    frame, offset, address, value, pc, pc_offset = numbers
    if (not 1 <= frame <= 36000 or not 0 <= offset < cart.prg_bytes
            or not 0x8000 <= address <= 0xffff or not 0 <= value <= 255
            or not 0 <= pc <= 0xffff or not -1 <= pc_offset < cart.prg_bytes):
        raise ValueError()
    return {'frame': frame, 'prg_offset': offset, 'file_offset': cart.prg_offset + offset,
            'cpu_address': address, 'value': value, 'cpu_pc': pc,
            'pc_prg_offset': None if pc_offset == -1 else pc_offset}


def parse_output(output, cart, first, last, every, watches, capture=None, write_capture=None):
    samples, spans = [], []
    events = []
    count = None
    writes, write_count, remaining_context = [], None, 0
    completed = None
    previous_end = 0
    for line in output.splitlines():
        if not line.startswith('SNT '):
            continue
        try:
            _, kind, *columns = line.split()
            numbers = [int(n) for n in columns]
            if remaining_context and kind != 'context_read':
                raise ValueError()
            if kind == 'sample' and len(numbers) == len(watches) + 1:
                frame, *values = numbers
                if any(not 0 <= byte <= 255 for byte in values):
                    raise ValueError()
                samples.append({'frame': frame, 'values': values})
            elif kind == 'prg' and len(numbers) == 3:
                offset, length, bits = numbers
                if not (previous_end <= offset < offset + length <= cart.prg_bytes and bits in (1, 2, 3)):
                    raise ValueError()
                previous_end = offset + length
                spans.append({'prg_offset': offset, 'file_offset': cart.prg_offset + offset, 'length': length,
                              'read': bool(bits & 1), 'executed': bool(bits & 2)})
            elif kind == 'complete' and len(numbers) == 1 and completed is None:
                completed = numbers[0]
            elif kind == 'read' and capture is not None and len(numbers) == 6:
                event = read_event(numbers, cart)
                frame, offset = event['frame'], event['prg_offset']
                start, length, limit = capture
                if (len(events) >= limit or not first <= frame <= last
                        or (events and frame < events[-1]['frame']) or not start <= offset < start + length):
                    raise ValueError()
                events.append(event)
            elif kind == 'read_count' and capture is not None and len(numbers) == 1 and count is None:
                count = numbers[0]
            elif kind == 'write' and write_capture is not None and len(numbers) == 7:
                frame, address, old, value, pc, pc_offset, context_count = numbers
                addresses, limit, size, _ = write_capture
                if (len(writes) >= limit or not first <= frame <= last
                        or (writes and frame < writes[-1]['frame']) or address not in addresses
                        or not 0 <= old <= 255 or not 0 <= value <= 255 or old == value
                        or not 0 <= pc <= 0xffff or not -1 <= pc_offset < cart.prg_bytes
                        or not 0 <= context_count <= size):
                    raise ValueError()
                writes.append({'frame': frame, 'cpu_address': address, 'old_value': old, 'value': value,
                               'cpu_pc': pc, 'pc_prg_offset': None if pc_offset == -1 else pc_offset,
                               'preceding_reads': []})
                remaining_context = context_count
            elif kind == 'context_read' and remaining_context and len(numbers) == 6:
                event = read_event(numbers, cart)
                write_frame = writes[-1]['frame']
                context = writes[-1]['preceding_reads']
                if (not write_frame - write_capture[3] <= event['frame'] <= write_frame
                        or (context and event['frame'] < context[-1]['frame'])):
                    raise ValueError()
                context.append(event)
                remaining_context -= 1
            elif kind == 'write_count' and write_capture is not None and len(numbers) == 1 and write_count is None:
                write_count = numbers[0]
            else:
                raise ValueError()
        except ValueError as error:
            raise ForgeError('Mesen returned a malformed trace record.') from error
    expected = sorted(set(range(first, last + 1, every)) | {last})
    if completed != cart.prg_bytes or [sample['frame'] for sample in samples] != expected:
        raise ForgeError('Mesen did not return the complete trace. Use a Mesen 2 release with Lua test runner support.')
    report = {'version': 1, 'engine': 'Mesen', 'rom_sha256': cart.sha256, 'mapper': cart.mapper,
              'first_frame': first, 'frames': last, 'watches': watches, 'samples': samples, 'prg_access': spans}
    if capture is not None:
        start, length, limit = capture
        if count is None or count < 0 or len(events) != min(count, limit):
            raise ForgeError('Mesen did not return the complete PRG read capture.')
        report['prg_reads'] = {'offset': start, 'length': length, 'total': count,
                               'truncated': count > limit, 'events': events}
    if write_capture is not None:
        addresses, limit, size, lookback = write_capture
        if remaining_context or write_count is None or write_count < 0 or len(writes) != min(write_count, limit):
            raise ForgeError('Mesen did not return the complete RAM write capture.')
        report['ram_writes'] = {'addresses': addresses, 'reads': size, 'lookback_frames': lookback,
                                'total': write_count, 'truncated': write_count > limit, 'events': writes}
    return report


def trace(binary, spec, program=None):
    cart = rom.inspect(binary)
    first, last, every, watches, inputs = specification(spec)
    capture = read_window(spec, cart.prg_bytes)
    write_capture = write_window(spec)
    config_lines = [
        f'local firstFrame, lastFrame, sampleEvery = {first}, {last}, {every}',
        'local watches = {' + ','.join(map(str, watches)) + '}',
        'local inputs = ' + lua_inputs(inputs),
        'local capture = ' + ('{%d,%d,%d}' % capture if capture is not None else 'nil'),
    ]
    if write_capture is None:
        config_lines.append('local writeCapture = nil')
    else:
        addresses, limit, size, lookback = write_capture
        address_list = ','.join(map(str, addresses))
        config_lines.append(f'local writeCapture = {{ {{{address_list}}}, {limit}, {size}, {lookback} }}')
    output = run_script(binary, '\n'.join(config_lines) + '\n' + SCRIPT.read_text(encoding='utf-8'), program)
    return parse_output(output, cart, first, last, every, watches, capture, write_capture)



def cdl_span(binary, frames, inputs, offset, length, program=None):
    cart = rom.inspect(binary)
    _, last, _, _, events = specification({'frames': frames, 'inputs': inputs, 'sample_every': frames})
    if (type(offset) is not int or type(length) is not int or not 1 <= length <= 256
            or not 0 <= offset <= cart.prg_bytes - length):
        raise ForgeError('Choose a code/data span of 1–256 physical PRG bytes.')
    script = SCRIPT.with_name('mesen-cdl-at.lua').read_text(encoding='utf-8')
    config = (f'local lastFrame, firstOffset, length = {last}, {offset}, {length}\n'
              f'local inputs = {lua_inputs(events)}\n')
    output = run_script(binary, config + script, program)
    records = [line[4:] for line in output.splitlines() if line.startswith('CDL ')]
    if len(records) != 1 or not re.fullmatch(f'[0-9a-f]{{{length * 2}}}', records[0]):
        raise ForgeError('Mesen did not return the requested code/data flags.')
    return bytes.fromhex(records[0])

def lua_inputs(inputs):
    return '{' + ','.join('{%d,%d}' % tuple(event) for event in inputs) + '}'


def run_script(binary, source, program=None):
    mesen = shutil.which(str(program)) if program is not None else executable()
    if not mesen:
        raise ForgeError('Install Mesen 2 and set STREAKSNES_MESEN to its executable, or put Mesen on PATH.')
    mesen = Path(mesen).resolve()

    with tempfile.TemporaryDirectory(prefix='streaksnes-mesen-') as directory:
        folder = Path(directory)
        settings = folder / 'Mesen2'
        env = os.environ.copy()
        if sys.platform.startswith('linux'):
            env.update(XDG_CONFIG_HOME=directory, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
            env.setdefault('DOTNET_SYSTEM_GLOBALIZATION_INVARIANT', '1')
        if not sys.platform.startswith('linux') or mesen.with_name('settings.json').is_file():
            settings = folder
            isolated = folder / mesen.name
            shutil.copy2(mesen, isolated)
            mesen = isolated
        settings.mkdir(exist_ok=True)
        (settings / 'settings.json').write_text('{"Nes":{"Port1":{"Type":"NesController"}}}', encoding='utf-8')
        cartridge = folder / 'game.nes'
        script = folder / 'trace.lua'
        cartridge.write_bytes(binary)
        script.write_text(source, encoding='utf-8')
        command = [str(mesen), '--testrunner', '--enableStdout', '--timeout=35',
                   str(cartridge), str(script)]
        try:
            result = subprocess.run(command, cwd=folder, env=env, capture_output=True, text=True,
                                    errors='replace', timeout=45, check=False)
        except subprocess.TimeoutExpired as error:
            raise TraceFailure('Mesen did not finish the trace within 45 seconds.') from error
        except OSError as error:
            raise ForgeError(f'Could not start Mesen. {error}') from error
    if result.returncode:
        message = next((line for line in result.stderr.splitlines() if line.strip()), '')
        raise TraceFailure(f'Mesen trace failed (exit {result.returncode}). {message}'.strip())
    return result.stdout
