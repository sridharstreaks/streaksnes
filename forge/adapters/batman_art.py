"""Original patterned background tiles in an extension-only CHR bank."""

from ..project import ForgeError

THEMES = ('foundry', 'cistern', 'substation', 'rooftop')
HOOK_OFFSET = 0x1dfe4
CODE_OFFSET = 0x1f839
ORIGINAL = bytes.fromhex('85 c0 c8')
HOOK = bytes.fromhex('4c 39 f8')
# Assembled from examples/batman/generated-art.asm.
CODE = bytes.fromhex('2c 00 01 10 0b 09 80 85 c0 c8 a9 82 85 c1 c8 60 85 c0 c8 4c e7 df')
PANEL_TILES = (0x27, 0x28, 0x29, 0x2a, 0x2b, 0x37, 0x38, 0x39, 0x3a, 0x3b)


def panel(theme, index, x, y):
    if y in (0, 7) or x == 0:
        return 2 if y == 0 else 1
    if theme == 'foundry':
        return 2 + ((x + y + index) % 3 == 0) if (x - y - index) % 5 == 0 else x == 7
    if theme == 'cistern':
        return 3 if (x, y) in ((2, 2), (5, 5)) else int(x in (1, 6) or y in (2, 5))
    if theme == 'substation':
        return 3 if x == (index % 4) + 2 and y in (2, 4, 6) else int((x + index) % 3 == 0)
    return 3 if (x + index) % 5 == 0 and y == 2 else int(y in (2, 5) or x in (1, 6))


def pattern(rows):
    return bytes(sum(((pixel >> plane) & 1) << (7 - x) for x, pixel in enumerate(row))
                 for plane in range(2) for row in rows)


def decorate(chr_data, theme):
    bank = bytearray(chr_data)
    for index in PANEL_TILES:
        tile = pattern([[panel(theme, index, x, y) for x in range(8)] for y in range(8)])
        bank[index * 16:index * 16 + 16] = tile
    return bytes(bank)


def install(binary, cart, theme):
    target = bytearray(binary)
    target[5] *= 2
    at = cart.prg_offset + HOOK_OFFSET
    if target[at:at + len(ORIGINAL)] != ORIGINAL:
        raise ForgeError('The game’s background initialization bytes differ from the supported revision.')
    target[at:at + len(HOOK)] = HOOK
    at = cart.prg_offset + CODE_OFFSET
    if target[at:at + len(CODE)] != b'\xff' * len(CODE):
        raise ForgeError('The background loader would overlap other extension code.')
    target[at:at + len(CODE)] = CODE
    target.extend(decorate(binary[cart.chr_offset:], theme))
    return bytes(target)


def remove(binary, cart):
    """Restore the old layout for verification of the shared relay engine."""
    if cart.chr_bytes != 256 * 1024 or cart.trailing_bytes:
        return None
    chr_end = cart.chr_offset + cart.chr_bytes // 2
    art = binary[chr_end:]
    base = bytearray(binary[:chr_end])
    if not any(art == decorate(base[cart.chr_offset:], theme) for theme in THEMES):
        return None
    at = cart.prg_offset + HOOK_OFFSET
    code_at = cart.prg_offset + CODE_OFFSET
    if base[at:at + len(HOOK)] != HOOK or base[code_at:code_at + len(CODE)] != CODE:
        return None
    base[5] //= 2
    base[at:at + len(ORIGINAL)] = ORIGINAL
    base[code_at:code_at + len(CODE)] = b'\xff' * len(CODE)
    return bytes(base)
