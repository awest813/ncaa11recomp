"""Bounded offline decoder for the observed EA Madden TERF method 5 blocks."""

class Bits:
    def __init__(self, data):
        self.data = data
        self.pending = 0
        self.value = 0
        self.byte = 0

    def peek(self, count):
        while self.pending < count and self.byte < len(self.data):
            self.value = (self.value << 8) | self.data[self.byte]
            self.pending += 8
            self.byte += 1
        if self.pending < count:
            return self.value << (count - self.pending)
        return self.value >> (self.pending - count)

    def consume(self, count):
        if count > self.pending:
            raise ValueError('truncated method 5 stream')
        self.pending -= count
        self.value &= (1 << self.pending) - 1

    def read(self, count):
        value = self.peek(count)
        self.consume(count)
        return value


def huffman(lengths):
    width = max(lengths)
    if not width:
        return None
    counts = [0] * (width + 1)
    for length in lengths:
        if length:
            counts[length] += 1
    code, next_codes = 0, [0]
    for length in range(1, width + 1):
        code = (code + counts[length - 1]) << 1
        if code + counts[length] > 1 << length:
            raise ValueError('oversubscribed method 5 Huffman table')
        next_codes.append(code)
    table = [None] * (1 << width)
    for symbol, length in enumerate(lengths):
        if length:
            repeat = 1 << (width - length)
            start = next_codes[length] * repeat
            table[start:start + repeat] = [(symbol, length)] * repeat
            next_codes[length] += 1
    return width, table


def symbol(bits, tree):
    if tree is None:
        raise ValueError('missing method 5 Huffman table')
    width, table = tree
    entry = table[bits.peek(width)]
    if entry is None:
        raise ValueError('invalid method 5 Huffman code')
    value, length = entry
    bits.consume(length)
    return value


LENGTH_BASE = (3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31,
               35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227)
LENGTH_BITS = (0,) * 8 + (1,) * 4 + (2,) * 4 + (3,) * 4 + (4,) * 4 + (5,) * 3 + (0,)


def decode_method5(data, size, *, prefix=None):
    """Decode mode-zero Huffman/LZ blocks and check the TERF COMP output size."""
    if not 0 < size <= 64 * 1024 * 1024:
        raise ValueError('method 5 output size is out of range')
    if prefix is not None and not 0 < prefix <= size:
        raise ValueError("invalid method 5 prefix length")
    bits = Bits(data)
    output = bytearray()
    while True:
        if bits.read(1):
            raise ValueError('unsupported method 5 block mode 1')
        main = huffman([bits.read(4) for _ in range(285)])
        distances = huffman([bits.read(4) for _ in range(30)])
        while True:
            if prefix is not None and len(output) >= prefix:
                return bytes(output[:prefix])
            value = symbol(bits, main)
            if value == 256:
                if len(output) == size:
                    return bytes(output)
                break
            if value < 256:
                if len(output) >= size:
                    raise ValueError('method 5 output exceeds COMP size')
                output.append(value)
                continue
            code = value - 257
            length = LENGTH_BASE[code] + bits.read(LENGTH_BITS[code])
            code = symbol(bits, distances)
            extra = max(0, code // 2 - 1)
            base = (2 + (code & 1)) << extra if code >= 4 else code
            distance = base + 1 + bits.read(extra)
            if len(output) + length > size:
                raise ValueError('method 5 match exceeds COMP size')
            start = len(output) - distance
            # The original 32 KiB history starts zero-filled. Repeated copies
            # may also refer to bytes produced by this same match.
            zero_prefix = bytes(max(0, min(length, -start)))
            pattern = zero_prefix + output[max(0, start):max(0, start + length)]
            output.extend((pattern * ((length + len(pattern) - 1) // len(pattern)))[:length])
