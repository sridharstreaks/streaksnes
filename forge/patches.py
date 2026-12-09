"""Common patch entry points for NES cartridges and fwNES disks."""

from . import bps, fds, ips, rom
from .project import ForgeError


def image_kind(data):
    if data.startswith(b'NES\x1a'):
        rom.inspect(data)
        return 'nes'
    fds.inspect(data)
    return 'fds'


def create(source, target, format_name='bps'):
    if image_kind(source) != image_kind(target):
        raise ForgeError('Choose two cartridge files or two disk images.')
    if format_name == 'bps':
        return bps.create(source, target)
    if format_name == 'ips':
        return ips.create(source, target)
    raise ForgeError('Patch format must be BPS or IPS.')


def apply(source, patch):
    kind = image_kind(source)
    if patch.startswith(b'BPS1'):
        target, format_name = bps.apply(source, patch), 'bps'
    elif patch.startswith(ips.MAGIC):
        target, format_name = ips.apply(source, patch), 'ips'
    else:
        raise ForgeError('Expected a BPS or classic IPS patch.')
    if image_kind(target) != kind:
        raise ForgeError('The patch changed the image type.')
    return target, format_name
