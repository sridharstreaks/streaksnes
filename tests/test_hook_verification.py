"""Exercise replay-proven host detours when Mesen is available."""

import json
import struct
import unittest

from forge import asm, embedded, hook_verification, host_analysis, mesen, prg, rom, scene_mapper
from forge.project import ForgeError


class MapperStateTest(unittest.TestCase):
    def test_mode_three_mid_shift_is_ineligible(self):
        base, _ = embedded.host(1)
        cart = rom.inspect(base)
        for shift in (0, 1, -1):
            state = host_analysis.mapper_state([0, 8192, 16384, 24576, 3, shift, 0, -1], cart)
            row = {'cpu_address': 0xc001, 'prg_offset': 0x4001}
            host_analysis.attach_state(row, [state], cart, False)
            self.assertTrue(row['fixed_window'])
            self.assertEqual(row['stable_resume_state'], shift == 0)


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

    def test_jump_indirect_and_padded_rts_replay(self):
        bodies = {'jmp': 'jmp worker',
                  'jmp-indirect': 'jmp ($0010)',
                  'rts': 'rts\n.byte $ff,$ff'}
        for hook, body in bodies.items():
            with self.subTest(hook=hook):
                assembled = asm.assemble(f"""
                reset:
                    sei
                    ldx #$ff
                    txs
                    lda #0
                    sta $0701
                    sta zero
                    lda #<worker
                    sta $10
                    lda #>worker
                    sta $11
                    lda #>(worker-1)
                    pha
                    lda #<(worker-1)
                    pha
                site:
                    {body}
                worker:
                    inc $0701
                halt:
                    jmp halt
                zero:
                    .db 0,1,2
                """, origin=0xc000)
                symbols = assembled.symbols
                base = (b'NES\x1a\x02\x00\x20' + bytes(9) + bytes(0x4000)
                        + assembled.code.ljust(0x3ffa, b'\xff') + struct.pack('<HHH', *[symbols['reset']] * 3))
                digest = rom.inspect(base).sha256
                profile = {'source_sha256': digest, 'site': symbols['site'], 'original': symbols['worker'],
                           'cave': embedded.CAVE, 'resume_bank': 0, 'hook': hook}
                trace = {'version': 2, 'rom_sha256': digest, 'frames': 20, 'inputs': []}
                result = hook_verification.verify(base, trace, profile, watches=[0x701])
                self.assertEqual(result['observed_scene_entries'], 1)
                if hook == 'rts':
                    malformed = dict(profile, site=symbols['site'] + 3)
                    with self.assertRaises(ForgeError):
                        scene_mapper.install(base, b'\x60', malformed)

    def test_rts_padding_data_read_is_rejected(self):
        assembled = asm.assemble("""
        reset:
            lda #>(worker-1)
            pha
            lda #<(worker-1)
            pha
        site:
            rts
            .db $ff,$ff
        worker:
            lda site+1
        halt:
            jmp halt
        """, origin=0xc000)
        s = assembled.symbols
        base = (b'NES\x1a\x02\x00\x20' + bytes(9) + bytes(0x4000)
                + assembled.code.ljust(0x3ffa, b'\xff') + struct.pack('<HHH', *[s['reset']] * 3))
        digest = rom.inspect(base).sha256
        profile = {'source_sha256': digest, 'site': s['site'], 'original': s['worker'],
                   'cave': embedded.CAVE, 'resume_bank': 0, 'hook': 'rts'}
        trace = {'version': 2, 'rom_sha256': digest, 'frames': 20, 'inputs': []}
        with self.assertRaisesRegex(ForgeError, 'logs code or data'):
            hook_verification.check_rts_padding(base, trace, profile)

    def test_mmc3_in_bank_replay_accepts_selector_variation(self):
        assembled = asm.assemble("""
        reset:
            sei
            ldx #$ff
            txs
            lda #7
            sta $8000
            lda #0
            sta $8001
            sta $0701
            jsr wrapper
            lda #3
            sta $8000
            jsr wrapper
        halt:
            jmp halt
        wrapper:
            jsr worker
            rts
        worker:
            inc $0701
            rts
        """, origin=0xe000)
        s = assembled.symbols
        base = (b'NES\x1a\x02\x00\x40' + bytes(9) + bytes(0x6000)
                + assembled.code.ljust(0x1ffa, b'\xff') + struct.pack('<HHH', *[s['reset']] * 3))
        digest = rom.inspect(base).sha256
        profile = {'source_sha256': digest, 'site': s['wrapper'], 'original': s['worker'],
                   'cave': embedded.CAVE, 'scene_address': 0xfe00, 'resume_bank': 0, 'bank_select': 7}
        trace = {'version': 2, 'rom_sha256': digest, 'frames': 20, 'inputs': []}
        proof = hook_verification.verify(base, trace, profile, watches=[0x701])
        self.assertEqual(proof['observed_scene_entries'], 2)
        self.assertEqual({state['mmc3_bank_select'] for state in proof['entry_states']}, {3, 7})
        del profile['scene_address']
        with self.assertRaisesRegex(ForgeError, 'one observed resume state'):
            hook_verification.verify(base, trace, profile, watches=[0x701])

    def test_scrolling_level_returns_next_stage(self):
        project = json.loads(embedded.STAGE.read_bytes())
        project['next_stage'] = {'address': 0x750, 'id': 2}
        *_, report = embedded.prove(project)
        self.assertEqual(report['next_stage'], project['next_stage'])
