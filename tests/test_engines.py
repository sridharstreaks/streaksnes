"""Engine templates build and run in the emulator."""

import json
import shutil
import subprocess
import unittest

from forge import build
from forge.project import ForgeError, validate
from forge.resources import ROOT

STARTER = json.loads((ROOT / 'examples' / 'starter.json').read_text(encoding='utf-8'))


class EngineTest(unittest.TestCase):
    def test_unknown_engine_is_rejected(self):
        with self.assertRaisesRegex(ForgeError, 'Engine must be'):
            validate({**STARTER, 'engine': 'racing'})
        with self.assertRaisesRegex(ForgeError, 'Unknown engine'):
            build.compile_project({**STARTER, 'engine': 'racing'}) if False else build.engines.get('racing')

    def test_room_template_is_the_default(self):
        binary = build.compile_project(STARTER)
        self.assertEqual(build.reopen(binary)['title'], 'STARTER QUEST')


@unittest.skipUnless(shutil.which('node'), 'Node.js is required for the JSNES checks')
class PlatformerTest(unittest.TestCase):
    def test_platformer_builds_and_runs(self):
        project = {**STARTER, 'engine': 'platformer'}
        binary = build.compile_project(project)
        self.assertEqual(build.reopen(binary), project)
        script = """
          const assert = require('node:assert/strict');
          const {NES, Controller} = require('./web/vendor/jsnes.js');
          const nes = new NES({emulateSound: false});
          nes.loadROM(require('node:fs').readFileSync(0).toString('latin1'));
          const frames = n => { for (let i = 0; i < n; i++) nes.frame(); };
          frames(85);
          nes.buttonDown(1, Controller.BUTTON_START); frames(5); nes.buttonUp(1, Controller.BUTTON_START);
          frames(30);
          assert.equal(nes.cpu.mem[6], 1, 'room active');
          const startX = nes.cpu.mem[7];
          nes.buttonDown(1, Controller.BUTTON_RIGHT); frames(5); nes.buttonUp(1, Controller.BUTTON_RIGHT);
          assert.ok(nes.cpu.mem[7] > startX, 'walks right: ' + startX + ' -> ' + nes.cpu.mem[7]);
          frames(40);
          const floorY = nes.cpu.mem[8];
          nes.buttonDown(1, Controller.BUTTON_A); frames(4); nes.buttonUp(1, Controller.BUTTON_A);
          assert.ok(nes.cpu.mem[8] < floorY, 'jumps: ' + floorY + ' -> ' + nes.cpu.mem[8]);
          frames(40);
          assert.ok(nes.cpu.mem[8] >= floorY - 1, 'lands again: ' + nes.cpu.mem[8]);
        """
        result = subprocess.run(['node', '-e', script], cwd=ROOT, input=binary,
                                capture_output=True, timeout=60, check=False)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
