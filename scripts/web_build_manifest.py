#!/usr/bin/env python3
"""Write fingerprints for an ISO-supplied executable, without bundling it."""
import hashlib
import json
from pathlib import Path
import sys
import zlib


def main():
    elf, output = map(Path, sys.argv[1:])
    data = elf.read_bytes()
    if data[:6] != b'\x7fELF\x01\x01' or data[18:20] != b'\x08\x00':
        raise SystemExit('Expected a little-endian MIPS ELF32 executable')
    text = json.dumps(dict(isoBoot=True, elfBytes=len(data),
                           elfSha256=hashlib.sha256(data).hexdigest(),
                           elfChecksum=zlib.crc32(data)), separators=(',', ':')) + '\n'
    if not output.exists() or output.read_text() != text:
        output.write_text(text)


if __name__ == '__main__':
    main()
