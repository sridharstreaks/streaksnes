"""Focused tests for the ROM-only adapter format and trace coordinate mapping."""

import json
import unittest

from forge import mesen, rom, terrain
from forge.adapters import chase, stallar
from forge.project import ForgeError


class StallarFormatTest(unittest.TestCase):
    def test_variable_size_object_records_consume_the_original_section(self):
        column = bytes(15)
        records = bytes((0, 9, 1, 11, 5, 2, 12, 5)) + bytes((0, 7)) * 11
        first = column + bytes([14]) + records
        program = bytes(stallar.OPENING) + bytes([60]) + first + (column + b'\0') * 59
        self.assertEqual(len(program), stallar.NEXT_SECTION)
        self.assertEqual(stallar.opening_columns(program)[0], first)

    def test_example_star_and_revision_guard(self):
        rows = stallar.validate(json.loads(stallar.STAGE.read_bytes()))['map']
        columns = stallar.encode_columns(rows)
        self.assertEqual(len(columns), 16)
        self.assertEqual(columns[6][15:], bytes((1, 0, 7)))
        with self.assertRaisesRegex(ForgeError, 'original Stallar 0.1.0 ROM'):
            stallar.check_base(chase.proof_binary('base'))


class MesenFormatTest(unittest.TestCase):
    def test_ram_write_capture_context_can_precede_trace_window(self):
        cart = rom.inspect(chase.proof_binary('base'))
        capture = mesen.write_window({'ram_writes': {'addresses': [0x7d], 'limit': 1}})
        output = ('SNT context_read 2 50 32818 51 49152 0',
                  'SNT context_read 3 51 32819 52 49154 2')
        records = ('SNT write 3 125 0 10 49156 4 2', *output, 'SNT sample 3',
                   'SNT write_count 2', f'SNT complete {cart.prg_bytes}')
        result = mesen.parse_output('\n'.join(records), cart, 3, 3, 1, [], write_capture=capture)['ram_writes']
        self.assertEqual(result['total'], 2)
        self.assertTrue(result['truncated'])
        event, = result['events']
        self.assertEqual((event['old_value'], event['value'], event['cpu_pc'], event['pc_prg_offset']),
                         (0, 10, 49156, 4))
        self.assertEqual([(read['frame'], read['file_offset']) for read in event['preceding_reads']],
                         [(2, 66), (3, 67)])
        with self.assertRaisesRegex(ForgeError, 'malformed trace record'):
            mesen.parse_output('\n'.join(line for line in records if line != output[-1]),
                               cart, 3, 3, 1, [], write_capture=capture)

    def test_ram_write_capture_validation(self):
        with self.assertRaisesRegex(ForgeError, 'distinct RAM write addresses'):
            mesen.write_window({'ram_writes': {'addresses': [0x7d, 0x7d]}})
        with self.assertRaisesRegex(ForgeError, 'lookback'):
            mesen.write_window({'ram_writes': {'addresses': [0x7d], 'lookback_frames': 9}})

    def test_read_capture_preserves_order_and_reports_its_limit(self):
        cart = rom.inspect(chase.proof_binary('base'))
        capture = mesen.read_window({'prg_reads': {'offset': 48, 'length': 8, 'limit': 1}}, cart.prg_bytes)
        output = '\n'.join(('SNT sample 3', 'SNT read 3 50 32818 51 49152 0',
                            'SNT read_count 3', f'SNT complete {cart.prg_bytes}'))
        hit = mesen.parse_output(output, cart, 3, 3, 1, [], capture)['prg_reads']
        self.assertEqual(hit['total'], 3)
        self.assertTrue(hit['truncated'])
        self.assertEqual(hit['events'], [{'frame': 3, 'prg_offset': 50, 'file_offset': 66,
                                          'cpu_address': 32818, 'value': 51, 'cpu_pc': 49152,
                                          'pc_prg_offset': 0}])
        with self.assertRaisesRegex(ForgeError, 'capture limit'):
            mesen.read_window({'prg_reads': {'offset': 48, 'length': 8, 'limit': 0}}, cart.prg_bytes)

    def test_trace_reports_distinct_prg_and_file_offsets(self):
        cart = rom.inspect(chase.proof_binary('base'))
        output = '\n'.join(('SNT sample 3 16', 'SNT prg 48 10 1', 'SNT prg 64 2 2',
                            f'SNT complete {cart.prg_bytes}'))
        trace = mesen.parse_output(output, cart, 3, 3, 1, [0x5b])
        self.assertEqual(trace['samples'], [{'frame': 3, 'values': [16]}])
        self.assertEqual(trace['prg_access'][0], {'prg_offset': 48, 'file_offset': 64, 'length': 10,
                                                  'read': True, 'executed': False})
        with self.assertRaisesRegex(ForgeError, 'complete trace'):
            mesen.parse_output(output, cart, 2, 3, 1, [0x5b])

    def test_trace_rejects_inputs_outside_the_frame_window(self):
        with self.assertRaisesRegex(ForgeError, 'increasing controller frames'):
            mesen.specification({'frames': 6, 'inputs': [[6, 8]]})


class TerrainEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.cart = rom.inspect(chase.proof_binary('base'))

    def test_ranking_uses_physical_readers_and_background_windows(self):
        reads = {(12, offset): (1, 0) for offset in range(100, 104)}
        reads.update({(10, offset): (1, 2) for offset in range(90, 100)})
        self.assertEqual([(entry['prg_offset'], entry['length'], entry['file_offset'])
                          for entry in terrain.rank_candidates(reads, self.cart)],
                         [(100, 4, self.cart.prg_offset + 100), (90, 10, self.cart.prg_offset + 90)])

    def test_terrain_replay_is_bound_to_the_cartridge_and_capture_end(self):
        trace = {'version': 2, 'rom_sha256': self.cart.sha256, 'frames': 100,
                 'inputs': [[0, 8], [40, 0], [90, 128]]}
        window = terrain.replay_window(self.cart, trace, 5, 20)
        self.assertEqual((window.frames, window.inputs), ([12, 20], [[0, 8]]))
        with self.assertRaisesRegex(ForgeError, 'SHA-256 mismatch'):
            terrain.replay_window(self.cart, {**trace, 'rom_sha256': 'other'}, 1, None)

    def test_comparison_uses_logical_nametable_addresses(self):
        original = bytes(4 * terrain.TILES_PER_PAGE)
        edited = bytearray(original)
        edited[terrain.TILES_PER_PAGE + 5] = 1
        self.assertEqual(terrain.compare_samples({8: original, 16: original}, {8: original, 16: edited}), [
            {'frame': 16, 'changed_addresses': 1, 'sample_ppu_addresses': [0x2405]}])
