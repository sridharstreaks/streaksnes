"""Regression checks for exact adapter matching and replay verification."""

import copy
import json
import shutil
import unittest
from unittest.mock import patch

from forge import adapters, ai, generation, replay
from forge.adapters import batman, batman_art, batman_design, batman_relay, chase
from forge.project import ForgeError


class StageDraftTest(unittest.TestCase):
    def test_external_expansion_design_is_validated_and_bypasses_the_model(self):
        plan = batman_design.local_plan('Create a rooftop with a quiet catwalk called "Night Shift"')
        raw = '```json\n' + json.dumps(plan) + '\n```'
        with patch.object(generation, 'profile', return_value=(batman, {'completion_profile': 'batman'})):
            prompt = generation.prompt(b'fixture', 'Create a rooftop')
            self.assertIn('"version":{"const":1}', prompt['prompt'])
            self.assertTrue(prompt['prompt'].endswith('Create a rooftop'))
            with (patch.object(batman, 'build_extension', return_value=(b'base', b'target', b'patch', {})),
                  patch.object(generation.completion, 'run', return_value={'status': 'verified'}) as playtest,
                  patch.object(ai, 'complete') as provider):
                stage, _, _, _, report, _ = generation.generate(b'fixture', raw)
                self.assertEqual(report['planner'], 'supplied design')
                self.assertEqual(stage, generation.generate(b'fixture', plan)[0])
                self.assertEqual(stage['design']['focus'][0], 'recovery')
                provider.assert_not_called()
                playtest.assert_called_with(b'target', 'batman')
                plan['rooms'][0]['focus'] = plan['rooms'][1]['focus']
                with self.assertRaisesRegex(ForgeError, 'room focus exactly once'):
                    generation.generate(b'fixture', plan)

    def test_tiled_export_contains_the_compiled_coordinates_and_pacing(self):
        stage = batman_design.create(batman_design.DEFAULT_BRIEF)
        tiled = batman.tiled_map(stage)
        layers = {layer['name']: layer for layer in tiled['layers']}
        self.assertEqual((tiled['tilewidth'], tiled['tileheight']), (32, 16))
        self.assertEqual([room['type'] for room in layers['Rooms']['objects']], stage['design']['focus'])
        self.assertEqual([actor['x'] for actor in layers['Enemy spawns']['objects']],
                         [x for x, _ in stage['design']['encounters']])
        counts = [sum(room['x'] <= actor['x'] < room['x'] + room['width']
                      for actor in layers['Enemy spawns']['objects']) for room in layers['Rooms']['objects']]
        self.assertEqual(counts, [3, 2, 4])

    def test_one_brief_alters_room_order_art_and_encounters(self):
        cistern = batman_design.create(batman_design.DEFAULT_BRIEF)
        rooftops = batman_design.create('Build a rooftop with terraces, a catwalk and a trench called "Night Shift"')
        self.assertEqual(batman.validate(cistern), cistern)
        self.assertEqual(batman.validate(rooftops), rooftops)
        self.assertEqual(rooftops['title'], 'Night Shift')
        self.assertEqual(rooftops['design']['rooms'], ['terrace', 'catwalk', 'trench'])
        self.assertNotEqual(cistern['map'], rooftops['map'])
        self.assertNotEqual(cistern['design']['encounters'], rooftops['design']['encounters'])
        stock = bytes(4096)
        self.assertNotEqual(batman_art.decorate(stock, 'cistern'), batman_art.decorate(stock, 'rooftop'))
        self.assertEqual(batman_art.decorate(stock, 'cistern')[:16], stock[:16])

    def test_generated_stage_refuses_a_hole_in_the_shaft(self):
        stage = batman_design.create(batman_design.DEFAULT_BRIEF)
        stage['map'][8] = stage['map'][8][:7] + '.' + stage['map'][8][8:]
        with self.assertRaisesRegex(ForgeError, 'two shaft walls'):
            batman.validate(stage)

    def test_stage_draft_uses_one_capped_call_and_checks_the_result(self):
        sample = json.loads(batman.STAGE.read_bytes())
        with patch.dict('os.environ', {'OPENAI_API_KEY': 'test', 'STREAKSNES_MODEL': 'test'}):
            with patch.object(ai, 'complete', return_value=json.dumps(sample)) as provider:
                self.assertEqual(ai.propose_stage(batman, batman.BRIEF), sample)
                provider.assert_called_once_with('test', 'test', ai.stage_prompt(batman, batman.BRIEF), max_tokens=512)
            with patch.object(ai, 'complete', return_value='{"title":"Bad Map","map":[]}') as provider:
                with self.assertRaisesRegex(ForgeError, '15 map rows'):
                    ai.propose_stage(batman, batman.BRIEF)
                self.assertEqual(provider.call_count, 1)

    def test_relay_has_eight_distinct_screens_and_valid_spawn_surfaces(self):
        stage = json.loads(batman.STAGE.read_bytes())
        self.assertEqual(batman.validate(stage), stage)
        data = batman_relay.encode(stage['map'])
        self.assertEqual(len({data[screen * 120:(screen + 1) * 120] for screen in range(8)}), 8)
        stage['map'][12] = '.' + stage['map'][12][1:]
        with self.assertRaisesRegex(ForgeError, 'first four columns'):
            batman.validate(stage)


class ChaseAdapterTest(unittest.TestCase):
    def test_identification_requires_exact_rom(self):
        for variant in chase.VARIANTS:
            original = chase.proof_binary(variant)
            with self.subTest(variant=variant):
                self.assertEqual(adapters.identify(original)['variant'], variant)
                edited = original[:-1] + bytes([original[-1] ^ 1])
                self.assertIsNone(adapters.identify(edited)['adapter'])

    def test_manifest_validation_and_original_stage_range(self):
        sample = json.loads(chase.STAGE.read_bytes())
        self.assertEqual(chase.validate(sample), sample)
        bad = copy.deepcopy(sample)
        bad['map'][0] = bad['map'][0][1:]
        with self.assertRaisesRegex(ForgeError, 'thirteen rows of sixteen'):
            chase.validate(bad)
        with self.assertRaisesRegex(ForgeError, '1 to 5'):
            chase.preview_stage('base', 6)

    def test_recording_prefix_checks_the_edited_layout(self):
        layout = json.loads((chase.EXAMPLE / 'cobalt-crossing.json').read_bytes())
        receipt = chase.proof_receipt()
        plan = chase.recording_plan(layout, receipt)
        prefix = plan['prefix']
        entry = dict(prefix['checks'][-1]['memory'])
        symbols = receipt['target_symbols']
        self.assertEqual(prefix['version'], 2)
        self.assertEqual(len(prefix['checks']), 11)
        self.assertEqual(entry[symbols['items_count']], 80)
        self.assertEqual(entry[symbols['map'] + 16 + 4], 0xa0)
        self.assertEqual(entry[symbols['map'] + 16 + 3], 0x44)
        self.assertEqual(entry[symbols['map'] + 3 * 16 + 3], 0x45)
        self.assertEqual(dict(plan['clear']['memory'])[symbols['items_collected']], 80)

    @unittest.skipUnless(shutil.which('node'), 'Requires Node.js for JSNES replays.')
    def test_proof_preserves_the_original_five_stages(self):
        report = chase.verify_proof()
        self.assertTrue(report['patch_verified'])
        self.assertEqual(report['shared_checkpoints'], 10)
        self.assertEqual(report['base']['checks'][-1]['label'], 'Original WELL DONE ending displayed')
        self.assertEqual(report['target']['checks'][-2]['label'], 'Stage 6 Cobalt Circuit cleared')
        self.assertEqual(report['target']['checks'][-1]['label'], 'Original WELL DONE ending displayed')

    def test_replay_rejects_a_trace_for_another_rom(self):
        with self.assertRaisesRegex(ForgeError, 'SHA-256 mismatch'):
            replay.run(chase.proof_binary('base'), chase.proof_trace('target'))

    @unittest.skipUnless(shutil.which('node'), 'Requires Node.js for JSNES replays.')
    def test_replay_rejects_out_of_order_input(self):
        trace = chase.proof_trace('target')
        trace['inputs'][:2] = trace['inputs'][1::-1]
        with self.assertRaisesRegex(ForgeError, 'Controller events must be ordered'):
            replay.run(chase.proof_binary('target'), trace)
