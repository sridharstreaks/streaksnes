"""Regression checks for the binary formats and edit transactions."""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from forge import bps, build, completion, fds, ips, patches, prg, quality, replay, rom, terrain
from forge.project import ForgeError

EXAMPLES = Path(__file__).resolve().parent.parent / 'examples'
BASE = build.compile_project(json.loads((EXAMPLES / 'signal-below.json').read_text(encoding='utf-8')))
DISK = (EXAMPLES / 'cartridges' / 'forge-data-demo.fds').read_bytes()
CART = rom.inspect(BASE)
TARGET = next(row for row in prg.trace(BASE, count=4096)['instructions']
              if row['mnemonic'] == 'LDA' and row['operand'] == '#$07')
PLAN = {'source_sha256': CART.sha256,
        'edits': [{'offset': TARGET['prg_offset'], 'before': 'A9 07', 'after': 'A9 05'}]}


class QualityAuditTest(unittest.TestCase):
    def test_sprite_pressure_uses_sprite_enabled_frames_and_rejects_incomplete_logs(self):
        window = terrain.ReplayWindow(3, 6, [])
        observations = 'QUALITY hotspot 5 143 11 8\n'
        report = quality.sprite_report(observations + 'QUALITY complete 6 4 2 1 11', window)
        self.assertEqual(report['over_budget_frame_share'], 0.5)
        self.assertEqual(report['first_hotspots'][0]['frame'], 5)
        with self.assertRaisesRegex(ForgeError, 'did not finish'):
            quality.sprite_report(observations, window)

    def test_map_expands_collision_rectangles_and_counts_any_horizontal_or_vertical_viewport(self):
        spawn = lambda x, y: {'x': x, 'y': y}
        tiled = {'orientation': 'orthogonal', 'infinite': False, 'width': 32, 'height': 32,
                 'tilewidth': 16, 'tileheight': 16, 'layers': [
                     {'name': 'Solid terrain', 'type': 'objectgroup', 'objects': [
                         {'x': 0, 'y': 0, 'width': 16, 'height': 32},
                         {'x': 0, 'y': 16, 'width': 32, 'height': 16},
                     ]},
                     {'name': 'Enemy spawns', 'type': 'objectgroup', 'objects': [
                         spawn(255, 240), spawn(256, 241), spawn(270, 243), spawn(270, 483),
                     ]},
                 ]}
        report = quality.inspect_map(tiled)
        self.assertEqual(report['solid_cell_share'], round(3 / 1024, 6))
        self.assertEqual(report['peak_spawn_markers_per_viewport'], 3)

    def test_comparison_leaves_missing_metrics_unmeasured_and_requires_one_original_revision(self):
        original = {'version': 1, 'method': quality.METHOD, 'rom_sha256': 'a' * 64,
                    'runtime': {'peak_sprites_per_scanline': 9}, 'map': None}
        candidate = {**original, 'rom_sha256': 'b' * 64, 'runtime': {'peak_sprites_per_scanline': 11}}
        report = quality.compare(candidate, [original])
        self.assertEqual([row['status'] for row in report['metrics']], ['above_reference'] + ['unmeasured'] * 4)
        with self.assertRaisesRegex(ForgeError, 'same original ROM revision'):
            quality.compare(candidate, [original, candidate])


@unittest.skipUnless(shutil.which('node'), 'Completion search requires Node.js')
class CompletionTest(unittest.TestCase):
    def test_replay_is_generated_for_an_edited_top_down_room(self):
        project = build.reopen(BASE)
        rows = project['rooms'][0]['map']
        rows[1] = '#S.*.......#'
        edited = build.compile_project(project)
        result = completion.run(edited, 'signal')
        self.assertEqual(result['status'], 'verified')
        self.assertEqual(result['replay']['rom_sha256'], rom.inspect(edited).sha256)
        self.assertEqual(replay.run(edited, result['replay'])['result'], 'pass')

    def test_budget_exhaustion_returns_location_without_a_clear(self):
        project = build.reopen(BASE)
        project['rooms'] *= 4
        result = completion.run(build.compile_project(project), 'signal', budget=1000)
        self.assertEqual(result['status'], 'budget-exhausted')
        self.assertEqual(result['search_frames'], 1000)
        self.assertGreater(len(result['reached']), 1)
        self.assertIn('section', result['best'])
        self.assertIsNone(result['replay'])

    def test_retry_restores_the_checkpoint_and_verifies_the_winning_inputs(self):
        script = """
          const assert = require('node:assert/strict');
          const {readFileSync} = require('node:fs');
          const {complete} = require('./tools/complete.cjs');
          const signal = require('./tools/profiles/signal.cjs');
          const profile = signal({rooms: ['Intake Lock', 'Thermal Well']});
          const first = profile.checkpoints[0];
          first.frames = 400;
          first.policies.unshift(() => () => 0);
          const result = complete(readFileSync(0), profile, 3000);
          assert.equal(result.status, 'verified', JSON.stringify(result));
          assert.equal(result.attempts[0].policies_tried, 2);
          assert.equal(result.search_frames - result.verification_frames, 400);
        """
        result = subprocess.run(['node', '-e', script], cwd=EXAMPLES.parent, input=BASE,
                                capture_output=True, timeout=45, check=False)
        self.assertEqual(result.returncode, 0, result.stderr.decode())


class ProgramTest(unittest.TestCase):
    def test_vector_walk_and_cdl_preserve_provenance(self):
        offset = PLAN['edits'][0]['offset']
        traced = prg.trace(BASE, count=4096)
        item = next(item for item in traced['instructions'] if item['prg_offset'] == offset)
        self.assertEqual((item['mnemonic'], item['operand'], item['evidence']),
                         ('LDA', '#$07', 'Static path from vector'))
        self.assertFalse(traced['truncated'])

        mask = bytearray(rom.inspect(BASE).prg_bytes)
        mask[offset:offset + 3] = b'\x01\x01\x02'
        rows = prg.disassemble(BASE, offset, count=3, cdl=mask)['instructions']
        self.assertEqual([r['evidence'] for r in rows], ['Logged code', 'Logged data', 'Unlogged'])
        self.assertEqual([r['mnemonic'] for r in rows], ['LDA', '.byte', '.byte'])

    def test_banked_mappings_and_expected_bytes(self):
        banked = bytearray(BASE)
        banked[6] = 0x20
        row = prg.disassemble(banked, 0x4000, count=1)['instructions'][0]
        self.assertEqual(row['cpu_address'], 0xC000)
        with self.assertRaises(ForgeError):
            prg.trace(banked)

        target = prg.edit(BASE, PLAN)
        self.assertEqual(rom.inspect(BASE).chr_offset, rom.inspect(target).chr_offset)
        self.assertEqual(rom.raw_chr(BASE, 0, 512), rom.raw_chr(target, 0, 512))
        with self.assertRaisesRegex(ForgeError, 'SHA-256'):
            prg.edit(target, PLAN)
        wrong = {**PLAN, 'edits': [{**PLAN['edits'][0], 'before': 'A9 06'}]}
        with self.assertRaisesRegex(ForgeError, 'Original bytes differ'):
            prg.edit(BASE, wrong)
        with self.assertRaisesRegex(ForgeError, 'overlap'):
            prg.edit(BASE, {**PLAN, 'edits': PLAN['edits'] * 2})

    def test_mmc1_fixed_window_maps_vectors_and_listings(self):
        mmc1 = bytearray(BASE)
        mmc1[6] = 0x10
        cart = rom.inspect(mmc1)
        self.assertEqual(prg.layout(cart), 'MMC1')
        row = prg.disassemble(mmc1, cart.prg_bytes - 0x4000, count=1)['instructions'][0]
        self.assertEqual(row['cpu_address'], 0xC000)
        vector_at = cart.prg_offset + cart.prg_bytes - 4
        mmc1[vector_at:vector_at + 2] = (0xC123).to_bytes(2, 'little')
        reset = next(v for v in prg.disassemble(mmc1, 0, count=1)['vectors'] if v['name'] == 'RESET')
        self.assertEqual((reset['cpu_address'], reset['prg_offset']), (0xC123, cart.prg_bytes - 0x4000 + 0x123))


class FormatTest(unittest.TestCase):
    def test_ips_eof_offset_rle_and_size(self):
        source = bytearray(ips.RESERVED + 2)
        target = source[:]
        target[ips.RESERVED] = 9
        self.assertEqual(ips.apply(source, ips.create(source, target)), target)
        self.assertEqual(ips.apply(b'ab', b'PATCH\0\0\1\0\0\0\3xEOF'), b'axxx')
        self.assertEqual(ips.apply(b'abcdef', ips.create(b'abcdef', b'abc')), b'abc')
        with self.assertRaisesRegex(ForgeError, 'invalid size'):
            ips.apply(b'ab', b'PATCHEOFxx')

    def test_raw_chr_edit_preserves_surrounding_bytes(self):
        info = rom.inspect(BASE)
        original = rom.raw_chr(BASE, 17, 1)
        target = rom.replace_chr(BASE, 17, original[::-1], info.sha256)
        offset = info.chr_offset + 17 * 16
        self.assertEqual(target[:offset], BASE[:offset])
        self.assertEqual(target[offset:offset + 16], original[::-1])
        self.assertEqual(target[offset + 16:], BASE[offset + 16:])
        with self.assertRaisesRegex(ForgeError, 'whole'):
            rom.replace_chr(BASE, 17, original[:-1], info.sha256)

    def test_fds_headerless_and_two_sides_with_extra_file(self):
        image = fds.inspect(DISK)
        self.assertEqual(len(image.sides), 2)
        self.assertTrue(image.sides[0].files[2].extra)
        bare = fds.inspect(DISK[16:])
        self.assertFalse(bare.headered)
        self.assertEqual(bare.sides[1].files[0].offset + 16, image.sides[1].files[0].offset)
        target = fds.replace(DISK, 0, 0, b'HELLO', image.sha256)
        self.assertEqual(fds.extract(target, 0, 0), b'HELLO')
        self.assertEqual(fds.extract(target, 1, 0), fds.extract(DISK, 1, 0))
        for name in ('ips', 'bps'):
            self.assertEqual(patches.apply(DISK, patches.create(DISK, target, name)), (target, name))
        with self.assertRaisesRegex(ForgeError, 'exactly 5 bytes'):
            fds.replace(DISK, 0, 0, b'HELLO!', image.sha256)


class ExpandedPatchTest(unittest.TestCase):
    def test_bps_source_copies_a_modified_chr_clone(self):
        source = bytes(range(256)) * 8
        appended = bytearray(source[512:1536])
        appended[200:204] = b'MOON'
        appended[700:703] = b'NES'
        target = source[:4] + b'X' + source[5:] + appended
        patch = bps.create(source, target, append_from=512)
        self.assertEqual(bps.apply(source, patch), target)
        self.assertLess(len(patch), len(appended) // 4)


def play_through(test, project):
    binary = build.compile_project(project)
    node = shutil.which('node')
    if node is None:
        test.skipTest('Node.js is required for the JSNES playtest')
    with tempfile.TemporaryDirectory() as directory:
        rom_path = Path(directory) / 'game.nes'
        project_path = Path(directory) / 'project.json'
        rom_path.write_bytes(binary)
        project_path.write_text(json.dumps(project), encoding='utf-8')
        result = subprocess.run([node, 'tools/playtest.cjs', str(rom_path), str(project_path)],
                                cwd=EXAMPLES.parent, capture_output=True, text=True, timeout=120)
    test.assertEqual(result.returncode, 0, result.stderr)
    report = json.loads(result.stdout)
    test.assertEqual(report['result'], 'pass')
    test.assertTrue(report['victory_screen'])
    return report


class ScrollingEngineTest(unittest.TestCase):
    def test_wide_room_project_plays_through_in_emulation(self):
        width = 24

        def wide_room(name):
            rows = ['#' * width] + ['#' + '.' * (width - 2) + '#'] * 8 + ['#' * width]
            rows[1] = '#S' + '.' * (width - 3) + '#'
            rows[4] = '#' + '.' * 10 + '*' + '.' * (width - 13) + '#'
            rows[8] = '#' + '.' * (width - 3) + 'D#'
            return {'name': name, 'theme': 'foundry', 'map': rows}

        project = {'version': 1, 'room_width': width, 'title': 'WIDE RELAY',
                   'rooms': [wide_room('WIDE HALL'), wide_room('SCROLL WAY')]}
        report = play_through(self, project)
        self.assertEqual(len(report['rooms']), 2)

    def test_tall_room_project_plays_through_in_emulation(self):
        height = 20

        def tall_room(name, core_row):
            rows = ['#' * 12] + ['#' + '.' * 10 + '#'] * (height - 2) + ['#' * 12]
            rows[1] = '#S' + '.' * 9 + '#'
            rows[core_row] = '#' + '.' * 4 + '*' + '.' * 5 + '#'
            rows[height - 2] = '#' + '.' * 9 + 'D#'
            return {'name': name, 'theme': 'canopy', 'map': rows}

        project = {'version': 1, 'room_height': height, 'title': 'TALL RELAY',
                   'rooms': [tall_room('TALL HALL', 10), tall_room('DEEP SHAFT', 15)]}
        report = play_through(self, project)
        self.assertEqual(len(report['rooms']), 2)


class EnemyEngineTest(unittest.TestCase):
    def test_patrol_moves_and_contact_restarts_the_room(self):
        rows = ['#' * 12] + ['#' + '.' * 10 + '#'] * 8 + ['#' * 12]
        rows[1] = '#S.......E.#'
        rows[4] = '#' + '.' * 4 + '*' + '.' * 5 + '#'
        rows[8] = '#' + '.' * 9 + 'D#'
        project = {'version': 1, 'title': 'ENEMY RELAY',
                   'rooms': [{'name': 'PATROL HALL', 'theme': 'lunar', 'map': rows}]}
        binary = build.compile_project(project)
        node = shutil.which('node')
        if node is None:
            self.skipTest('Node.js is required for the JSNES playtest')
        script = """
          const assert = require('node:assert/strict');
          const {NES, Controller} = require('./web/vendor/jsnes.js');
          const nes = new NES({emulateSound: false});
          nes.loadROM(require('node:fs').readFileSync(0).toString('latin1'));
          const frames = n => { for (let i = 0; i < n; i++) nes.frame(); };
          frames(85);
          nes.buttonDown(1, Controller.BUTTON_START); frames(3); nes.buttonUp(1, Controller.BUTTON_START);
          const seen = new Set();
          let muted = false;
          for (let i = 0; i < 400; i++) {
            nes.frame();
            seen.add(nes.cpu.mem[0x400]);
            if (nes.cpu.mem[0x19]) muted = true;
          }
          assert.ok(seen.size > 2, 'enemy patrols: ' + [...seen].join(','));
          assert.ok(muted, 'contact plays the damage jingle');
          assert.equal(nes.cpu.mem[7], 13, 'player restarts at the spawn');
        """
        result = subprocess.run([node, '-e', script], cwd=EXAMPLES.parent, input=binary,
                                capture_output=True, timeout=60, check=False)
        self.assertEqual(result.returncode, 0, result.stderr.decode())


class AttributeTableTest(unittest.TestCase):
    def test_cell_types_select_background_subpalettes(self):
        rows = ['#' * 12] + ['#' + '.' * 10 + '#'] * 8 + ['#' * 12]
        rows[1] = '#S' + '.' * 9 + '#'
        rows[2] = '#..*.......#'
        for y in (4, 5, 6):
            rows[y] = '#' + '.' * 3 + '###' + '.' * 4 + '#'
        rows[8] = '#' + '.' * 9 + 'D#'
        project = {'version': 1, 'title': 'ATTR TEST',
                   'rooms': [{'name': 'ATTRIBUTE HALL', 'theme': 'tidal', 'map': rows}]}
        binary = build.compile_project(project)
        node = shutil.which('node')
        if node is None:
            self.skipTest('Node.js is required for the JSNES check')
        script = """
          const assert = require('node:assert/strict');
          const {NES, Controller} = require('./web/vendor/jsnes.js');
          const nes = new NES({emulateSound: false});
          nes.loadROM(require('node:fs').readFileSync(0).toString('latin1'));
          const frames = n => { for (let i = 0; i < n; i++) nes.frame(); };
          frames(85);
          nes.buttonDown(1, Controller.BUTTON_START); frames(3); nes.buttonUp(1, Controller.BUTTON_START);
          frames(10);
          assert.equal(nes.ppu.vramMem[0x23DB], 0x55, 'wall block uses subpalette 1 in all quadrants');
          assert.equal(nes.ppu.vramMem[0x23E5], 0, 'open floor uses subpalette 0');
          assert.notEqual(nes.ppu.vramMem[0x3F02], nes.ppu.vramMem[0x3F06], 'subpalettes differ');
        """
        result = subprocess.run([node, '-e', script], cwd=EXAMPLES.parent, input=binary,
                                capture_output=True, timeout=60, check=False)
        self.assertEqual(result.returncode, 0, result.stderr.decode())


if __name__ == '__main__':
    unittest.main()
