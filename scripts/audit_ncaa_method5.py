#!/usr/bin/env python3
"""Decode the NCAA 11 logo and uniform archives into local metadata tables."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import struct

from audit_ncaa_assets import Image, Span, mmap_descriptors, terf_records, u32
from ea_madden import decode_method5


CONTAINERS = ('DATA/UIS_TMLO.DAT', 'DATA/UNIFORM.DAT')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def mmap_group_names(data, groups):
    start, end = u32(data, 32), u32(data, 20)
    if not 40 <= start <= start + groups * 16 <= end <= len(data):
        raise ValueError('MMAP name table exceeds record bounds')
    names = []
    for at in range(start, start + groups * 16, 16):
        raw = data[at:at + 16]
        name = raw.rstrip(b'\0')
        if not re.fullmatch(rb'[A-Za-z0-9_]*', name):
            raise ValueError('unsupported MMAP group name')
        names.append(name.decode('ascii'))
    return '|'.join(names)


def palette_only_count(data):
    """Validate the observed MMAP v2 variant with palettes and zero images."""
    if len(data) < 40 or data[:12] != b'MMAP\x02\x00\x00\x00\x00\x01\x02\x03':
        return 0
    groups, images, count, end, image_table, table, footer = struct.unpack_from('<HHIIIII', data, 12)
    if images or image_table or groups != 1 or not 0 < count <= 256:
        return 0
    cursor = table + count * 12
    if not 40 <= table <= cursor <= footer <= end <= len(data):
        raise ValueError('MMAP palette table exceeds record bounds')
    for at in range(table, table + count * 12, 12):
        flags, mode, size, offset = struct.unpack_from('<HHII', data, at)
        if ((flags, size) not in ((0, 64), (1, 1024)) or mode != 3
                or not cursor <= offset < offset + size <= footer):
            raise ValueError('invalid MMAP palette descriptor')
        cursor = offset + size
    return count


def audit(iso, output, reference=None):
    hashes = {}
    if reference:
        with reference.open(newline='') as source:
            for row in csv.DictReader(source):
                hashes[row['container'], int(row['record'])] = row['decoded_sha256']
    output.mkdir(parents=True, exist_ok=True)
    image = Image(iso)
    summary = {}
    with image.file, (output / 'method5-records.csv').open('w', newline='') as parents, (
            output / 'method5-mmap.csv').open('w', newline='') as children:
        records = csv.writer(parents)
        records.writerow(('container', 'layer', 'record', 'offset', 'stored_bytes', 'stored_sha256',
                          'expected_decoded_bytes', 'decoded_sha256', 'reference_match',
                          'mmap_groups', 'mmap_group_names', 'mmap_descriptors',
                          'palette_only_entries', 'note'))
        descriptors = csv.writer(children)
        descriptors.writerow(('container', 'layer', 'record', 'decoded_sha256', 'descriptor',
                              'width', 'height', 'flags_raw', 'mode_raw', 'bytes', 'offset',
                              'payload_sha256'))
        for name in CONTAINERS:
            entry = image.find(name)
            if entry is None:
                raise ValueError(f'missing ISO file {name}')
            _, layer, sector, size = entry
            archive = Span(image.file, sector * 2048, size)
            counts = dict(method5_records=0, decoded=0, reference_matches=0,
                          mmap_records=0, mmap_descriptors=0, palette_only_records=0,
                          palette_only_entries=0, empty_slots=0)
            for record in terf_records(archive)[0]:
                if not record['bytes']:
                    counts['empty_slots'] += 1
                    continue
                if record['compression'] != 5:
                    raise ValueError(f'{name} contains an unexpected nonempty TERF method')
                counts['method5_records'] += 1
                slot, offset, encoded_bytes, decoded_bytes = (
                    record[key] for key in ('index', 'offset', 'bytes', 'decoded_bytes'))
                encoded = archive.read(offset, encoded_bytes)
                row = (name, layer.index, slot, offset, encoded_bytes, sha(encoded), decoded_bytes)
                try:
                    decoded = decode_method5(encoded, decoded_bytes)
                except ValueError as error:
                    records.writerow((*row, '', '', '', '', '', '', str(error)))
                    continue
                counts['decoded'] += 1
                fingerprint = sha(decoded)
                match = ''
                if reference:
                    match = 'yes' if hashes.get((name, slot)) == fingerprint else 'no'
                    counts['reference_matches'] += match == 'yes'
                row += (fingerprint, match)
                payload = Span(io.BytesIO(decoded), 0, len(decoded))
                try:
                    palettes = palette_only_count(decoded)
                    if palettes:
                        groups, entries = 1, []
                    else:
                        groups, entries = mmap_descriptors(payload, dict(offset=0, bytes=len(decoded)))
                    names = mmap_group_names(decoded, groups)
                except ValueError as error:
                    records.writerow((*row, '', '', '', '', str(error)))
                    continue
                records.writerow((*row, groups, names, len(entries), palettes, ''))
                counts['mmap_records'] += 1
                counts['mmap_descriptors'] += len(entries)
                counts['palette_only_records'] += bool(palettes)
                counts['palette_only_entries'] += palettes
                for index, entry in enumerate(entries):
                    size, at = entry[-2:]
                    descriptors.writerow((name, layer.index, slot, fingerprint, index, *entry,
                                          sha(payload.read(at, size))))
            summary[name] = counts
            print(name, counts, flush=True)
    (output / 'method5-summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    return all(counts['mmap_records'] == counts['decoded'] == counts['method5_records'] and
               (reference is None or counts['reference_matches'] == counts['decoded'])
               for counts in summary.values())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('output_dir', type=Path)
    parser.add_argument('--reference', type=Path, help='CSV with container, record and decoded_sha256')
    args = parser.parse_args()
    raise SystemExit(0 if audit(args.iso, args.output_dir, args.reference) else 1)
