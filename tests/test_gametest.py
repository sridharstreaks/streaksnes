"""Scripted game-state assertions against a built cartridge."""

import json
import shutil
import unittest

from forge import build, gametest
from forge.project import ForgeError
from forge.resources import ROOT

PROJECT = json.loads((ROOT / 'examples' / 'signal-below.json').read_text(encoding='utf-8'))
BASE = build.compile_project(PROJECT)
SCRIPT = json.loads((ROOT / 'examples' / 'game-tests.json').read_text(encoding='utf-8'))


@unittest.skipUnless(shutil.which('node'), 'Node.js is required for game tests')
class GameTest(unittest.TestCase):
    def test_sample_script_passes(self):
        report = gametest.run(BASE, SCRIPT)
        self.assertEqual(report['result'], 'pass')
        self.assertEqual(report['tests_run'], 1)

    def test_failures_are_reported_per_test(self):
        script = {'tests': [
            {'name': 'wrong expectation', 'steps': [{'frames': 5}, {'ram': {'6': 9}}]},
            {'name': 'matching expectation', 'steps': [{'frames': 5}, {'ram': {'6': 0}}]},
        ]}
        report = gametest.run(BASE, script)
        self.assertEqual((report['result'], report['failed']), ('fail', 1))
        self.assertEqual(report['tests'][0]['result'], 'fail')
        self.assertIn('RAM', report['tests'][0]['error'])
        self.assertEqual(report['tests'][1]['result'], 'pass')

    def test_malformed_scripts_are_rejected(self):
        with self.assertRaisesRegex(ForgeError, 'tests array'):
            gametest.run(BASE, {'nope': 1})
        with self.assertRaisesRegex(ForgeError, 'Unknown step'):
            gametest.run(BASE, {'tests': [{'name': 'bad', 'steps': [{'bogus': 1}]}]})
