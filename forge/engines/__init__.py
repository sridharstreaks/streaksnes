"""Engine templates. Each genre pairs a 6502 runtime with its data layout."""

from . import platformer, room

ENGINES = {'room': room, 'platformer': platformer}


def get(name):
    if name not in ENGINES:
        from ..project import ForgeError
        raise ForgeError('Unknown engine. Choose room or platformer.')
    return ENGINES[name]
