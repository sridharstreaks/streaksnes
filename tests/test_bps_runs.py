"""Check the BPS output when padding follows existing and copied data."""

from random import Random
import unittest

from forge import bps, uxrom


class BpsRunTest(unittest.TestCase):
    def test_large_uxrom_expansion_stays_small(self):
        rng = Random(42)
        source = b'NES\x1a\x08\x00\x20' + bytes(9) + rng.randbytes(8 * uxrom.BANK)
        target, _ = uxrom.expand(source, rng.randbytes(1700))
        patch = bps.create(source, target, append_from=16)
        self.assertLess(len(patch), 1800)
        self.assertEqual(bps.apply(source, patch), target)

    def test_round_trip_with_runs_and_negative_copy_distances(self):
        rng = Random(838)
        for _ in range(80):
            base = rng.randbytes(256)
            parts = [base[:8], b'X' * rng.randrange(0, 64), base[9:147],
                     b'Y' * rng.randrange(0, 64), b'\x00' * 11, b'Z' * 12]
            if rng.randrange(2):
                parts.append(base[:64])
            target = b''.join(parts)
            for anchor in (None, 0):
                self.assertEqual(bps.apply(base, bps.create(base, target, append_from=anchor)), target)

    def test_reordered_source_banks_and_new_duplicate_data(self):
        rng = Random(9)
        a, b, c = (rng.randbytes(0x4000) for _ in range(3))
        new = rng.randbytes(512)
        source = a + b + c
        target = b + c + a + new + b + new + c + a
        patch = bps.create(source, target)
        self.assertLess(len(patch), 650)
        self.assertEqual(bps.apply(source, patch), target)
