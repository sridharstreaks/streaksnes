"""Two-pass assembler for the official NMOS 6502 instruction set."""

import re
from dataclasses import dataclass

from . import prg

OPCODES = {}
for opcode, entry in enumerate(prg.OPCODES):
    if entry is not None:
        mnemonic, mode = entry
        OPCODES.setdefault(mnemonic.lower(), {})[mode] = opcode


@dataclass(frozen=True)
class Assembly:
    code: bytes
    symbols: dict


def assemble(source, origin=0x8000, *, prefer_zero_page=True):
    if type(origin) is not int or not 0 <= origin <= 0xffff:
        raise ValueError('Assembly origin must be a 16-bit address.')
    symbols, entries = {}, []
    pc = origin
    for number, line in enumerate(source.splitlines(), 1):
        line = line.partition(';')[0].strip().lower()
        if not line:
            continue
        if line.endswith(':') or '=' in line:
            name, _, value = line.rstrip(':').partition('=')
            name = name.strip()
            if name in symbols:
                raise ValueError(f'Line {number}: duplicate symbol {name}')
            symbols[name] = resolve(value.strip(), symbols) if value else pc
            continue
        fields = line.split(maxsplit=1)
        op = fields[0]
        operand = ''.join(''.join(fields[1:]).split())
        if op == '.db':
            op = '.byte'
        if op in ('.org', '.res'):
            value, separator, fill = operand.partition(',')
            try:
                size = resolve(value, symbols) - pc if op == '.org' else resolve(value, symbols)
                fill_byte = resolve(fill, symbols) if separator else 0
            except (KeyError, ValueError) as error:
                raise ValueError(f'Line {number}: {op} needs known layout values') from error
            if not 0 <= fill_byte <= 255 or size < 0 or pc + size > 0x10000:
                raise ValueError(f'Line {number}: invalid {op} range or fill byte')
            entries.append((number, pc, op, fill_byte, '', size))
        elif op in ('.byte', '.word'):
            size = (1 if op == '.byte' else 2) * len(operand.split(','))
            entries.append((number, pc, op, operand, '', size))
        else:
            mode, operand = addressing(op, operand, symbols, prefer_zero_page)
            if mode not in OPCODES.get(op, {}):
                raise ValueError(f'Line {number}: unsupported instruction {line}')
            size = prg.WIDTH[mode]
            entries.append((number, pc, op, operand, mode, size))
        pc += size
        if pc > 0x10000:
            raise ValueError(f'Line {number}: assembly exceeds the CPU address space')

    code = bytearray()
    for number, address, op, operand, mode, size in entries:
        try:
            if op in ('.org', '.res'):
                code.extend(bytes((operand,)) * size)
                continue
            if op in ('.byte', '.word'):
                for item in operand.split(','):
                    code.extend(resolve(item, symbols).to_bytes(1 if op == '.byte' else 2, 'little'))
                continue
            code.append(OPCODES[op][mode])
            if size > 1:
                value = resolve(operand, symbols)
                if mode == 'r':
                    if not 0 <= value <= 0xffff:
                        raise ValueError('branch target must be a 16-bit address')
                    displacement = (value - address - 2 + 0x8000) % 0x10000 - 0x8000
                    value = displacement.to_bytes(1, 'little', signed=True)[0]
                code.extend(value.to_bytes(size - 1, 'little'))
        except (ValueError, KeyError, OverflowError) as error:
            raise ValueError(f'Assembly line {number} at ${address:04X}: {op} {operand} ({error})') from error
    return Assembly(bytes(code), symbols)


def addressing(op, operand, symbols, prefer_zero_page):
    modes = OPCODES.get(op, {})
    if not operand or (operand == 'a' and 'c' in modes):
        return ('c' if 'c' in modes else 'i'), operand
    if 'r' in modes:
        return 'r', operand
    if operand.startswith('#'):
        return 'n', operand[1:]
    for suffix, mode in ((',x)', 'ix'), ('),y', 'iy'), (')', 'ind')):
        if operand.startswith('(') and operand.endswith(suffix):
            return mode, operand[1:-len(suffix)]

    force = operand[:2]
    if force in ('a:', 'z:'):
        operand = operand[2:]
    index = operand[-1] if operand.endswith((',x', ',y')) else ''
    if index:
        operand = operand[:-2]
    short, long = 'z' + index, 'a' + index
    if force in ('a:', 'z:'):
        return force[0] + index, operand
    if long not in modes:
        return short, operand
    # A forward label takes the stable absolute form. z: explicitly selects
    # zero page for a forward reference and remains range-checked in pass two.
    if short in modes and prefer_zero_page:
        try:
            value = resolve(operand, symbols)
        except KeyError:
            pass
        else:
            if 0 <= value <= 255:
                return short, operand
    return long, operand


TOKEN = re.compile(r'\$[0-9a-f]+|[0-9]+|[a-z_][a-z_0-9]*|[()+<>-]')


def resolve(expression, symbols):
    expression = ''.join(expression.split())
    values = TOKEN.findall(expression)
    if not values or ''.join(values) != expression:
        raise ValueError(f'invalid expression {expression!r}')
    at = 0

    def term():
        nonlocal at
        if at == len(values):
            raise ValueError(f'incomplete expression {expression!r}')
        value = values[at]
        at += 1
        if value == '(':
            result = sum_expression()
            if at == len(values) or values[at] != ')':
                raise ValueError(f'unclosed group in {expression!r}')
            at += 1
            return result
        if value.startswith('$'):
            return int(value[1:], 16)
        if value.isdecimal():
            return int(value)
        if value[0].isalpha() or value[0] == '_':
            return symbols[value]
        if value in ('<', '>'):
            result = sum_expression()
            return result & 255 if value == '<' else result >> 8
        raise ValueError(f'unexpected token {value!r} in {expression!r}')

    def sum_expression():
        nonlocal at
        result = term()
        while at < len(values) and values[at] in ('+', '-'):
            sign = values[at]
            at += 1
            result += (1 if sign == '+' else -1) * term()
        return result

    result = sum_expression()
    if at != len(values):
        raise ValueError(f'invalid expression {expression!r}')
    return result
