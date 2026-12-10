"""Cover every documented opcode and ambiguous zero-page addressing."""

import json
import unittest

from forge import asm, build, prg, rom
from forge.project import ForgeError, validate
from forge.resources import ROOT


class AssemblerTest(unittest.TestCase):
    def test_all_official_opcodes(self):
        count = 0
        for opcode, entry in enumerate(prg.OPCODES):
            if entry is None:
                continue
            op, mode = entry
            argument = ('\x34\x12' if prg.WIDTH[mode] == 3 else '\x34').encode('latin-1')
            if mode == 'r':
                self.assertEqual(asm.assemble(f'{op} $8036').code, bytes((opcode, 0x34)))
            else:
                operand = prg.OPERAND[mode].format(int.from_bytes(argument, 'little'))
                expected = bytes([opcode]) + argument[:prg.WIDTH[mode] - 1]
                self.assertEqual(asm.assemble(f'{op} {operand}').code, expected)
            count += 1
        self.assertEqual(count, 151)

    def test_explicit_and_automatic_zero_page(self):
        source = 'scratch = $30\nsta scratch\nsta a:scratch\nlda z:next\nnext:\nnop'
        self.assertEqual(asm.assemble(source, origin=0x10).code, bytes.fromhex('85308d3000a517ea'))
        with self.assertRaisesRegex(ValueError, 'Assembly line'):
            asm.assemble('lda z:next\nnext:\nnop')

    def test_branch_can_wrap_from_end_of_address_space(self):
        self.assertEqual(asm.assemble('bne 0', origin=0xfffe).code, bytes.fromhex('d000'))
        with self.assertRaisesRegex(ValueError, 'Assembly line'):
            asm.assemble('bmi $9000')

    def test_example_project_reopens_byte_for_byte(self):
        project = json.loads((ROOT / 'examples/signal-below.json').read_text(encoding='utf-8'))
        original = build.compile_project(project)
        self.assertEqual(build.reopen(original), project)
        self.assertEqual(build.compile_project(build.reopen(original)), original)

    def test_project_capacity_builds_and_reopens(self):
        rooms = []
        for index in range(64):
            rows = ['#' * 12] + ['#' + '.' * 10 + '#'] * 8 + ['#' * 12]
            rows[1] = '#S' + '.' * 9 + '#'
            rows[4] = '#' + '.' * 4 + '*' + '.' * 5 + '#'
            rows[8] = '#' + '.' * 9 + 'D#'
            rooms.append({'name': f'ROOM {index + 1:02d}', 'theme': 'tidal', 'map': rows})
        project = {'version': 1, 'title': 'CAPACITY TEST', 'rooms': rooms}
        self.assertEqual(build.reopen(build.compile_project(project)), project)

    def test_wide_project_builds_and_reopens(self):
        width = 24
        rows = ['#' * width] + ['#' + '.' * (width - 2) + '#'] * 8 + ['#' * width]
        rows[1] = '#S' + '.' * (width - 3) + '#'
        rows[4] = '#' + '.' * 10 + '*' + '.' * (width - 13) + '#'
        rows[8] = '#' + '.' * (width - 3) + 'D#'
        project = {'version': 1, 'room_width': width, 'title': 'WIDE',
                   'rooms': [{'name': 'WIDE HALL', 'theme': 'tidal', 'map': rows}]}
        binary = build.compile_project(project)
        self.assertEqual(build.reopen(binary), project)
        with self.assertRaisesRegex(ForgeError, 'Room width'):
            build.compile_project({**project, 'room_width': 11})
        with self.assertRaisesRegex(ForgeError, 'Room width'):
            build.compile_project({**project, 'room_width': 25})
        with self.assertRaisesRegex(ForgeError, '16 cells'):
            build.compile_project({**project, 'room_width': 16})

    def test_room_enemy_limit(self):
        project = json.loads((ROOT / 'examples/signal-below.json').read_text(encoding='utf-8'))
        room = json.loads(json.dumps(project['rooms'][0]))
        room['map'][1] = '#S' + 'E' * 9 + '#'
        with self.assertRaisesRegex(ForgeError, 'at most 8 enemies'):
            validate({**project, 'rooms': [room]})

    def test_tall_project_builds_and_reopens(self):
        height = 20
        rows = ['#' * 12] + ['#' + '.' * 10 + '#'] * (height - 2) + ['#' * 12]
        rows[1] = '#S' + '.' * 9 + '#'
        rows[height // 2] = '#' + '.' * 4 + '*' + '.' * 5 + '#'
        rows[height - 2] = '#' + '.' * 9 + 'D#'
        project = {'version': 1, 'room_height': height, 'title': 'TALL',
                   'rooms': [{'name': 'TALL HALL', 'theme': 'lunar', 'map': rows}]}
        self.assertEqual(build.reopen(build.compile_project(project)), project)
        with self.assertRaisesRegex(ForgeError, 'one axis'):
            validate({**project, 'room_width': 20, 'room_height': 12})
        with self.assertRaisesRegex(ForgeError, '255 cells'):
            validate({**project, 'room_width': 24, 'room_height': 11})
        with self.assertRaisesRegex(ForgeError, 'Room height'):
            validate({**project, 'room_height': 9})

    def test_project_tile_overrides_change_chr(self):
        project = json.loads((ROOT / 'examples/signal-below.json').read_text(encoding='utf-8'))
        pixels = [[(x + y) % 4 for x in range(8)] for y in range(8)]
        edited = {**project, 'tiles': [{'index': 17, 'pixels': pixels}]}
        binary = build.compile_project(edited)
        cart = rom.inspect(binary)
        chr_bytes = binary[cart.chr_offset:cart.chr_offset + cart.chr_bytes]
        expected = bytes(sum(((pixel >> plane) & 1) << (7 - x) for x, pixel in enumerate(row))
                         for plane in (0, 1) for row in pixels)
        self.assertEqual(chr_bytes[17 * 16:18 * 16], expected)
        self.assertEqual(build.reopen(binary), edited)
        self.assertEqual(build.compile_chr(edited)[17 * 16:18 * 16], expected)

    def test_project_tile_validation(self):
        project = json.loads((ROOT / 'examples/signal-below.json').read_text(encoding='utf-8'))
        pixels = [[0] * 8] * 8
        with self.assertRaisesRegex(ForgeError, '1–512'):
            validate({**project, 'tiles': []})
        with self.assertRaisesRegex(ForgeError, 'unique'):
            validate({**project, 'tiles': [{'index': 1, 'pixels': pixels}, {'index': 1, 'pixels': pixels}]})
        with self.assertRaisesRegex(ForgeError, '8 × 8'):
            validate({**project, 'tiles': [{'index': 1, 'pixels': [[0] * 8]}]})
        with self.assertRaisesRegex(ForgeError, 'between 0 and 511'):
            validate({**project, 'tiles': [{'index': 512, 'pixels': pixels}]})

    def test_expression_and_layout_directives(self):
        source = 'start:\n.db $10, $20\n.res 2, $ff\n.org start+8\n.word start+1\nlda #<start+2'
        self.assertEqual(asm.assemble(source).code, bytes.fromhex('1020ffff000000000180a902'))
        with self.assertRaisesRegex(ValueError, 'invalid .org'):
            asm.assemble('.org $7fff')

    def test_parenthesized_label_projection(self):
        source = 'lda #<(end+1)\nldy #>(end)\nend:\nrts'
        self.assertEqual(asm.assemble(source, origin=0x8120).code, bytes.fromhex('a925a08160'))
