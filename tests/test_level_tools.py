"""Regression checks for replay RAM comparison and resident tile scenes."""

import json
from pathlib import Path
import tempfile
import unittest

from forge import embedded, hook_corpus, host_level, interlude, level_counter, mesen, replay, rom, scene_mapper
from forge.project import ForgeError


class SpecTest(unittest.TestCase):
    def test_corpus_inputs_cannot_escape_manifest_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            outer = Path(directory)
            root = outer / 'corpus'
            root.mkdir()
            (outer / 'private').write_bytes(b'outside')
            (root / 'inside').write_bytes(b'inside')
            self.assertEqual(hook_corpus.contained_path(root, 'inside'), root / 'inside')
            for name in ('../private', str(outer / 'private')):
                with self.assertRaisesRegex(ForgeError, 'manifest folder'):
                    hook_corpus.contained_path(root, name)
            try:
                (root / 'linked').symlink_to(outer / 'private')
            except OSError:
                return
            with self.assertRaisesRegex(ForgeError, 'manifest folder'):
                hook_corpus.contained_path(root, 'linked')

    def test_interlude_result_may_use_zero_page_but_must_not_overlap_scratch(self):
        spec = json.loads(embedded.source('interlude-example.json'))
        spec.update(scratch=0x10, stage_result=0x30, restore_ppuctrl=0xff, pattern_table=1)
        self.assertTrue(interlude.compile_interlude(spec, 0x8000))
        spec['stage_result'] = 0x11
        with self.assertRaisesRegex(ForgeError, 'separate internal RAM'):
            interlude.compile_interlude(spec, 0x8000)

    def test_resident_level_ppu_shadow_must_avoid_stack(self):
        spec = json.loads(embedded.source('resident-art-example.json'))
        spec['art']['restore_ppuctrl'] = 0x1ff
        with self.assertRaisesRegex(ForgeError, 'reviewed CHR tables'):
            host_level.compile_scene(spec, 0x8000)


@unittest.skipUnless(mesen.executable(), 'Mesen 2 is required for replay-level evidence')
class LevelReplayTest(unittest.TestCase):
    def test_discover_compares_distinct_replay_windows(self):
        _, target, _, traces, _ = interlude.prove()
        windows = [{'before': {'trace': traces['north'], 'first_frame': 270, 'last_frame': 273},
                    'after': {'trace': traces['south'], 'first_frame': 270, 'last_frame': 273}}]
        report = level_counter.discover(target, windows)
        candidate = next(row for row in report['candidates'] if row['address'] == 0x750)
        self.assertEqual(candidate['changes'], [{'before': 1, 'after': 2}])

    def test_resident_art_scene_clears_and_routes_on_original_host(self):
        spec = json.loads(embedded.source('resident-art-example.json'))
        project = spec['project']
        base, symbols = embedded.host(2, story=True)
        profile = {'source_sha256': rom.inspect(base).sha256, 'site': symbols['call_site'],
                   'original': symbols['original_step'], 'cave': embedded.CAVE, 'resume_bank': 0}
        target = scene_mapper.install(base, host_level.compile_scene(spec, 0x8000), profile)
        _, rooms = embedded.stage_program(project, symbols)
        _, trace = embedded.traces(base, target, rooms, result=project['next_stage'])
        replay.run(target, trace)
        final = trace['frames']
        images = embedded.mesen_frames(target, trace, (155, final), None)
        self.assertNotEqual(images[155], images[final])


class NativeInputTest(unittest.TestCase):
    def test_rank_keeps_bcd_and_partial_world_ids(self):
        snapshots = [([bytes([0x09, 4])] * 2, [bytes([0x10, 4])] * 2),
                     ([bytes([0x10, 4])] * 2, [bytes([0x11, 5])] * 2)]
        candidates = level_counter.rank(snapshots, [0x30, 0x6000], allow_partial=True)
        self.assertEqual([row['address'] for row in candidates], [0x30, 0x6000])
        self.assertEqual(candidates[0]['bcd_steps'], 2)
        self.assertEqual(candidates[1]['changed_steps'], 1)
        self.assertEqual(len(level_counter.rank(snapshots, [0x30, 0x6000])), 1)

    def test_contra_codec_uses_native_run_and_enemy_terminator(self):
        from forge.adapters import contra_native

        terrain = [12] * 31 + [10, 11] + [31] * 23
        packed = contra_native.pack_terrain(terrain)
        self.assertEqual(packed, bytes([0x9f, 12, 10, 11, 0x97, 31]))
        self.assertEqual(contra_native.unpack_terrain(packed, 0), terrain)
        enemies = [[16, 4, 32], [100, 5, 64]]
        self.assertEqual(contra_native.unpack_enemies(contra_native.pack_enemies(enemies), 0), enemies)
        with self.assertRaises(ForgeError):
            contra_native.pack_enemies(list(reversed(enemies)))


@unittest.skipUnless(mesen.executable(), 'Mesen 2 is required for native RAM and PPU evidence')
class NativeRuntimeTest(unittest.TestCase):
    def test_probe_writes_cart_ram_and_checks_independent_stage_state(self):
        import struct
        from forge import asm, level_probe

        assembled = asm.assemble('''
        reset:
            lda #0
            sta $6000
            sta $0031
        load_stage:
            lda $6000
            sta $0700
        wait:
            jmp wait
        ''', origin=0xc000)
        tail = struct.pack('<HHH', *[assembled.symbols['reset']] * 3)
        header = b'NES\x1a\x02\x00\x10\x00\x01' + bytes(7)
        binary = header + bytes(0x4000) + assembled.code.ljust(0x3ffa, b'\xff') + tail
        digest = rom.inspect(binary).sha256
        trace = {'version': 2, 'rom_sha256': digest, 'frames': 8, 'inputs': []}
        site = assembled.symbols['load_stage']
        spec = {'source_sha256': digest, 'site': site, 'prg_offset': site - 0x8000,
                'trigger_frame': 1, 'observe_frame': 8, 'candidates': [[0x6000], [0x31]],
                'trials': [{'value': [2], 'expect': [[0x700, 2]]}]}
        report = level_probe.verify(binary, trace, spec)
        self.assertEqual([row['status'] for row in report['trials']],
                         ['verified-for-replay', 'checkpoint-mismatch'])
        samples = level_counter.capture(binary, [], [8], None, cartridge_ram=True)
        self.assertEqual(samples[8][0x800], 0)

    def test_profile_proposes_visible_font_and_palette(self):
        from forge import profile_assistant

        binary, _ = embedded.host(2)
        trace = {'version': 2, 'rom_sha256': rom.inspect(binary).sha256, 'frames': 100, 'inputs': []}
        report = profile_assistant.propose(binary, trace, {'frame': 100, 'labels': []})
        self.assertEqual(report['font']['S'], embedded.FONT_INDEX['S'])
        self.assertEqual(len(report['palette']), 32)
        self.assertEqual(report['background_table'], 0)
