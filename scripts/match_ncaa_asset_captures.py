#!/usr/bin/env python3
"""Match NCAA 11 GS RGB captures and CDVD reads to decoded archive records."""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re

from audit_ncaa_assets import Image, Span, terf_records
from ea_madden import decode_method5
from extract_ncaa_menu_background import decode_one_4bit, gs_rgb


def archive(image, name):
    entry = image.find(name)
    if entry is None:
        raise ValueError(f'missing ISO archive {name}')
    _, _, sector, size = entry
    span = Span(image.file, sector * 2048, size)
    return sector, span, terf_records(span)[0]


def logo_matches(image, captures):
    name = 'DATA/UIS_TMLO.DAT'
    _, span, records = archive(image, name)
    hits = defaultdict(list)
    for directory in captures:
        draws = directory / 'draws.tsv'
        if not draws.is_file():
            raise ValueError(f'missing draw trace in {directory}')
        for texture, draw in re.findall(r'^texture\t(\S+)\tdraw (\d+)$', draws.read_text(), re.M):
            path = directory / texture
            if not path.is_file():
                continue
            with path.open('rb') as stream:
                stream.readline()
                size = tuple(map(int, stream.readline().split()))
            if size == (128, 128) or size == (256, 256):
                fingerprint = hashlib.sha256(gs_rgb(path, *size)).digest()
                hits[size, fingerprint].append(dict(capture=directory.name, file=texture, draw=int(draw)))
    for record in records:
        if record['compression'] != 5 or not record['bytes']:
            continue
        source = span.read(record['offset'], record['bytes'])
        decoded = decode_method5(source, record['decoded_bytes'])
        try:
            width, height, pixels, _, _ = decode_one_4bit(decoded)
        except ValueError:
            continue
        rgb = b''.join(pixels[k:k + 3] for k in range(0, len(pixels), 4))
        fingerprint = hashlib.sha256(rgb).digest()
        for hit in hits[(width, height), fingerprint]:
            yield dict(container=name, slot=record['index'], rgb_sha256=fingerprint.hex(),
                       decoded_sha256=hashlib.sha256(decoded).hexdigest(), matched_pixels=width * height, **hit)


def uniform_reads(image, trace):
    name = 'DATA/UNIFORM.DAT'
    base, span, records = archive(image, name)
    ranges = []
    for lsn, count in re.findall(r'stream write lsn (\d+) count (\d+) to', trace.read_text()):
        start = (int(lsn) - base) * 2048
        end = start + int(count) * 2048
        if start < span.size and end > 0:
            ranges.append((start, end))
    covered = []
    for start, end in sorted(set(ranges)):
        if not covered or covered[-1][1] < start:
            covered.append([start, end])
        else:
            covered[-1][1] = max(covered[-1][1], end)
    for record in records:
        if not record['bytes']:
            continue
        start = record['offset']
        end = start + record['bytes']
        count = sum(max(0, min(end, hi) - max(start, lo)) for lo, hi in covered)
        if count:
            yield dict(container=name, slot=record['index'], covered_bytes=count,
                       stored_bytes=record['bytes'], complete=count == record['bytes'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('--capture', type=Path, action='append', default=[])
    parser.add_argument('--uniform-trace', type=Path)
    args = parser.parse_args()
    image = Image(args.iso)
    with image.file:
        result = {}
        if args.capture:
            result['logo_matches'] = list(logo_matches(image, args.capture))
        if args.uniform_trace:
            result['uniform_reads'] = list(uniform_reads(image, args.uniform_trace))
    print(json.dumps(result, indent=2))
