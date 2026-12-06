"""Bank layout and guarded call hooks for the prototype's UxROM cartridges."""

from . import asm, prg, rom
from .project import ForgeError, fields

BANK = 0x4000
BANK_COUNTS = (2, 4, 8, 16)


def count(cart):
    banks = cart.prg_bytes // BANK
    if (cart.mapper != 2 or cart.format != 'iNES' or cart.has_trainer
            or cart.trailing_bytes or banks not in BANK_COUNTS or cart.prg_bytes != banks * BANK):
        raise ForgeError('Embedded stages require a clean iNES UxROM image with 2, 4, 8 or 16 PRG banks.')
    return banks


def address_to_offset(cart, address, *, bank=None):
    banks = count(cart)
    if type(address) is not int or not 0x8000 <= address <= 0xffff:
        raise ForgeError('UxROM CPU addresses must be in $8000–$FFFF.')
    if address >= 0xc000:
        return (banks - 1) * BANK + address - 0xc000
    if type(bank) is not int or not 0 <= bank < banks:
        raise ForgeError('The switchable window requires a resolved physical PRG bank.')
    return bank * BANK + address - 0x8000


def expand(binary, stage):
    cart = rom.inspect(binary)
    old_banks = count(cart)
    if old_banks == BANK_COUNTS[-1] or not 1 <= len(stage) <= BANK:
        raise ForgeError('The embedded stage must fit one bank and the cartridge must have expansion headroom.')
    new_banks = old_banks * 2
    header = bytearray(binary[:cart.prg_offset])
    header[4] = new_banks
    original = prg.prg_bytes(binary, cart)
    # Keep the old fixed bank at its old selectable index and at the new fixed end.
    slack = (new_banks - old_banks - 1) * BANK
    target = bytes(header) + original + stage.ljust(slack, b'\xff') + original[-BANK:] + binary[cart.chr_offset:]
    return target, old_banks


def bank_select_addresses(binary, cart, *, excluded=()):
    """Find exact ROM bytes suitable for bus-conflict-safe writes in the fixed bank."""
    limits = count(cart)
    start = cart.prg_offset + address_to_offset(cart, 0xc000)
    addresses = {}
    for index, value in enumerate(binary[start:cart.chr_offset - 6]):
        address = 0xc000 + index
        if value < limits and value not in addresses and all(not low <= address < high for low, high in excluded):
            addresses[value] = address
    return addresses


def install_scene(binary, program, profile):
    """Install a reviewed fixed-bank call for an RTS-terminated scene at $8000."""
    padding = ''.join(f' {key}' for key in ('cave_fill', 'hook') if isinstance(profile, dict) and key in profile)
    fields(profile, 'source_sha256 site original cave resume_bank' + padding, 'UxROM integration profile')
    cart = rom.inspect(binary)
    if profile['source_sha256'] != cart.sha256:
        raise ForgeError('The integration profile was reviewed for a different ROM revision.')
    resume, site, original, cave = (profile[key] for key in ('resume_bank', 'site', 'original', 'cave'))
    if not (type(resume) is int and 0 <= resume < count(cart)
            and type(original) is int and 0x8000 <= original < 0xfffa
            and all(type(address) is int and 0xc000 <= address < 0xfffa for address in (site, cave))):
        raise ForgeError('The integration needs fixed-window addresses and a known original bank.')
    expanded, stage_bank = expand(binary, program)
    expanded_cart = rom.inspect(expanded)
    selectors = bank_select_addresses(expanded, expanded_cart, excluded=((site, site + 3), (cave, cave + 256)))
    if stage_bank not in selectors or resume not in selectors:
        raise ForgeError('The fixed bank has no matching bus-conflict-safe selector bytes for this scene.')
    hook = profile.get('hook', 'jsr')
    tail = prg.transfer_tail(prg.prg_bytes(expanded, expanded_cart),
                             address_to_offset(expanded_cart, site), original, hook)
    trampoline = asm.assemble(f'''
        php
        pha
        txa
        pha
        tya
        pha
        lda #{stage_bank}
        sta ${selectors[stage_bank]:04x}
        jsr $8000
        lda #{resume}
        sta ${selectors[resume]:04x}
        pla
        tay
        pla
        tax
        pla
        plp
        {tail}
    ''', origin=cave).code
    return install_call(expanded, source_sha256=expanded_cart.sha256, site=site, original=original,
                        cave=cave, trampoline=trampoline, cave_fill=profile.get('cave_fill', 255), hook=hook)


def install_call(binary, *, source_sha256, site, original, cave, trampoline, cave_fill=255, hook='jsr'):
    count(rom.inspect(binary))
    return prg.install_fixed_call(binary, window=0xc000, source_sha256=source_sha256, site=site,
                                  original=original, cave=cave, trampoline=trampoline, cave_fill=cave_fill, hook=hook)
