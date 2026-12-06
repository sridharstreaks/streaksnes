"""Exercise replay-proven host detours when Mesen is available."""

import json
import struct
import unittest

from forge import asm, embedded, hook_verification, host_analysis, mesen, prg, rom
from forge.project import ForgeError


@unittest.skipUnless(mesen.executable(), 'Mesen 2 is required for hook integration tests')
class MesenHookTest(unittest.TestCase):
    def test_mapper_state_and_noop_replay(self):
        project = json.loads(embedded.STAGE.read_bytes())
        for mapper in (1, 2, 4):
            with self.subTest(mapper=mapper):
                base, symbols = embedded.host(mapper)
                target, _, rooms = embedded.install(base, project)
                baseline, _ = embedded.traces(base, target, rooms)
                observed = host_analysis.scan(base, baseline, first_frame=110, last_frame=149, watches=[0x701])
                candidate = next(row for row in observed['candidates'] if row['cpu_address'] == symbols['call_site'])
                self.assertTrue(candidate['fixed_window'])
                self.assertTrue(candidate['stable_resume_state'])
                self.assertTrue(observed['observed_transfers'])
                state, = candidate['entry_states']
                profile = {'source_sha256': rom.inspect(base).sha256, 'site': symbols['call_site'],
                           'original': symbols['original_step'], 'cave': embedded.CAVE, 'resume_bank': 0}
                if mapper == 1:
                    self.assertEqual((state['mmc1_mode'], state['mmc1_shift_count']), (3, 0))
                    profile['prg_ram_disabled'] = state['prg_ram_disabled']
                if mapper == 4:
                    self.assertEqual(state['mmc3_bank_select'], 6)
                    profile['bank_select'] = state['mmc3_bank_select']
                report = hook_verification.verify(base, baseline, profile, first_frame=110, last_frame=149,
                                                  watches=[0x701], settle_frames=1)
                self.assertEqual(report['observed_scene_entries'], 1)
                self.assertEqual(report['compared_frames'], 40)
                self.assertGreater(report['screen_register_writes'], 1000)

    def test_same_site_rejects_two_resume_banks(self):
        assembled = asm.assemble("""
        reset:
            sei
            ldx #$ff
            txs
            lda #0
            sta $0701
            sta zero
            jsr wrapper
            lda #1
            sta one
            jsr wrapper
        halt:
            jmp halt
        wrapper:
            jsr worker
            rts
        worker:
            inc $0701
            rts
        zero:
            .db 0, 1, 2
        one = zero+1
        """, origin=0xc000)
        tail = struct.pack('<HHH', *[assembled.symbols['reset']] * 3)
        base = (b'NES\x1a\x02\x00\x20' + bytes(9) + bytes(0x4000)
                + assembled.code.ljust(0x3ffa, b'\xff') + tail)
        digest = rom.inspect(base).sha256
        trace = {'version': 2, 'rom_sha256': digest, 'frames': 30, 'inputs': []}
        site = assembled.symbols['wrapper']
        scan = host_analysis.scan(base, trace, watches=[0x701])
        candidate = next(row for row in scan['candidates'] if row['cpu_address'] == site)
        self.assertFalse(candidate['stable_resume_state'])
        self.assertEqual({state['resume_bank'] for state in candidate['entry_states']}, {0, 1})
        profile = {'source_sha256': digest, 'site': site, 'original': assembled.symbols['worker'],
                   'cave': embedded.CAVE, 'resume_bank': 0}
        with self.assertRaisesRegex(ForgeError, 'one observed resume state'):
            hook_verification.verify(base, trace, profile)

    def test_disassembly_uses_observed_window(self):
        base, symbols = embedded.host(1)
        cart = rom.inspect(base)
        trace = {'version': 2, 'rom_sha256': cart.sha256, 'frames': 30, 'inputs': []}
        scan = host_analysis.scan(base, trace)
        windows = [slot['prg_offset'] for slot in scan['observed_prg_windows'][-1]['windows']]
        site = symbols['call_site']
        listing = prg.disassemble(base, site - 0x8000, count=1, mapping=windows)
        self.assertEqual(listing['instructions'][0]['cpu_address'], site)
        self.assertEqual(listing['instructions'][0]['mnemonic'], 'JSR')
