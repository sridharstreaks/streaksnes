"""Find observed room-transition calls and report candidate host resources."""

from itertools import groupby

from . import mesen, prg, rom, terrain, uxrom
from .project import ForgeError

SCRIPT = mesen.SCRIPT.with_name('mesen-host.lua')
LIMIT = 2048
PRG_WINDOWS = (0x8000, 0xa000, 0xc000, 0xe000)


def scan(binary, trace, program=None, *, first_frame=1, last_frame=None, watches=(), site=None):
    cart = rom.inspect(binary)
    window = terrain.replay_window(cart, trace, first_frame, last_frame)
    if (not isinstance(watches, (list, tuple)) or len(watches) > 8
            or any(type(address) is not int or not 0 <= address <= 0x7ff for address in watches)
            or len(set(watches)) != len(watches)):
        raise ForgeError('Use up to eight distinct internal RAM addresses for stage-change watches.')
    if site is not None and (type(site) is not int or not 0x8000 <= site <= 0xfffc):
        raise ForgeError('Enter a 16-bit PRG call address.')
    config = '\n'.join((f'local firstFrame, lastFrame, limit, mapper = {window.first}, {window.last}, {LIMIT}, {cart.mapper}',
                        f'local siteFilter = {site if site is not None else -1}',
                        'local inputs = ' + mesen.lua_inputs(window.inputs),
                        'local watches = {' + ','.join(map(str, watches)) + '}'))
    output = mesen.run_script(binary, config + '\n' + SCRIPT.read_text(encoding='utf-8'), program)
    payload = prg.prg_bytes(binary, cart)
    calls, ram, changes, mappings, transfers, capped = parse_output(output, cart, payload, window, watches)
    calls.sort(key=lambda call: (
        not call['stable_resume_state'], -bool(call['peak_watched_changes']), -call['peak_ppu_data_writes'],
        -call['fixed_window'], call['observed_returns'], call['prg_offset'],
    ))
    try:
        selectors = uxrom.bank_select_addresses(binary, cart)
    except ForgeError:
        selectors = {}
    return {
        'version': 1, 'status': 'review-required', 'rom_sha256': cart.sha256, 'mapper': cart.mapper,
        'first_frame': window.first, 'last_frame': window.last, 'capture_capped': capped,
        'observed_prg_windows': list(mappings.values()), 'watched_ram_changes': changes,
        'ram_bytes_observed': sum(mode != '0' for mode in ram),
        'unobserved_ram_ranges': untouched_ranges(ram),
        'matching_uxrom_selector_bytes': selectors, 'candidates': calls[:32],
        'observed_transfers': sorted(transfers, key=lambda row: (row['first_frame'], row['prg_offset'])),
    }


def untouched_ranges(ram):
    # Skip the CPU stack and split at page boundaries. These ranges are
    # observations from the replay window and must still be reviewed.
    ranges = []
    for page in (0, 2, 3, 4, 5, 6, 7):
        base = page * 256
        start = base
        for mode, values in groupby(ram[base:base + 256]):
            size = sum(1 for _ in values)
            if mode == '0' and size >= 16:
                ranges.append({'address': start, 'length': size})
            start += size
    return ranges


def parse_output(output, cart, payload, window, watches):
    calls, changes, mappings, states, transfers = {}, {}, {}, {}, {}
    ram, capped, frames = None, None, []
    expected = sorted(set(range(window.first, window.last + 1, 8)) | {window.last})
    try:
        for line in output.splitlines():
            if not line.startswith('HOST '):
                continue
            _, event, *values = line.split()
            if capped is not None:
                raise ValueError()
            if event == 'ram' and ram is None:
                ram, = values
                if len(ram) != 0x800 or set(ram) - set('0123'):
                    raise ValueError()
                continue
            values = list(map(int, values))
            if event == 'windows':
                frame, *offsets = values
                if (len(frames) >= len(expected) or frame != expected[len(frames)] or len(offsets) != 4
                        or any(offset != -1 and not 0 <= offset < cart.prg_bytes for offset in offsets)):
                    raise ValueError()
                frames.append(frame)
                key = tuple(offsets)
                mapping = mappings.setdefault(key, {'first_sample': frame, 'last_sample': frame,
                    'sample_count': 0, 'windows': [
                        {'cpu_address': address, 'prg_offset': offset if offset >= 0 else None,
                         'file_offset': cart.prg_offset + offset if offset >= 0 else None}
                        for address, offset in zip(PRG_WINDOWS, offsets)
                    ]})
                mapping['last_sample'] = frame
                mapping['sample_count'] += 1
            elif event == 'change':
                address, count = values
                if address not in watches or address in changes or count < 1:
                    raise ValueError()
                changes[address] = count
            elif event == 'state':
                pc, at, *state, first, last, hits = values
                if not (window.first <= first <= last <= window.last and hits > 0):
                    raise ValueError()
                if not (0x8000 <= pc <= 0xfffc and 0 <= at <= cart.prg_bytes - 3 and payload[at] in prg.TRANSFER_OPS.values()):
                    raise ValueError()
                row = mapper_state(state, cart)
                row.update(first_frame=first, last_frame=last, observed_calls=hits)
                group = states.setdefault((pc, at), {})
                key = tuple(state)
                if key in group:
                    raise ValueError()
                group[key] = row
            elif event == 'transfer':
                opcode, pc, at, target, dest, frame = values
                if (opcode not in (0x4c, 0x6c, 0x60) or not 0x8000 <= pc <= 0xffff
                        or not 0 <= at < cart.prg_bytes or payload[at] != opcode
                        or not 0x8000 <= target <= 0xffff or not 0 <= dest < cart.prg_bytes
                        or not window.first <= frame <= window.last):
                    raise ValueError()
                if opcode == 0x4c and prg.decode(payload, cart.prg_offset, at, pc, 'Observed', len(payload) - at).target != target:
                    raise ValueError()
                key = tuple(values[:5])
                if key in transfers or len(transfers) >= LIMIT:
                    raise ValueError()
                transfers[key] = {'kind': {0x4c: 'JMP', 0x6c: 'JMP indirect', 0x60: 'RTS'}[opcode],
                                  'cpu_address': pc, 'prg_offset': at, 'target_cpu_address': target,
                                  'target_prg_offset': dest, 'first_frame': frame}
            elif event == 'call':
                candidate = observed_call(values, cart, payload, window)
                key = tuple(values[:4])
                if key in calls or len(calls) >= LIMIT:
                    raise ValueError()
                calls[key] = candidate
            elif event == 'complete':
                frame, flag = values
                if frame != window.last or flag not in (0, 1):
                    raise ValueError()
                capped = bool(flag)
            else:
                raise ValueError()
    except ValueError as error:
        raise ForgeError('Mesen returned a malformed host analysis report.') from error
    if ram is None or capped is None or frames != expected:
        raise ForgeError('Mesen did not finish host analysis. Use Mesen 2 with Lua debugger support.')
    for row in (*calls.values(), *transfers.values()):
        at = row['cpu_address'], row['prg_offset']
        attach_state(row, list(states.get(at, {}).values()), cart, capped)
    return list(calls.values()), ram, changes, mappings, list(transfers.values()), capped


def attach_state(row, observed, cart, capped):
    row['entry_states'] = observed
    signature = {(state['resume_bank'], state['mmc1_mode'], state['mmc1_shift_count'],
                  state['prg_ram_disabled'], state['mmc3_bank_select']) for state in observed}
    row['stable_resume_state'] = len(signature) == 1 and observed[0]['resume_bank'] is not None and not capped
    if cart.mapper == 1 and any(state['mmc1_shift_count'] != 0 for state in observed):
        row['stable_resume_state'] = False
        row['resume_blocker'] = 'MMC1 serial latch is in progress or unavailable.'
    if cart.mapper == 4 and any(state['mmc3_bank_select'] is None for state in observed):
        row['stable_resume_state'] = False
        row['resume_blocker'] = 'MMC3 bank-select state is unavailable.'
    pc, offset = row['cpu_address'], row['prg_offset']
    window = {1: 0xc000, 2: 0xc000, 4: 0xe000}.get(cart.mapper)
    fixed = window is not None and pc >= window and offset == cart.prg_bytes - 0x10000 + pc
    if cart.mapper == 1:
        fixed = fixed and bool(observed) and all(state['mmc1_mode'] == 3
            and state['prg_offsets'][2] == cart.prg_bytes - 0x4000 for state in observed)
    row['fixed_window'] = bool(fixed or cart.mapper == 3 and offset == pc - 0x8000
                               or cart.mapper == 0 and prg.layout(cart) == 'NROM')
    row['in_bank_window'] = cart.mapper in (3, 7) and bool(observed) and all(
        state['resume_bank'] is not None and offset == state['resume_bank'] * 0x8000 + pc - 0x8000
        for state in observed)


def mapper_state(values, cart):
    lower, middle, upper, end, mode, shift, wram, select = values
    windows = [lower, middle, upper, end]
    if (any(offset != -1 and not 0 <= offset < cart.prg_bytes for offset in windows)
            or not -1 <= mode <= 3 or not -1 <= shift <= 4 or wram not in (-1, 0, 1)
            or not -1 <= select <= 255):
        raise ValueError()
    offset, size = {1: (lower, 0x4000), 2: (lower, 0x4000), 3: (lower, 0x8000), 4: (middle, 0x2000), 7: (lower, 0x8000)}.get(cart.mapper, (-1, 1))
    return {'prg_offsets': [None if offset == -1 else offset for offset in windows],
            'resume_bank': offset // size if offset >= 0 and offset % size == 0 else None,
            'mmc1_mode': None if mode < 0 else mode, 'mmc1_shift_count': None if shift < 0 else shift,
            'prg_ram_disabled': None if wram < 0 else bool(wram),
            'mmc3_bank_select': None if select < 0 else select}


def observed_call(values, cart, payload, window):
    pc, offset, target, dest, first, last, returns, ppu, ram = values
    if (not 0x8000 <= pc <= 0xfffc or not 0x8000 <= target <= 0xffff or not 0 <= offset <= cart.prg_bytes - 3
            or not 0 <= dest < cart.prg_bytes or not window.first <= first <= last <= window.last
            or returns < 1 or min(ppu, ram) < 0):
        raise ValueError()
    call = prg.decode(payload, cart.prg_offset, offset, pc, 'Observed JSR/RTS', 3)
    if call.mnemonic != 'JSR' or call.target != target:
        raise ValueError()
    return {'cpu_address': pc, 'prg_offset': offset, 'file_offset': cart.prg_offset + offset,
            'target_cpu_address': target, 'target_prg_offset': dest, 'expected_bytes': call.bytes,
            'first_call_frame': first, 'last_return_frame': last,
            'observed_returns': returns, 'peak_ppu_data_writes': ppu, 'peak_watched_changes': ram}
