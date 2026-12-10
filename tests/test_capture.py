"""Screen and level capture from replay frames."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from forge import art, build, capture, mapback, prg, rom, session
from forge.project import ForgeError
from forge.resources import ROOT

PROJECT = json.loads((ROOT / 'examples' / 'signal-below.json').read_text(encoding='utf-8'))
BASE = build.compile_project(PROJECT)
CART = rom.inspect(BASE)
TRACE = {'version': 2, 'rom_sha256': CART.sha256, 'inputs': [[85, 0x08], [90, 0]], 'frames': 120}


@unittest.skipUnless(shutil.which('node'), 'Node.js is required for captures')
class CaptureTest(unittest.TestCase):
    def test_room_frame_renders_and_exports_a_map(self):
        result = capture.run(BASE, TRACE, 120)
        self.assertEqual(result['frame'], 120)
        self.assertEqual(result['rom_sha256'], CART.sha256)
        width, height, pixels = art.decode_png(result['png'])
        self.assertEqual((width, height), (256, 240))
        colors = {bytes(pixels[at:at + 4]) for at in range(0, len(pixels), 4)}
        self.assertGreater(len(colors), 4)
        data = result['map']['layers'][0]['data']
        self.assertEqual(len(data), 960)
        self.assertTrue(any(value > 1 for value in data))
        self.assertEqual(art.decode_png(result['tiles'])[:2], (128, 128))

    def test_version_one_inputs_and_title_frame(self):
        title = capture.run(BASE, {'version': 1, 'inputs': []}, 80)
        room = capture.run(BASE, {'version': 1, 'inputs': [[85, 'START'], [90, None]]}, 120)
        self.assertNotEqual(title['nametable_sha256'], room['nametable_sha256'])

    def test_rejects_bad_requests(self):
        with self.assertRaisesRegex(ForgeError, 'replay JSON object'):
            capture.run(BASE, [], 10)
        with self.assertRaisesRegex(ForgeError, 'capture frame'):
            capture.run(BASE, TRACE, 100001)
        with self.assertRaisesRegex(ForgeError, 'version 1 or 2'):
            capture.run(BASE, {**TRACE, 'version': 3}, 120)
        with self.assertRaisesRegex(ForgeError, 'ordered'):
            capture.run(BASE, {**TRACE, 'inputs': [[50, 0], [40, 0]]}, 120)

    def test_map_plan_targets_contiguous_prg_data(self):
        cart = rom.inspect(BASE)
        payload = bytearray(prg.prg_bytes(BASE, cart))
        nametable = capture.run(BASE, TRACE, 120)['nametable']
        at = payload.find(b'\xff' * 960)
        self.assertGreaterEqual(at, 0)
        payload[at:at + 960] = bytes(nametable)
        binary = BASE[:cart.prg_offset] + bytes(payload) + BASE[cart.chr_offset:]
        result = capture.run(binary, TRACE, 120)
        edited = json.loads(json.dumps(result['map']))
        changed = (result['nametable'][100] + 1) % 256
        edited['layers'][0]['data'][100] = changed + 1
        plan, unmapped = mapback.plan({'rom_sha256': result['rom_sha256'], 'nametable': result['nametable']},
                                      edited, binary)
        self.assertEqual(unmapped, 0)
        self.assertEqual(plan['source_sha256'], result['rom_sha256'])
        self.assertEqual(plan['edits'][0]['offset'], at + 100)
        self.assertEqual(plan['edits'][0]['before'], f'{result["nametable"][100]:02x}')
        self.assertEqual(plan['edits'][0]['after'], f'{changed:02x}')
        capture_doc = {'rom_sha256': result['rom_sha256'], 'nametable': result['nametable']}
        self.assertEqual(mapback.plan(capture_doc, edited, binary, offset=at), (plan, 0))
        with self.assertRaisesRegex(ForgeError, 'does not match at that PRG offset'):
            mapback.plan(capture_doc, edited, binary, offset=at + 1)
        with self.assertRaisesRegex(ForgeError, 'leave room'):
            mapback.plan(capture_doc, edited, binary, offset=cart.prg_bytes)

    def test_map_plan_maps_rows_when_the_screen_is_split(self):
        cart = rom.inspect(BASE)
        payload = bytearray(prg.prg_bytes(BASE, cart))
        nametable = [(row * 31 + index * 7) % 256 for row in range(30) for index in range(32)]
        at = payload.find(b'\xff' * 320)
        self.assertGreaterEqual(at, 0)
        payload[at:at + 320] = bytes(nametable[:320])  # Rows 0-9 only.
        binary = BASE[:cart.prg_offset] + bytes(payload) + BASE[cart.chr_offset:]
        capture_doc = {'rom_sha256': rom.inspect(binary).sha256, 'nametable': nametable}
        edited = {'orientation': 'orthogonal', 'infinite': False,
                  'layers': [{'type': 'tilelayer', 'data': [value + 1 for value in nametable]}]}
        edited['layers'][0]['data'][3 * 32 + 5] = (nametable[3 * 32 + 5] + 1) % 256 + 1
        edited['layers'][0]['data'][20 * 32 + 5] = (nametable[20 * 32 + 5] + 1) % 256 + 1
        plan, unmapped = mapback.plan(capture_doc, edited, binary)
        self.assertEqual(plan['edits'][0]['offset'], at + 3 * 32 + 5)
        self.assertEqual(unmapped, 1)

    def test_map_plan_explains_non_contiguous_levels(self):
        result = capture.run(BASE, TRACE, 120)
        edited = json.loads(json.dumps(result['map']))
        edited['layers'][0]['data'][0] = 2 if edited['layers'][0]['data'][0] != 2 else 3
        with self.assertRaisesRegex(ForgeError, 'not found in this cartridge'):
            mapback.plan({'rom_sha256': result['rom_sha256'], 'nametable': [200] * 960},
                         edited, BASE)

    def test_level_session_bundles_capture_and_location(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'session'
            report = session.run(BASE, TRACE, 120, output)
            self.assertIsNone(report['nametable_offset'])
            for name in ('screen.png', 'tiles.png', 'level.tmj', 'capture.json', 'session.json'):
                self.assertTrue((output / name).is_file(), name)
            saved = json.loads((output / 'session.json').read_text(encoding='utf-8'))
            self.assertEqual(saved['rom_sha256'], CART.sha256)

    def test_level_session_finds_an_embedded_nametable(self):
        cart = rom.inspect(BASE)
        payload = bytearray(prg.prg_bytes(BASE, cart))
        nametable = capture.run(BASE, TRACE, 120)['nametable']
        at = payload.find(b'\xff' * 960)
        payload[at:at + 960] = bytes(nametable)
        binary = BASE[:cart.prg_offset] + bytes(payload) + BASE[cart.chr_offset:]
        with tempfile.TemporaryDirectory() as directory:
            report = session.run(binary, TRACE, 120, Path(directory))
            self.assertEqual(report['nametable_offset'], at)
            self.assertIn('map-plan', report['next'][0])
