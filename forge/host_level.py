"""Compile an original tile-map scene that uses a host cartridge's resident CHR."""

from dataclasses import dataclass
import re

from . import asm, build, embedded
from .project import CELLS, WIDTH, ForgeError, fields


def bytes_list(value, count, maximum):
    return isinstance(value, list) and len(value) == count and all(
        type(item) is int and 0 <= item <= maximum for item in value)


@dataclass(frozen=True)
class ResidentArt:
    font: dict
    metatiles: dict
    palette: list
    player_tile: int
    patrol_tile: int
    control: int
    scratch: int
    room_ram: int
    restore: int | None

    def zero_page(self, source):
        names = {'00': self.scratch, '01': self.scratch + 1, '03': self.scratch + 2}
        return re.sub(r'\$(00|01|03)(?![0-9a-fA-F])',
                      lambda match: f'${names[match[1]]:02x}', source)

    def room_runtime(self, source):
        source = re.sub(r'\$074([0-9a-b])(?![0-9a-f])',
                        lambda match: f'${self.room_ram + int(match[1], 16):04x}', source)
        return (self.zero_page(source)
                .replace('ldx #17', f'ldx #{self.player_tile}')
                .replace('ldx #23', f'ldx #{self.patrol_tile}')
                .replace('lda #1\n    sta $2007', f'lda #{self.metatiles["."][0][0]}\n    sta $2007')
                .replace('sta $2005\n    sta $2000', f'sta $2005\n    lda #{self.control}\n    sta $2000'))


def read_art(spec):
    fields(spec, 'font metatiles palette player_tile patrol_tile background_table sprite_table '
                 'mirroring scratch room_ram restore_ppuctrl', 'Resident art and memory profile')
    font, metatiles, palette = (spec[key] for key in ('font', 'metatiles', 'palette'))
    if (not isinstance(font, dict) or ' ' not in font
            or any(not isinstance(key, str) or len(key) != 1 for key in font)
            or not bytes_list(list(font.values()), len(font), 255)
            or not isinstance(metatiles, dict) or set(metatiles) != set(CELLS)
            or not bytes_list(palette, 32, 63)):
        raise ForgeError('Supply a resident font, six metatiles and 32 NES palette indices.')
    tiles = {}
    for cell, entry in metatiles.items():
        fields(entry, 'tiles palette', 'Metatile')
        if not bytes_list(entry['tiles'], 4, 255) or type(entry['palette']) is not int or not 0 <= entry['palette'] <= 3:
            raise ForgeError('Metatiles need four resident tile indices and palette 0–3.')
        tiles[cell] = entry['tiles'], entry['palette']
    if tiles['*'][0][1:] != tiles['.'][0][1:] or tiles['*'][1] != tiles['.'][1]:
        raise ForgeError('The core may change only the upper-left tile of the floor metatile.')
    player, patrol, background, sprites, scratch, room_ram, restore = (
        spec[key] for key in ('player_tile', 'patrol_tile', 'background_table', 'sprite_table',
                              'scratch', 'room_ram', 'restore_ppuctrl'))
    if (not bytes_list([player, patrol], 2, 255) or not bytes_list([background, sprites], 2, 1)
            or spec['mirroring'] not in ('horizontal', 'vertical')
            or type(scratch) is not int or not 0 <= scratch <= 0xfd
            or type(room_ram) is not int or not 0x200 <= room_ram <= 0x7f4
            or (restore is not None and (type(restore) is not int or not 0 <= restore < 0x800
                                         or 0x100 <= restore < 0x200
                                         or scratch <= restore < scratch + 3
                                         or room_ram <= restore < room_ram + 12))):
        raise ForgeError('Use reviewed CHR tables, mirroring and non-overlapping internal RAM.')
    return ResidentArt(font, tiles, palette, player, patrol, background * 16 + sprites * 8,
                       scratch, room_ram, restore)


def compile_scene(spec, origin):
    fields(spec, 'art project', 'Host level')
    art, project = read_art(spec['art']), spec['project']
    if not isinstance(project, dict) or not isinstance(project.get('rooms'), list):
        raise ForgeError('Supply an embedded room project.')
    for room in project['rooms']:
        rows = room.get('map') if isinstance(room, dict) else None
        if (spec['art']['mirroring'] != 'vertical' and isinstance(rows, list)
                and rows and isinstance(rows[0], str) and len(rows[0]) > WIDTH):
            raise ForgeError('Wide host scenes require reviewed vertical mirroring.')
    result = embedded.stage_result(project)
    if result and (art.room_ram <= result['address'] < art.room_ram + 12
                   or art.scratch <= result['address'] < art.scratch + 3 or result['address'] == art.restore):
        raise ForgeError('The stage result must use a separate host RAM byte.')
    restore = '' if art.restore is None else f'bit $2002\nlda ${art.restore:04x}\nsta $2000'
    wrapper = f'lda #{art.control}\nsta $2000\njsr {{entry}}\n{restore}\nrts'
    prefix = len(asm.assemble(wrapper.format(entry='$8000'), origin=origin).code)
    helper_source = art.zero_page(embedded.source('ppu.asm')).partition('scene_palette:')[0]
    helper_source = helper_source.replace('lda #0\n    sta $2000\n    sta $2005',
                                         f'lda #{art.control}\n    sta $2000\n    lda #0\n    sta $2005')
    helper = asm.assemble(helper_source + build.byte_list('scene_palette', art.palette),
                          origin=origin + prefix, prefer_zero_page=False)
    entry = origin + prefix + len(helper.code)
    try:
        level, _ = embedded.stage_program(project, helper.symbols, origin=entry, art=art)
    except KeyError as error:
        raise ForgeError(f'The resident font has no tile for {error.args[0]!r}.') from error
    return asm.assemble(wrapper.format(entry=f'${entry:04x}'), origin=origin).code + helper.code + level
