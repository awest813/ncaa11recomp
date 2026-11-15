#!/usr/bin/env python3
"""Discover pointer-only EE functions in repeated .text sections, excluding VU code."""
import argparse
from pathlib import Path
import struct
import subprocess
import tempfile


root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--recompiler', type=Path, default=root / 'build/tools/eerecomp')
args = parser.parse_args()


def fixture(order, empty):
    base, offset, shoff = 0x100000, 0x1000, 0x1800
    names = b'\0.text\0.vutext\0.shstrtab\0'
    sections = [(0, 0, 0, 0, 0, 0)]
    for address in order:
        sections.append((1, 1, 6, base + address, offset + address,
                         4 if address == 0x300 else 8))
    sections.append((7, 1, 6, base + 0x400, offset + 0x400, 8))
    if empty:
        sections.append((1, 1, 6, 0, 0, 0))
    sections.append((15, 3, 0, 0, 0x1700, len(names)))
    data = bytearray(shoff + len(sections) * 40)
    data[:7] = b'\x7fELF\x01\x01\x01'
    struct.pack_into('<HHIIIIIHHHHHH', data, 16, 2, 8, 1, base + 0x300,
                     52, shoff, 0, 52, 32, 1, 40, len(sections), len(sections) - 1)
    struct.pack_into('<8I', data, 52, 1, offset, base, base, 0x408, 0x800, 7, 16)
    # Invalid padding prevents unrelated speculative fallthrough through the
    # gaps from making an instruction-count check ambiguous.
    for at in range(offset, offset + 0x408, 4):
        struct.pack_into('<I', data, at, 1)
    # Pointer table: no direct call from the entry to the earlier functions.
    struct.pack_into('<3I', data, offset, base + 0x100, base + 0x200, base + 0x400)
    for address in (0x100, 0x200, 0x400):
        struct.pack_into('<2I', data, offset + address, 0x03e00008, 0)  # jr ra; nop
    struct.pack_into('<I', data, offset + 0x300, 0x0d)  # break
    data[0x1700:0x1700 + len(names)] = names
    for i, fields in enumerate(sections):
        struct.pack_into('<10I', data, shoff + i * 40, *fields, 0, 0, 4, 0)
    return data


with tempfile.TemporaryDirectory(prefix='ps2-text-ranges-') as temp:
    work = Path(temp)
    for i, (order, empty) in enumerate([
        ((0x100, 0x200, 0x300), False),
        ((0x300, 0x200, 0x100), False),
        ((0x100, 0x200, 0x300), True),
    ]):
        source = work / f'input-{i}.elf'
        source.write_bytes(fixture(order, empty))
        result = subprocess.run([str(args.recompiler.resolve()), str(source),
                                 '--out', str(work / f'generated-{i}')],
                                check=True, capture_output=True, text=True)
        # Two earlier functions plus the entry. The VU section and BSS must
        # not become extra EE functions merely because they decode as MIPS.
        assert 'code 5 instructions' in result.stdout, result.stdout
print('Repeated text section discovery regression passed')
