"""6502 program inspection and guarded edits for headered cartridges."""

from collections import deque
from dataclasses import asdict, dataclass
import re

from .project import ForgeError, fields
from .rom import inspect

# Rows are indexed by the high nybble of each opcode. A dash marks an
# undocumented opcode. Treat it as a raw byte and stop a static walk there.
TABLE = """
BRK.i ORA.ix - - - ORA.z ASL.z - PHP.i ORA.n ASL.c - - ORA.a ASL.a -
BPL.r ORA.iy - - - ORA.zx ASL.zx - CLC.i ORA.ay - - - ORA.ax ASL.ax -
JSR.a AND.ix - - BIT.z AND.z ROL.z - PLP.i AND.n ROL.c - BIT.a AND.a ROL.a -
BMI.r AND.iy - - - AND.zx ROL.zx - SEC.i AND.ay - - - AND.ax ROL.ax -
RTI.i EOR.ix - - - EOR.z LSR.z - PHA.i EOR.n LSR.c - JMP.a EOR.a LSR.a -
BVC.r EOR.iy - - - EOR.zx LSR.zx - CLI.i EOR.ay - - - EOR.ax LSR.ax -
RTS.i ADC.ix - - - ADC.z ROR.z - PLA.i ADC.n ROR.c - JMP.ind ADC.a ROR.a -
BVS.r ADC.iy - - - ADC.zx ROR.zx - SEI.i ADC.ay - - - ADC.ax ROR.ax -
- STA.ix - - STY.z STA.z STX.z - DEY.i - TXA.i - STY.a STA.a STX.a -
BCC.r STA.iy - - STY.zx STA.zx STX.zy - TYA.i STA.ay TXS.i - - STA.ax - -
LDY.n LDA.ix LDX.n - LDY.z LDA.z LDX.z - TAY.i LDA.n TAX.i - LDY.a LDA.a LDX.a -
BCS.r LDA.iy - - LDY.zx LDA.zx LDX.zy - CLV.i LDA.ay TSX.i - LDY.ax LDA.ax LDX.ay -
CPY.n CMP.ix - - CPY.z CMP.z DEC.z - INY.i CMP.n DEX.i - CPY.a CMP.a DEC.a -
BNE.r CMP.iy - - - CMP.zx DEC.zx - CLD.i CMP.ay - - - CMP.ax DEC.ax -
CPX.n SBC.ix - - CPX.z SBC.z INC.z - INX.i SBC.n NOP.i - CPX.a SBC.a INC.a -
BEQ.r SBC.iy - - - SBC.zx INC.zx - SED.i SBC.ay - - - SBC.ax INC.ax -
"""
OPCODES = tuple(token.split('.') if token != '-' else None for token in TABLE.split())
WIDTH = {'i': 1, 'c': 1, 'n': 2, 'r': 2, 'z': 2, 'zx': 2, 'zy': 2, 'ix': 2,
         'iy': 2, 'a': 3, 'ax': 3, 'ay': 3, 'ind': 3}
OPERAND = {'i': '', 'c': 'A', 'n': '#${:02X}', 'z': '${:02X}', 'zx': '${:02X},X',
           'zy': '${:02X},Y', 'ix': '(${:02X},X)', 'iy': '(${:02X}),Y', 'a': '${:04X}',
           'ax': '${:04X},X', 'ay': '${:04X},Y', 'ind': '(${:04X})'}
VECTORS = ('NMI', 'RESET', 'IRQ/BRK')
BANK_SIZE = 0x4000
REGISTERS = {0x2000: 'PPUCTRL', 0x2001: 'PPUMASK', 0x2002: 'PPUSTATUS', 0x2003: 'OAMADDR',
             0x2004: 'OAMDATA', 0x2005: 'PPUSCROLL', 0x2006: 'PPUADDR', 0x2007: 'PPUDATA',
             0x4014: 'OAMDMA', 0x4015: 'APUSTATUS', 0x4016: 'CONTROLLER 1',
             0x4017: 'CONTROLLER 2 / APU FRAME COUNTER'}


@dataclass(frozen=True)
class Instruction:
    prg_offset: int
    file_offset: int
    cpu_address: int | None
    bytes: str
    mnemonic: str
    operand: str
    target: int | None
    evidence: str
    note: str
    size: int


def layout(cart):
    if cart.mapper == 0 and cart.prg_bytes in (BANK_SIZE, 2 * BANK_SIZE):
        return 'NROM'
    if cart.mapper == 2 and cart.prg_bytes >= 2 * BANK_SIZE and cart.prg_bytes % BANK_SIZE == 0:
        return 'UxROM'
    if cart.mapper in (1, 4):
        return 'MMC1' if cart.mapper == 1 else 'MMC3'
    return 'File offsets'


def cpu_address(cart, offset):
    strategy = layout(cart)
    if strategy == 'NROM':
        return 0x8000 + offset
    if strategy == 'UxROM':
        base = 0xC000 if offset >= cart.prg_bytes - BANK_SIZE else 0x8000
        return base + offset % BANK_SIZE
    if strategy == 'MMC1' and offset >= cart.prg_bytes - BANK_SIZE:
        # The common fixed mode maps the last 16 KiB bank at $C000.
        return 0xC000 + offset % BANK_SIZE
    if strategy == 'MMC3' and offset >= cart.prg_bytes - 0x2000:
        return 0x10000 - cart.prg_bytes + offset
    return None


def vector_info(cart, payload):
    if layout(cart) == 'File offsets':
        return []
    result = []
    for index, name in enumerate(VECTORS):
        at = len(payload) - 6 + index * 2
        value = int.from_bytes(payload[at:at + 2], 'little')
        # Mapper 2 reset state is not assumed. Resolve the fixed bank only.
        offset = None
        if layout(cart) == 'NROM' and value >= 0x8000:
            offset = (value - 0x8000) % cart.prg_bytes
        elif layout(cart) == 'UxROM' and value >= 0xC000:
            offset = cart.prg_bytes - BANK_SIZE + value - 0xC000
        elif layout(cart) == 'MMC1' and value >= 0xC000:
            offset = cart.prg_bytes - BANK_SIZE + value - 0xC000
        elif layout(cart) == 'MMC3' and value >= 0xe000:
            offset = cart.prg_bytes - 0x10000 + value
        result.append({'name': name, 'cpu_address': value, 'prg_offset': offset})
    return result


def decode(payload, start, at, pc, evidence, available, raw=False):
    op = OPCODES[payload[at]]
    if raw or op is None or WIDTH[op[1]] > available:
        note = '' if raw else 'Undocumented opcode' if op is None else 'Instruction crosses the selected span'
        return Instruction(at, start + at, pc, payload[at:at+1].hex(' ').upper(), '.byte',
                           '$%02X' % payload[at], None, evidence, note, 1)
    mnemonic, mode = op
    size = WIDTH[mode]
    data = payload[at:at + size]
    value = int.from_bytes(data[1:], 'little')
    target = None
    note = ''
    if mode == 'r':
        displacement = int.from_bytes(data[1:], 'little', signed=True)
        target = (pc + 2 + displacement) & 0xFFFF if pc is not None else None
        operand = f'${target:04X}' if target is not None else f'{displacement:+d} from next instruction'
    else:
        operand = OPERAND[mode].format(value)
        if mnemonic in ('JMP', 'JSR') and mode == 'a':
            target = value
        if mnemonic == 'JMP' and mode == 'ind':
            note = 'Indirect target requires runtime evidence'
        elif mode == 'a' and value in REGISTERS:
            note = REGISTERS[value]
    return Instruction(at, start + at, pc, data.hex(' ').upper(), mnemonic, operand, target, evidence, note, size)


def prg_bytes(data, cart):
    return data[cart.prg_offset:cart.prg_offset + cart.prg_bytes]


def coverage(log, cart):
    if log is None:
        return None
    if len(log) not in (cart.prg_bytes, cart.prg_bytes + cart.chr_bytes):
        raise ForgeError('Expected a raw FCEUX CDL with exactly PRG bytes or PRG + CHR bytes for this cartridge.')
    return log[:cart.prg_bytes]


def disassemble(data, offset=0, count=42, origin=None, cdl=None, *, mapping=None):
    cart = inspect(data)
    if type(offset) is not int or not 0 <= offset < cart.prg_bytes:
        raise ForgeError('The start must be a valid PRG-relative offset.')
    if type(count) is not int or not 1 <= count <= 256:
        raise ForgeError('Request 1–256 disassembly rows.')
    if origin is not None and (type(origin) is not int or not 0 <= origin <= 0xFFFF):
        raise ForgeError('CPU origin must be between $0000 and $FFFF.')
    if mapping is not None and (origin is not None or not isinstance(mapping, (list, tuple))
            or len(mapping) != 4 or any(value is not None and (
                type(value) is not int or not 0 <= value <= cart.prg_bytes - 0x2000)
                for value in mapping)):
        raise ForgeError('Supply four mapped PRG offsets, or one CPU origin.')
    payload = prg_bytes(data, cart)
    log = coverage(cdl, cart)
    rows = []
    at = offset
    for _ in range(count):
        if at >= len(payload):
            break
        pc = cpu_address(cart, at) if origin is None else (origin + at - offset) & 0xFFFF
        available = len(payload) - at
        aliases = []
        if mapping is not None:
            aliases = [0x8000 + index * 0x2000 + at - physical
                       for index, physical in enumerate(mapping)
                       if physical is not None and physical <= at < physical + 0x2000]
            pc = aliases[0] if len(aliases) == 1 else None
            boundaries = [edge for physical in mapping if physical is not None
                          for edge in (physical, physical + 0x2000) if edge > at]
            available = min(available, min(boundaries, default=len(payload)) - at)
        if origin is None and layout(cart) == 'UxROM':
            available = min(available, BANK_SIZE - at % BANK_SIZE)
        if origin is None and layout(cart) == 'MMC3':
            available = min(available, 0x2000 - at % 0x2000)
        evidence, raw = 'Linear guess', False
        if log is not None:
            flag = log[at]
            code, datum = flag & 1, flag & 2
            evidence = 'Logged code + data' if code and datum else 'Logged code' if code else 'Logged data' if datum else 'Unlogged'
            raw = not code
        insn = decode(payload, cart.prg_offset, at, pc, evidence, available, raw)
        row = asdict(insn)
        if mapping is not None:
            row['cpu_aliases'] = aliases
        rows.append(row)
        at += insn.size
    return {'source_sha256': cart.sha256, 'mapper': cart.mapper, 'mapping': layout(cart),
            'vectors': vector_info(cart, payload), 'offset': offset, 'next_offset': at if at < len(payload) else None,
            'instructions': rows, 'cdl': log is not None}


def trace(data, count=512):
    cart = inspect(data)
    if layout(cart) != 'NROM':
        raise ForgeError('Vector tracing requires fixed NROM mapping. Use the linear view for this mapper.')
    if type(count) is not int or not 1 <= count <= 4096:
        raise ForgeError('Request 1–4096 traced instructions.')
    payload = prg_bytes(data, cart)
    vectors = vector_info(cart, payload)
    pending = deque(v['cpu_address'] for v in vectors)
    visited, rows, unresolved = set(), [], {}
    while pending and len(rows) < count:
        pc = pending.popleft()
        if pc in visited:
            continue
        visited.add(pc)
        if pc < 0x8000:
            unresolved[pc] = 'Address is outside mapped PRG-ROM'
            continue
        offset = (pc - 0x8000) % len(payload)
        insn = decode(payload, cart.prg_offset, offset, pc, 'Static path from vector', len(payload) - offset)
        rows.append(asdict(insn))
        if insn.mnemonic == '.byte' or (insn.mnemonic == 'JMP' and insn.target is None):
            unresolved[pc] = insn.note
            continue
        if insn.target is not None:
            pending.append(insn.target)
        if insn.mnemonic not in ('JMP', 'BRK', 'RTS', 'RTI'):
            pending.append((pc + insn.size) & 0xFFFF)
    return {'source_sha256': cart.sha256, 'mapper': cart.mapper, 'mapping': 'NROM',
            'vectors': vectors, 'instructions': sorted(rows, key=lambda row: row['cpu_address']),
            'unresolved': unresolved, 'truncated': any(pc not in visited for pc in pending)}


def hex_bytes(value):
    if not isinstance(value, str) or len(value) > 2048 or not re.fullmatch(r'[0-9a-fA-F\s]+', value):
        raise ForgeError('Expected hexadecimal bytes, such as A9 07.')
    result = bytes.fromhex(value)
    if not 1 <= len(result) <= 256:
        raise ForgeError('One edit must contain 1–256 bytes.')
    return result


def edit(data, plan):
    cart = inspect(data)
    fields(plan, 'source_sha256 edits', 'PRG plan')
    if plan['source_sha256'] != cart.sha256:
        raise ForgeError('PRG edit is for a different base ROM (SHA-256 mismatch).')
    if not isinstance(plan['edits'], list) or not 1 <= len(plan['edits']) <= 128:
        raise ForgeError('Submit 1–128 PRG edits.')
    updated = bytearray(data)
    touched = set()
    for change in plan['edits']:
        fields(change, 'offset before after', 'PRG edit')
        offset = change['offset']
        before, after = (hex_bytes(change[key]) for key in ('before', 'after'))
        if type(offset) is not int or offset < 0 or offset + len(before) > cart.prg_bytes:
            raise ForgeError('PRG edit is outside the program region.')
        if len(before) != len(after):
            raise ForgeError('PRG edits must preserve byte length.')
        interval = range(offset, offset + len(before))
        if touched.intersection(interval):
            raise ForgeError('PRG edits overlap.')
        touched.update(interval)
        start = cart.prg_offset + offset
        end = start + len(before)
        if data[start:end] != before:
            raise ForgeError(f'Original bytes differ at PRG offset ${offset:06X}.')
        updated[start:end] = after
    return bytes(updated)


TRANSFER_OPS = {'jsr': 0x20, 'jmp': 0x4c, 'jmp-indirect': 0x6c, 'rts': 0x60}


def transfer_tail(payload, offset, original, hook):
    if not isinstance(hook, str) or hook not in TRANSFER_OPS:
        raise ForgeError('Choose jsr, jmp, jmp-indirect, or rts for the reviewed hook.')
    data = payload[offset:offset + 3]
    if len(data) != 3 or data[0] != TRANSFER_OPS[hook]:
        raise ForgeError(f'The reviewed hook site no longer contains its expected {hook.upper()}.')
    operand = int.from_bytes(data[1:], 'little')
    if hook in ('jsr', 'jmp') and operand != original:
        raise ForgeError(f'The reviewed hook site no longer contains its expected {hook.upper()} target.')
    if hook == 'rts':
        if data[1:] not in (b'\xff\xff', b'\x00\x00'):
            raise ForgeError('An RTS hook requires two reviewed padding bytes immediately after the instruction.')
        return 'rts'
    if hook == 'jmp-indirect':
        return f'jmp (${operand:04x})'
    return f'jmp ${original:04x}'


def install_fixed_call(binary, *, window, source_sha256, site, original, cave, trampoline, cave_fill=255,
                       hook='jsr'):
    return install_transfer(binary, window=window, source_sha256=source_sha256, site=site,
                            original=original, cave=cave, trampoline=trampoline, cave_fill=cave_fill, hook=hook)


def install_transfer(binary, *, window, source_sha256, site, original, cave, trampoline, cave_fill=255,
                     hook='jsr', bank_offset=None, scene=None):
    """Preserve instruction operands and patch only reviewed PRG padding."""
    cart = inspect(binary)
    if source_sha256 != cart.sha256:
        raise ForgeError('The hook was reviewed for a different ROM revision.')
    if not (window <= site <= 0xfff7 and 0x8000 <= original <= 0xfff9
            and 1 <= len(trampoline) <= 256 and window <= cave <= 0xfffa - len(trampoline)
            and (site + 3 <= cave or cave + len(trampoline) <= site)
            and not (site <= original < site + 3 or cave <= original < cave + len(trampoline))):
        raise ForgeError('The reviewed call site, original call target and trampoline must be disjoint and outside the vectors.')
    if type(cave_fill) is not int or cave_fill not in (0, 255):
        raise ForgeError('Reviewed trampoline padding must be $00 or $FF.')
    start = cart.prg_bytes - (0x10000 - window) if bank_offset is None else bank_offset
    site_offset, cave_offset = (start + address - window for address in (site, cave))
    payload = prg_bytes(binary, cart)
    transfer_tail(payload, site_offset, original, hook)
    opcode = TRANSFER_OPS['jsr' if hook == 'jsr' else 'jmp']
    edits = [{'offset': site_offset, 'before': payload[site_offset:site_offset + 3].hex(),
              'after': (bytes([opcode]) + cave.to_bytes(2, 'little')).hex()}]

    def place(offset, code):
        before = payload[offset:offset + len(code)]
        if before != bytes((cave_fill,)) * len(code):
            raise ForgeError('The reviewed trampoline or scene space is occupied.')
        for relative in range(0, len(code), 256):
            edits.append({'offset': offset + relative, 'before': before[relative:relative + 256].hex(),
                          'after': code[relative:relative + 256].hex()})

    place(cave_offset, trampoline)
    if scene is not None:
        address, code = scene
        if not (window <= address <= 0xfffa - len(code) and len(code)
                and not address <= original < address + len(code)):
            raise ForgeError('The in-bank scene must fit inside the reviewed PRG window.')
        place(start + address - window, code)
    return edit(binary, {'source_sha256': source_sha256, 'edits': edits})
