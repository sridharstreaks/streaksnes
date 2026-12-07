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
