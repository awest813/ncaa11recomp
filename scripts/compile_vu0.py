#!/usr/bin/env python3
"""Compile VU0 blocks from local snapshots or the NCAA 11 disc executable."""

import argparse
import hashlib
import struct
from pathlib import Path


def uses_supported_lower(lo):
    major = lo >> 25
    if major != 0x40:
        return major in (0x00, 0x01, 0x08)
    function = lo & 63
    if function < 0x3C:
        return function in (0x30, 0x31, 0x32, 0x34, 0x35)
    extended = ((lo >> 6) & 31) * 4 + (lo & 3)
    return extended in (0x30, 0x31, 0x3C)


def writes_broadcast_arithmetic_flags(hi):
    # ADDbc, SUBbc, MADDbc, MSUBbc and their accumulator forms always
    # write MAC, including when the register destination is VF0.
    funct = hi & 63
    if funct >= 0x3C:
        funct = ((hi >> 6) & 31) * 4 + (funct & 3)
    return funct < 0x10


def decode_block(code, entry):
    if len(code) != 4096 or entry % 8 or not 0 <= entry < len(code):
        raise ValueError('expected a 4096-byte capture with an aligned entry suffix')
    pairs = []
    ending = False
    for offset in range(entry, len(code), 8):
        lo, hi = struct.unpack_from('<II', code, offset)
        if not hi & 0x80000000 and not uses_supported_lower(lo):
            raise ValueError(f'unsupported lower opcode at {offset:04X}')
        pairs.append((lo, hi))
        if ending:
            return entry, code[entry:offset + 8], pairs
        ending = bool(hi & 0x40000000)
    raise ValueError('program did not end before the end of code memory')


def read_block(path):
    return decode_block(path.read_bytes(), int(path.stem.rsplit('_', 1)[-1], 16))


def ncaa11_blocks(path, skip_unknown):
    elf = path.read_bytes()
    if hashlib.sha256(elf).hexdigest() != 'cc516371eba116f2e3fc39760980814b5be807ef828a3d4cca525349b87b9cdb':
        if skip_unknown:
            return []
        raise ValueError('unrecognized NCAA 11 executable revision')
    # The recorded overlay maps VU0 code address zero to this ELF file offset.
    image = elf[0x4B9D90:0x4B9D90 + 4096]
    return [decode_block(image, entry) for entry in (0x02F8, 0x01E8)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('header', type=Path)
    parser.add_argument('captures', type=Path, nargs='*')
    parser.add_argument('--ncaa11-elf', type=Path, help='Extract the two profiled blocks from the US disc executable')
    parser.add_argument('--skip-unknown-elf', action='store_true',
                        help='Return success without printing a header path for other executable revisions')
    args = parser.parse_args()
    if bool(args.captures) == bool(args.ncaa11_elf):
        parser.error('supply either snapshots or --ncaa11-elf')
    try:
        blocks = ncaa11_blocks(args.ncaa11_elf, args.skip_unknown_elf) if args.ncaa11_elf else [read_block(path) for path in args.captures]
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if not blocks:
        return
    functions = ['// Generated from local game microcode. Keep this file out of source control.', '']
    table = ['static const Vu0Block kVu0Blocks[] = {']
    for index, (entry, code, pairs) in enumerate(blocks):
        functions.append(f'constexpr std::uint8_t kVu0Code{index}[] = {{')
        for offset in range(0, len(code), 16):
            values = ', '.join(f'0x{value:02X}' for value in code[offset:offset + 16])
            functions.append(f'    {values},')
        functions.extend(['};', '', f'void vu0_block_{index}(Unit &unit) {{'])
        last_writer = max((i for i, (_, hi) in enumerate(pairs) if writes_broadcast_arithmetic_flags(hi)), default=-1)
        for i, (lo, hi) in enumerate(pairs):
            later_writes_mac = ', true' if i < last_writer else ''
            functions.append(f'    vu0_pair<0x{lo:08X}u, 0x{hi:08X}u{later_writes_mac}>(unit);')
        functions.extend(['}', ''])
        table.append(f'    {{0x{entry:04X}u, kVu0Code{index}, sizeof kVu0Code{index}, vu0_block_{index}}},')
    table.extend(['};', ''])
    source = '\n'.join(functions + table)
    if not args.header.exists() or args.header.read_text(encoding='utf-8') != source:
        args.header.write_text(source, encoding='utf-8')
    print(args.header.resolve())


if __name__ == '__main__':
    main()
