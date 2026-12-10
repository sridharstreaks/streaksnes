"""Screen and level capture from replay frames."""

import json
import shutil
import unittest

from forge import art, build, capture, rom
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
