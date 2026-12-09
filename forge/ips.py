"""Classic IPS import/export, including RLE and the optional size footer."""

from .project import ForgeError
from .rom import MAX_ROM

MAGIC = b'PATCH'
END = b'EOF'
RESERVED = int.from_bytes(END, 'big')


def create(source, target):
    if max(len(source), len(target)) > MAX_ROM:
        raise ForgeError('IPS inputs exceed the 8 MiB image limit.')
    output = bytearray(MAGIC)
    position = 0
    while position < len(target):
        if position < len(source) and source[position] == target[position]:
            position += 1
            continue
        start = position - 1 if position == RESERVED else position
        last_change = position
        while position < len(target) and position - start < 0xFFFF:
            if position >= len(source) or source[position] != target[position]:
                last_change = position
            elif position - last_change > 5:
                break
            position += 1
        position = last_change + 1
        output.extend(start.to_bytes(3, 'big') + (position - start).to_bytes(2, 'big'))
        output.extend(target[start:position])
    output.extend(END)
    if len(target) < len(source):
        output.extend(len(target).to_bytes(3, 'big'))
    return bytes(output)


def apply(source, patch):
    if not patch.startswith(MAGIC):
        raise ForgeError('Expected a classic IPS patch.')
    if len(source) > MAX_ROM:
        raise ForgeError('IPS source exceeds the 8 MiB image limit.')
    result = bytearray(source)
    pos = len(MAGIC)

    def take(length):
        nonlocal pos
        end = pos + length
        if end > len(patch):
            raise ForgeError('IPS record or footer is truncated.')
        chunk = patch[pos:end]
        pos = end
        return chunk

    while (address := take(3)) != END:
        offset = int.from_bytes(address, 'big')
        count = int.from_bytes(take(2), 'big')
        if count:
            payload = take(count)
        else:
            count = int.from_bytes(take(2), 'big')
            if not count:
                raise ForgeError('IPS run-length record is empty.')
            payload = take(1) * count
        end = offset + count
        if end > MAX_ROM:
            raise ForgeError('IPS target exceeds the 8 MiB image limit.')
        if len(result) < end:
            result.extend(bytes(end - len(result)))
        result[offset:end] = payload

    tail = patch[pos:]
    if len(tail) == 3:
        size = int.from_bytes(tail, 'big')
        if size > MAX_ROM:
            raise ForgeError('IPS target exceeds the 8 MiB image limit.')
        if size > len(result):
            result.extend(bytes(size - len(result)))
        else:
            del result[size:]
    elif tail:
        raise ForgeError('IPS has an invalid size footer.')
    return bytes(result)
