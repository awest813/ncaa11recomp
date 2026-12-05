#!/usr/bin/env python3
"""Recover FBS uniform choices from the audited US disc's EA DB8 tables."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import struct
import sys

from audit_ncaa_assets import Image
from match_ncaa_asset_captures import archive


def db_rows(data, table):
    if data[:8] != b'DB\x00\x08\x00\x00\x00\x00' or len(data) != struct.unpack_from('<I', data, 8)[0]:
        raise ValueError('Unsupported STRMDATA database')
    count = struct.unpack_from('<I', data, 16)[0]
    base = 28 + count * 8
    directory = dict(struct.iter_unpack('<4sI', data[24:base - 4]))
    start = base + directory[table]
    stride = struct.unpack_from('<I', data, start + 4)[0]
    capacity, used = struct.unpack_from('<HH', data, start + 16)
    descriptors = start + 36
    rows = descriptors + data[start + 24] * 16
    end = base + min((p for p in directory.values() if p > directory[table]), default=len(data) - base)
    if used != capacity or rows + used * stride > end:
        raise ValueError(f'Unexpected row layout in {table!r}')
    fields = list(struct.iter_unpack('<II4sI', data[descriptors:rows]))
    for i in range(used):
        record = data[rows + i * stride:rows + (i + 1) * stride]
        bits = int.from_bytes(record, 'little')
        values = {}
        for kind, offset, key, width in fields:
            if offset + width > stride * 8:
                raise ValueError('Field exceeds record')
            if kind == 0 and offset % 8 == width % 8 == 0:
                value = record[offset // 8:(offset + width) // 8].split(b'\0')[0].decode('latin1')
            elif kind == 3:
                value = (bits >> offset) & ((1 << width) - 1)
            else:
                raise ValueError(f'Unsupported field in {table!r}')
            values[key] = value
        yield values


def uniform_index(iso):
    disc = Image(iso)
    with disc.file:
        _, _, sector, size = disc.find('DATA/STRMDATA.DB')
        disc.file.seek(sector * 2048)
        data = disc.file.read(size)
        schools = {r[b'MCDI']: r[b'MCNm'] for r in db_rows(data, b'MCRD') if r[b'MCTp'] == 0}
        conferences = {r[b'TGID']: r[b'CGID'] for r in db_rows(data, b'TMOC')}
        ids = {r[b'UFID'] for r in db_rows(data, b'UNIF')}
        base, span, textures = archive(disc, 'DATA/UNIFORM.DAT')
        choices = ('Home', 'Away', 'Alternate H1', 'Alternate A2', 'Alternate H3', 'Alternate A4')
        records = []
        for r in db_rows(data, b'TUNI'):
            team, slot, choice = r[b'TOID'], r[b'UFID'], r[b'TUCO']
            if team not in conferences:
                continue
            entry = textures[slot]
            if slot not in ids or choice >= len(choices) or (entry['compression'], entry['decoded_bytes']) != (5, 375912):
                raise ValueError(f'Unsupported FBS uniform {slot}')
            stored = span.read(entry['offset'], entry['bytes'])
            records.append(dict(team=team, school=schools[team], conference=conferences[team],
                                choice=choice, variant=choices[choice], slot=slot, offset=base*2048+entry['offset'],
                                length=len(stored), sha256=hashlib.sha256(stored).hexdigest()))
        return sorted(records, key=lambda r: (r['school'].casefold(), r['choice']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('--format', choices=('csv', 'launcher'), default='csv')
    args = parser.parse_args()
    records = uniform_index(args.iso)
    if args.format == 'csv':
        writer = csv.DictWriter(sys.stdout, fieldnames=records[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)
    else:
        for r in records:
            label = json.dumps(f"{r['school']} · {r['variant']}", ensure_ascii=False)
            print(f"  {r['slot']}: [{r['offset']}, {r['length']}, '{r['sha256']}', {label}],")
