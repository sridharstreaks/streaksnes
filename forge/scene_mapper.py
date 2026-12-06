"""Install reviewed scenes using the PRG windows of supported cartridges."""

from . import asm, prg, rom, uxrom
from .project import ForgeError, fields

BASE_FIELDS = 'source_sha256 site original cave resume_bank'


def entry_address(mapper):
    if mapper not in (1, 2, 4):
        raise ForgeError('Scene installation supports iNES mappers 1, 2 and 4.')
    return 0xa000 if mapper == 4 else 0x8000


def mmc1_write(bank, port=0xe000):
    # Only call in reviewed mode 3 at a serial transaction boundary. The
    # control reset forces mode 3 and preserves mirroring and CHR mode bits.
    store = f'sta ${port:04x}'
    return '\n'.join(('lda #$80', store, f'lda #{bank}', store, *(f'lsr a\n{store}',) * 4))


def mmc3_write(selector, bank):
    return f'lda #{(selector & 0xc0) | 7}\nsta $8000\nlda #{bank}\nsta $8001'


def install(binary, program, profile):
    cart = rom.inspect(binary)
    mapper = cart.mapper
    entry = entry_address(mapper)
    if mapper == 2:
        return uxrom.install_scene(binary, program, profile)
    extra = 'prg_ram_disabled' if mapper == 1 else 'bank_select'
    padding = ' cave_fill' if isinstance(profile, dict) and 'cave_fill' in profile else ''
    fields(profile, f'{BASE_FIELDS} {extra}{padding}', 'MMC integration profile')
    if profile['source_sha256'] != cart.sha256:
        raise ForgeError('The integration profile was reviewed for a different ROM revision.')
    standard_header = cart.format == 'iNES' or (
        cart.format == 'NES 2.0' and cart.submapper == 0 and binary[9] & 15 == 0)
    if not standard_header or cart.has_trainer or cart.trailing_bytes:
        raise ForgeError('MMC scene installation requires a clean standard iNES or linear NES 2.0 cartridge.')
    size, fixed_banks, max_banks = (0x4000, 1, 16) if mapper == 1 else (0x2000, 2, 64)
    banks = cart.prg_bytes // size
    if (banks < 2 * fixed_banks or banks * 2 > max_banks or banks & (banks - 1)
            or banks * size != cart.prg_bytes or not 1 <= len(program) <= size):
        raise ForgeError('The scene must fit one bank and the cartridge must have supported expansion headroom.')
    window = 0x10000 - size
    site, original, cave, resume = (profile[key] for key in ('site', 'original', 'cave', 'resume_bank'))
    if not (type(resume) is int and 0 <= resume < banks
            and type(original) is int and 0x8000 <= original < 0xfffa
            and all(type(address) is int and window <= address < 0xfffa for address in (site, cave))):
        raise ForgeError('The integration needs fixed-window addresses and a known original bank.')
    if mapper == 1:
        if type(profile[extra]) is not bool:
            raise ForgeError('Set the reviewed MMC1 PRG RAM disable flag.')
        flag = 0x10 if profile[extra] else 0
        switch, restore = mmc1_write(banks | flag), mmc1_write(resume | flag)
    else:
        selector = profile[extra]
        if type(selector) is not int or not 0 <= selector <= 255:
            raise ForgeError('Set the last reviewed MMC3 bank-select register byte.')
        switch = mmc3_write(selector, banks)
        restore = mmc3_write(selector, resume) + f'\nlda #{selector}\nsta $8000'
    header = bytearray(binary[:cart.prg_offset])
    header[4] *= 2
    old_prg = prg.prg_bytes(binary, cart)
    fixed = old_prg[-fixed_banks * size:]
    target = bytes(header) + old_prg + program.ljust(len(old_prg) - len(fixed), b'\xff') + fixed + binary[cart.chr_offset:]
    trampoline = asm.assemble(f'''
        php
        pha
        txa
        pha
        tya
        pha
        {switch}
        jsr ${entry:04x}
        {restore}
        pla
        tay
        pla
        tax
        pla
        plp
        jmp ${original:04x}
    ''', origin=cave).code
    return prg.install_fixed_call(target, window=window, source_sha256=rom.inspect(target).sha256, site=site,
                                  original=original, cave=cave, trampoline=trampoline, cave_fill=profile.get('cave_fill', 255))
