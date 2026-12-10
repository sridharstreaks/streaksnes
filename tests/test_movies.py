"""Exercise movie conversion, revision binding and Mesen checkpoint gating."""

from base64 import b64encode
import hashlib
from io import BytesIO
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from forge import mesen, movies, quality, rom, build
from forge.project import ForgeError


BASE = build.compile_project(json.loads((Path(__file__).resolve().parent.parent / 'examples' / 'signal-below.json').read_text(encoding='utf-8')))


def bk2(rows, *, digest=None, extras=None):
    digest = digest or hashlib.md5(BASE[16:], usedforsecurity=False).hexdigest()
    archive = BytesIO()
    with ZipFile(archive, 'w') as movie:
        movie.writestr('Header.txt', f'Platform NES\nCore NesHawk\nMD5 {digest}\n')
        movie.writestr('Input Log.txt', '\n'.join(['[Input]', movies.BK2_KEY, *rows, '[/Input]']))
        movie.writestr('SyncSettings.json', json.dumps({'o': {'Controls': {
            'Famicom': False, 'NesLeftPort': 'ControllerNES', 'NesRightPort': 'UnpluggedNES',
            'FamicomExpPort': 'UnpluggedFam',
        }}}))
        for name, data in (extras or {}).items():
            movie.writestr(name, data)
    return archive.getvalue()


def fm2(rows):
    digest = hashlib.md5(BASE, usedforsecurity=False).hexdigest()
    checksum = b64encode(digest.encode()).decode()
    return ('\n'.join(['version 3', 'port0 1', 'port1 1', 'port2 0',
                       f'romChecksum base64:{checksum}', *rows]) + '\n').encode()


class MovieTest(unittest.TestCase):
    def test_bk2_controller_order_and_payload_checksum(self):
        raw = bk2(['|..|....S...|', '|..|....S...|', '|..|...R...A|', '|..|........|'])
        trace, receipt = movies.import_movie(BASE, raw, 'bk2')
        self.assertEqual(trace['inputs'], [[0, 8], [2, 129], [3, 0]])
        self.assertEqual(trace['frames'], 4)
        self.assertEqual(trace['rom_sha256'], rom.inspect(BASE).sha256)
        self.assertEqual(receipt['rom_checksum']['scope'], 'prg+chr')

    def test_fm2_controller_order_and_file_checksum(self):
        trace, receipt = movies.import_movie(BASE, fm2(['|0|R......A|........||', '|0|........|........||']), 'fm2')
        self.assertEqual(trace['inputs'], [[0, 129], [1, 0]])
        self.assertEqual(receipt['rom_checksum']['scope'], 'file')

    def test_reject_wrong_rom_saved_state_reset_and_player_two(self):
        cases = [
            ('bk2', bk2(['|..|........|'], digest='0' * 32), 'checksum mismatch'),
            ('bk2', bk2(['|..|........|'], extras={'CoreState.bin': b'test'}), 'clean power-on'),
            ('bk2', bk2(['|.R|........|']), 'Unsupported movie input'),
            ('fm2', fm2(['|0|........|.......A||']), 'Unsupported movie input'),
            ('fm2', fm2(['|1|........|........||']), 'Unsupported movie input'),
        ]
        for format_name, raw, error in cases:
            with self.subTest(format=format_name, error=error):
                with self.assertRaisesRegex(ForgeError, error):
                    movies.import_movie(BASE, raw, format_name)

    def test_audit_uses_emulator_evidence_and_exports_verified_replay(self):
        data = bk2(['|..|....S...|', '|..|........|', '|..|...R....|', '|..|........|'])
        checks = [{'frame': 2, 'label': 'Gameplay checkpoint', 'memory': [[5, 1]]}]
        with patch.object(mesen, 'run_script', return_value='MOVIE match 2\nQUALITY complete 3 1 1 0 3') as run:
            report = quality.audit_movie(BASE, data, 'bk2', first_frame=3, last_frame=3, checks=checks)
        self.assertIn('local movieChecks, movieProfile = {{2,{{5,1}}}}, nil', run.call_args[0][1])
        self.assertEqual(report['replay']['frames'], 3)
        self.assertEqual(report['replay']['inputs'], [[0, 8], [1, 0], [2, 128]])
        self.assertEqual(report['verification']['checks'], checks)
        with patch.object(mesen, 'run_script', return_value='MOVIE mismatch 2 5 0\nQUALITY complete 3 1 1 0 3'):
            with self.assertRaisesRegex(ForgeError, 'did not sync at frame 2'):
                quality.audit_movie(BASE, data, 'bk2', first_frame=3, last_frame=3, checks=checks)
        with self.assertRaisesRegex(ForgeError, 'no automatic movie checkpoint'):
            quality.audit_movie(BASE, data, 'bk2')

    def test_movie_frame_count_is_preserved_when_import_truncates(self):
        data = bk2(['|..|........|'] * (movies.MAX_REPLAY_FRAMES + 5))
        trace, receipt = movies.import_movie(BASE, data, 'bk2')
        self.assertEqual(receipt['movie_frames'], movies.MAX_REPLAY_FRAMES + 5)
        self.assertEqual(trace['frames'], movies.MAX_REPLAY_FRAMES)
