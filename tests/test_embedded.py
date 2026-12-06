"""Exercise UxROM expansion and guards around the reviewed call site."""

import json
import unittest

from forge import bps, embedded, replay, rom, scene_mapper, uxrom
from forge.project import ForgeError


class EmbeddedStageTest(unittest.TestCase):
    def test_expansion_preserves_old_bank_views_and_rebuilds_from_bps(self):
        base, _ = embedded.host()
        original = rom.inspect(base)
        project = json.loads(embedded.STAGE.read_bytes())
        target, patch, _ = embedded.install(base, project)
        expanded = rom.inspect(target)
        self.assertEqual(expanded.prg_bytes, original.prg_bytes * 2)
        self.assertEqual(target[expanded.prg_offset:expanded.prg_offset + original.prg_bytes],
                         base[original.prg_offset:])
        self.assertEqual(target[-6:], base[-6:])
        self.assertEqual(uxrom.address_to_offset(expanded, 0x8000, bank=2), 2 * uxrom.BANK)
        self.assertEqual(uxrom.address_to_offset(expanded, 0xfffa), expanded.prg_bytes - 6)
        with self.assertRaisesRegex(ForgeError, 'resolved physical'):
            uxrom.address_to_offset(expanded, 0x8000)
        self.assertEqual(bps.apply(base, patch), target)

    def test_install_requires_reviewed_base_call_and_cave(self):
        base, symbols = embedded.host()
        options = {'source_sha256': rom.inspect(base).sha256, 'site': symbols['call_site'],
                   'original': symbols['original_step'], 'cave': embedded.CAVE, 'trampoline': b'\x60'}
        with self.assertRaisesRegex(ForgeError, 'different ROM revision'):
            uxrom.install_call(base, **{**options, 'source_sha256': '0' * 64})
        with self.assertRaisesRegex(ForgeError, 'expected JSR'):
            uxrom.install_call(base, **{**options, 'original': symbols['original_step'] + 1})
        with self.assertRaisesRegex(ForgeError, 'occupied'):
            uxrom.install_call(base, **{**options, 'cave': symbols['reset']})
        with self.assertRaisesRegex(ForgeError, 'vectors'):
            uxrom.install_call(base, **{**options, 'cave': 0xfffa})
        with self.assertRaisesRegex(ForgeError, 'Signal Depot'):
            embedded.install(base[:-1] + bytes([base[-1] ^ 1]), json.loads(embedded.STAGE.read_bytes()))

    def test_reviewed_installer_runs_two_rooms_on_each_supported_mapper(self):
        project = json.loads(embedded.STAGE.read_bytes())
        for mapper in (1, 2, 4):
            with self.subTest(mapper=mapper):
                base, _ = embedded.host(mapper)
                target, patch, rooms = embedded.install(base, project)
                self.assertEqual(len(rooms), 2)
                self.assertEqual(bps.apply(base, patch), target)
                self.assertEqual(rom.inspect(target).prg_bytes, 2 * rom.inspect(base).prg_bytes)
                self.assertEqual(rom.inspect(target).mapper, mapper)
                self.assertEqual(target[-6:], base[-6:])
                baseline, extension = embedded.traces(base, target, rooms)
                replay.run(base, baseline)
                replay.run(target, extension)

    def test_reviewed_chr_rom_integration_preserves_chr(self):
        for mapper in (1, 2, 4):
            with self.subTest(mapper=mapper):
                base, symbols = embedded.host(mapper)
                chr_rom = bytes(range(256)) * 32
                # Validate the binary layout independently of the test scene's
                # CHR-RAM renderer, which needs a different asset contract.
                source = base[:5] + b'\x01' + base[6:] + chr_rom
                if mapper != 2:
                    source = bytearray(source)
                    source[7] = 8  # Standard linear NES 2.0 header.
                    cave_start = len(base) - (0x10000 - embedded.CAVE)
                    source[cave_start:cave_start + 80] = bytes(80)
                    source = bytes(source)
                cart = rom.inspect(source)
                extra = {1: {'prg_ram_disabled': False, 'cave_fill': 0},
                         4: {'bank_select': 6, 'cave_fill': 0}}
                profile = {'source_sha256': cart.sha256, 'site': symbols['call_site'],
                           'original': symbols['original_step'], 'cave': embedded.CAVE, 'resume_bank': 0,
                           **extra.get(mapper, {})}
                target = scene_mapper.install(source, b'\x60', profile)
                expanded = rom.inspect(target)
                self.assertEqual(target[expanded.chr_offset:], chr_rom)
                self.assertEqual(target[expanded.prg_offset:expanded.prg_offset + cart.prg_bytes],
                                 source[cart.prg_offset:cart.chr_offset])
