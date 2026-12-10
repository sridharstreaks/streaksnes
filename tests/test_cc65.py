"""cc65 C-build orchestration without requiring the toolchain."""

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from forge import cc65
from forge.project import ForgeError


class ToolchainTest(unittest.TestCase):
    def test_missing_toolchain_is_explained(self):
        with patch('forge.cc65.shutil.which', return_value=None):
            with self.assertRaisesRegex(ForgeError, 'Install cc65'):
                cc65.toolchain()
        with self.assertRaisesRegex(ForgeError, 'was not found'):
            cc65.toolchain(Path('missing-cl65.exe'))

    def test_source_collection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(ForgeError, 'was not found'):
                cc65.collect(root / 'missing')
            with self.assertRaisesRegex(ForgeError, 'no .c, .s or .asm'):
                cc65.collect(root)
            (root / 'main.c').write_text('void main(void) {}')
            (root / 'music.s').write_text('')
            (root / 'notes.txt').write_text('x')
            self.assertEqual([path.name for path in cc65.collect(root)], ['main.c', 'music.s'])
            with self.assertRaisesRegex(ForgeError, '.c, .s or .asm'):
                cc65.collect(root / 'notes.txt')
            with self.assertRaisesRegex(ForgeError, 'Include directory'):
                cc65.collect(root, [root / 'nope'])

    def test_arguments_are_validated_before_compiling(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'main.c').write_text('')
            with patch('forge.cc65.toolchain', return_value='cl65'):
                with self.assertRaisesRegex(ForgeError, 'Optimization'):
                    cc65.build(root, root / 'out.nes', optimize='xyz')
                with self.assertRaisesRegex(ForgeError, 'Linker configuration'):
                    cc65.build(root, root / 'out.nes', config=root / 'missing.cfg')


@unittest.skipUnless(shutil.which('cl65'), 'cc65 is required to compile C')
class RealBuildTest(unittest.TestCase):
    def test_minimal_c_program_builds(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'main.c').write_text('void main(void) { while (1) { } }\n')
            cartridge, binary = cc65.build(root, root / 'game.nes')
            self.assertEqual(cartridge.format, 'iNES')
            self.assertEqual(binary[:4], b'NES\x1a')
