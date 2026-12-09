"""Validate supported NES input movies and convert them to Studio replays."""

from base64 import b64decode
from binascii import Error as Base64Error
import hashlib
from io import BytesIO
import json
import re
from zipfile import BadZipFile, ZipFile

from . import rom
from .project import ForgeError

MAX_MOVIE = 2 * 1024 * 1024
MAX_REPLAY_FRAMES = 36000
MAX_CHECKPOINTS = 16
BK2_KEY = 'LogKey:#Power|Reset|#P1 Up|P1 Down|P1 Left|P1 Right|P1 Start|P1 Select|P1 B|P1 A|'


def header(lines, keys):
    result = {}
    for line in lines:
        key, _, value = line.partition(' ')
        if key in keys:
            if key in result or not value.strip():
                raise ForgeError(f'Movie header has an invalid or repeated {key} field.')
            result[key] = value.strip()
    return result


def checksum(binary, cart, value, algorithm):
    if not re.fullmatch(r'[0-9a-fA-F]{32}' if algorithm == 'md5' else r'[0-9a-fA-F]{40}', value):
        raise ForgeError('The movie needs a valid MD5 or SHA-1 ROM checksum.')
    payload = binary[cart.prg_offset:cart.chr_offset + cart.chr_bytes]
    for scope, source in (('file', binary), ('prg+chr', payload)):
        if hashlib.new(algorithm, source, usedforsecurity=False).hexdigest() == value.lower():
            return {'algorithm': algorithm, 'value': value.lower(), 'scope': scope}
    raise ForgeError('Movie ROM checksum mismatch. Open the exact ROM revision used for recording.')


def zip_text(archive, name, limit):
    try:
        item = archive.getinfo(name)
    except KeyError as error:
        raise ForgeError(f'BK2 is missing {name}.') from error
    if item.file_size > limit:
        raise ForgeError(f'BK2 {name} exceeds the import limit.')
    return archive.read(item).decode('utf-8-sig')


def bk2_input(raw, binary, cart):
    try:
        with ZipFile(BytesIO(raw)) as archive:
            entries = archive.namelist()
            if len(entries) > 32 or len(set(entries)) != len(entries):
                raise ForgeError('BK2 contains too many or duplicate archive entries.')
            if any(name.casefold().startswith(('corestate', 'saveram')) for name in entries):
                raise ForgeError('BK2 imports require a clean power-on movie.')
            meta = header(zip_text(archive, 'Header.txt', 16384).splitlines(),
                          {'Platform', 'Core', 'emuVersion', 'MD5', 'SHA1', 'PAL',
                           'StartsFromSavestate', 'StartsFromSaveRam'})
            if (meta.get('Platform') != 'NES' or meta.get('PAL', '0') != '0'
                    or any(meta.get(key, '0').lower() not in ('0', 'false')
                           for key in ('StartsFromSavestate', 'StartsFromSaveRam'))):
                raise ForgeError('Use a power-on NTSC NES movie without a saved state.')
            hashes = [checksum(binary, cart, meta[key], 'md5' if len(meta[key]) == 32 else algo)
                      for key, algo in (('MD5', 'md5'), ('SHA1', 'sha1')) if key in meta]
            if not hashes:
                raise ForgeError('BK2 must include an MD5 or SHA-1 ROM checksum.')
            settings = json.loads(zip_text(archive, 'SyncSettings.json', 16384))
            settings = settings.get('o', settings) if isinstance(settings, dict) else {}
            controls = settings.get('Controls') if isinstance(settings, dict) else None
            if (not isinstance(controls, dict) or controls.get('Famicom') is not False
                    or controls.get('NesLeftPort') != 'ControllerNES'
                    or controls.get('NesRightPort') != 'UnpluggedNES'
                    or controls.get('FamicomExpPort') != 'UnpluggedFam'
                    or settings.get('RegionOverride', 0) != 0
                    or settings.get('InitialWRamStatePattern') not in (None, [])
                    or settings.get('BoardProperties') not in (None, {})):
                raise ForgeError('Use standard NesHawk settings and one NES gamepad.')
            if meta.get('Core') != 'NesHawk':
                raise ForgeError('BK2 import currently supports the NesHawk core.')
            lines = zip_text(archive, 'Input Log.txt', MAX_MOVIE).splitlines()
    except (BadZipFile, UnicodeError, json.JSONDecodeError, RuntimeError, NotImplementedError) as error:
        raise ForgeError('Could not read the BK2 movie archive.') from error
    lines = [line for line in lines if line]
    if len(lines) < 4 or lines[:2] != ['[Input]', BK2_KEY] or lines[-1] != '[/Input]':
        raise ForgeError('BK2 input log must use the single-controller NES layout.')
    fields = {'format': 'bk2', 'core': meta['Core'], 'emulator_version': meta.get('emuVersion'),
              'rom_checksum': hashes[0]}
    return fields, lines[2:-1], re.compile(r'\|\.\.\|([.UDLRSTBA]{8})\|'), (16, 32, 64, 128, 8, 4, 2, 1)


def fm2_input(raw, binary, cart):
    try:
        lines = raw.decode('utf-8-sig').splitlines()
    except UnicodeError as error:
        raise ForgeError('Use a text FM2 movie.') from error
    start = next((index for index, line in enumerate(lines) if line.startswith('|')), len(lines))
    meta = header(lines[:start], {'version', 'emuVersion', 'palFlag', 'binary', 'fourscore',
                                  'port0', 'port1', 'port2', 'FDS', 'savestate', 'saveram',
                                  'romChecksum', 'length'})
    if (meta.get('version') != '3' or meta.get('port0') != '1'
            or meta.get('port1', '0') not in ('0', '1') or meta.get('port2', '0') != '0'
            or any(meta.get(key, '0') != '0' for key in ('palFlag', 'binary', 'fourscore', 'FDS'))
            or 'savestate' in meta or 'saveram' in meta):
        raise ForgeError('Use a power-on text FM2 with NTSC timing and one active gamepad.')
    encoded = meta.get('romChecksum', '')
    try:
        if encoded.startswith('0x'):
            decoded = bytes.fromhex(encoded[2:])
        else:
            decoded = b64decode(encoded.removeprefix('base64:'), validate=True)
        digest = decoded.hex() if len(decoded) == 16 else decoded.decode('ascii')
    except (ValueError, Base64Error) as error:
        raise ForgeError('FM2 has an invalid ROM checksum.') from error
    matched = checksum(binary, cart, digest, 'md5')
    rows = lines[start:]
    if 'length' in meta and meta['length'] != '-1':
        length = meta['length']
        if not re.fullmatch(r'[0-9]{1,7}', length) or int(length) > len(rows):
            raise ForgeError('FM2 input log is shorter than its declared length.')
        rows = rows[:int(length)]
    player_two = r'[. ]{8}' if meta.get('port1') == '1' else ''
    fields = {'format': 'fm2', 'core': 'FCEUX', 'emulator_version': meta.get('emuVersion'),
              'rom_checksum': matched}
    return fields, rows, re.compile(rf'\|0\|([. RLDUTSBA]{{8}})\|{player_two}\|\|'), (128, 64, 32, 16, 8, 4, 2, 1)


def import_movie(binary, raw, format_name):
    if not 0 < len(raw) <= MAX_MOVIE:
        raise ForgeError('Choose a movie no larger than 2 MiB.')
    cart = rom.inspect(binary)
    timing = binary[12] & 3 if cart.format == 'NES 2.0' else binary[9] & 1 if cart.format == 'iNES' else 0
    if cart.has_trainer or timing:
        raise ForgeError('Movie import requires an NTSC NES cartridge without a trainer.')
    if format_name not in ('bk2', 'fm2'):
        raise ForgeError('Choose a BK2 or FM2 movie.')
    parse = bk2_input if format_name == 'bk2' else fm2_input
    fields, rows, pattern, masks = parse(raw, binary, cart)
    if not rows:
        raise ForgeError('The movie has no input frames.')
    current, inputs = 0, []
    for frame, line in enumerate(rows):
        match = pattern.fullmatch(line)
        if match is None:
            raise ForgeError(f'Unsupported movie input at frame {frame}. Power, reset and extra devices are unsupported.')
        mask = sum(bit for button, bit in zip(match[1], masks) if button not in ('.', ' '))
        if frame < MAX_REPLAY_FRAMES and mask != current:
            inputs.append([frame, mask])
            current = mask
    frames = min(MAX_REPLAY_FRAMES, len(rows))
    fields.update(movie_frames=len(rows), replay_frames=frames, sha256=hashlib.sha256(raw).hexdigest())
    return {'version': 2, 'rom_sha256': cart.sha256, 'frames': frames, 'inputs': inputs, 'checks': []}, fields


def checkpoints(raw, last):
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_CHECKPOINTS:
        raise ForgeError('Supply an array of 1–16 RAM checkpoints.')
    previous = 0
    for check in raw:
        if not isinstance(check, dict) or set(check) != {'frame', 'label', 'memory'}:
            raise ForgeError('Each movie checkpoint needs frame, label and memory.')
        frame, label, pairs = check['frame'], check['label'], check['memory']
        if (type(frame) is not int or not previous < frame <= last or not isinstance(label, str)
                or not label.strip() or len(label) > 160 or not isinstance(pairs, list) or not 1 <= len(pairs) <= 32
                or any(not isinstance(pair, list) or len(pair) != 2 or type(pair[0]) is not int or not 0 <= pair[0] < 2048
                       or type(pair[1]) is not int or not 0 <= pair[1] <= 255 for pair in pairs)
                or len({pair[0] for pair in pairs}) != len(pairs)):
            raise ForgeError('Use increasing checkpoint frames through the audit endpoint and distinct internal RAM byte values.')
        previous = frame
    return raw
