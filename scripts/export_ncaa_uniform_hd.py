#!/usr/bin/env python3
"""Export 2× uniform planes from a local NCAA 11 ISO with palette provenance."""

import argparse
from bisect import bisect_right
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
import os
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import zipfile

from PIL import Image as Raster

from audit_ncaa_assets import Image as Disc, Span, mmap_descriptors
from audit_ncaa_method5 import mmap_group_names, palette_only_count
from ea_madden import decode_method5
from match_ncaa_asset_captures import archive


STANDARD = 'HIPTHIGH|TORSOSLEEVE|HELMET|FMASK|FMASKL|NUM0|NUM2|NAME|PALETTE|DECAL|DECAL1|DECAL2|PRIDE|SOCKS'
LOW_NIBBLE = bytes(value & 15 for value in range(256))
HIGH_NIBBLE = bytes(value >> 4 for value in range(256))
CSM1 = bytes((value & ~24) | ((value & 8) << 1) | ((value & 16) >> 1) for value in range(256))


def read_palettes(data):
    count, _, _, table, limit = struct.unpack_from('<IIIII', data, 16)
    start = table + count * 12
    if not 0 < count <= 256 or not 40 <= table < start <= limit <= len(data):
        raise ValueError('Uniform palette table exceeds the record')
    entries = []
    for at in range(table, start, 12):
        flags, mode, size, offset = struct.unpack_from('<HHII', data, at)
        if (flags, size) not in ((0, 64), (1, 1024)) or mode != 3 or not start <= offset <= limit - size:
            raise ValueError('Unsupported uniform palette descriptor')
        entries.append(data[offset:offset + size])
    return entries


def decode_indices(data, descriptor):
    width, height, flags, mode, size, start = descriptor
    pixels = width * height
    if flags not in (0, 1) or mode != 0 or size != (pixels if flags else (pixels + 1) // 2):
        raise ValueError('Unsupported uniform index plane')
    packed = data[start:start + size]
    if flags:
        return packed
    indices = bytearray(size * 2)
    indices[0::2] = packed.translate(LOW_NIBBLE)
    indices[1::2] = packed.translate(HIGH_NIBBLE)
    return bytes(indices[:pixels])


def add_image(output, saved, path, image):
    if path not in saved:
        buffer = io.BytesIO()
        image.save(buffer, format='PNG', compress_level=2)
        output.writestr(path, buffer.getvalue())
        saved.add(path)


def color_plane(indices, dimensions, bits, palette):
    rgba = bytearray(palette)
    if len(rgba) != 4 * (1 << bits):
        raise ValueError('Uniform material palette bit depth differs from its indices')
    rgba[3::4] = bytes(min(255, alpha * 2) for alpha in rgba[3::4])
    indexed = Raster.frombytes('P', dimensions, indices.translate(CSM1) if bits == 8 else indices)
    indexed.putpalette(bytes(rgba), 'RGBA')
    return indexed.convert('RGBA')


def read_uniform_record(entry, stored):
    if entry['compression'] != 5:
        raise ValueError('Expected a method 5 uniform record')
    data = decode_method5(stored, entry['decoded_bytes'])
    if palette_only_count(data):
        groups, descriptors = 1, ()
    else:
        groups, descriptors = mmap_descriptors(Span(io.BytesIO(data), 0, len(data)),
                                              {'offset': 0, 'bytes': len(data)})
    names = mmap_group_names(data, groups)
    palettes = read_palettes(data)
    # Each name has a corresponding 12-byte material record after the name table.
    footer = struct.unpack_from('<I', data, 32)[0] + groups * 16
    if footer + groups * 12 != len(data):
        raise ValueError('Unexpected uniform material footer length')
    groups_info = list(struct.iter_unpack('<HHII', data[footer:]))
    next_image = next_palette = 0
    for palette_count, mip_count, image_start, palette_start in groups_info:
        if (image_start, palette_start) != (next_image, next_palette) or not palette_count:
            raise ValueError('Invalid uniform material ranges')
        next_image += mip_count
        next_palette += palette_count
    if (next_image, next_palette) != (len(descriptors), len(palettes)):
        raise ValueError('Uniform material ranges do not cover the record')
    return data, names.split('|'), descriptors, palettes, groups_info


def export_record(output, saved, entry, stored):
    data, names_by_group, descriptors, palettes, groups_info = read_uniform_record(entry, stored)
    palette_paths = []
    for rgba in palettes:
        path = 'palettes/' + hashlib.sha256(rgba).hexdigest() + '.rgba'
        if path not in saved:
            output.writestr(path, rgba)
            saved.add(path)
        palette_paths.append(path)
    ends = []
    for _, count, _, _ in groups_info:
        ends.append((ends[-1] if ends else 0) + count)
    planes = []
    for index, descriptor in enumerate(descriptors):
        group = bisect_right(ends, index)
        first = ends[group - 1] if group else 0
        level = index - first
        width, height, flags = descriptor[:3]
        if (width, height) != (descriptors[first][0] >> level, descriptors[first][1] >> level):
            raise ValueError('Unexpected uniform mip dimensions')
        indices = decode_indices(data, descriptor)
        source = hashlib.sha256(indices).hexdigest()
        scaled = (width * 2, height * 2)
        index_path = f'index/{width}x{height}-{source}.png'
        if index_path not in saved:
            add_image(output, saved, index_path,
                      Raster.frombytes('L', (width, height), indices).resize(scaled, Raster.Resampling.NEAREST))
        plane = dict(material=names_by_group[group], level=level, source_size=[width, height],
                     upscale_size=list(scaled), index_bits=8 if flags else 4,
                     source_indices_sha256=source, indices=index_path)
        palette_count, _, _, palette_start = groups_info[group]
        variants = []
        for palette in range(palette_start, palette_start + palette_count):
            color_path = f'color/{width}x{height}-{source}-{Path(palette_paths[palette]).stem}.png'
            if color_path not in saved:
                image = color_plane(indices, (width, height), plane['index_bits'], palettes[palette])
                add_image(output, saved, color_path, image.resize(scaled, Raster.Resampling.LANCZOS))
            variants.append(dict(color=color_path, palette=palette))
        plane.update(variants[0], colors=variants)
        planes.append(plane)
    return dict(slot=entry['index'], record_sha256=hashlib.sha256(stored).hexdigest(),
                materials=names_by_group, palettes=palette_paths, planes=planes)


class RecordFiles(dict):
    """Collect one worker's encoded files for the single ZIP writer."""
    writestr = dict.__setitem__


def init_encoder():
    global worker_paths
    worker_paths = set()


def encode_record(entry, stored):
    files = RecordFiles()
    try:
        record = export_record(files, worker_paths, entry, stored)
    except ValueError as error:
        raise ValueError(f'Uniform slot {entry["index"]}: {error}') from error
    return record, files


def encoded_records(span, entries, jobs, output, saved):
    def inputs():
        for entry in entries:
            if entry['bytes']:
                yield entry, span.read(entry['offset'], entry['bytes'])
    if jobs == 1:
        for entry, stored in inputs():
            try:
                yield export_record(output, saved, entry, stored), {}
            except ValueError as error:
                raise ValueError(f'Uniform slot {entry["index"]}: {error}') from error
        return
    with ProcessPoolExecutor(max_workers=jobs, initializer=init_encoder) as pool:
        pending = deque()
        for args in inputs():
            pending.append(pool.submit(encode_record, *args))
            if len(pending) >= jobs * 2:
                yield pending.popleft().result()
        while pending:
            yield pending.popleft().result()


def export(iso, destination, slots, jobs=1):
    if jobs < 1:
        raise ValueError('Worker count must be positive')
    if destination.exists():
        raise ValueError('Choose a new output ZIP path')
    disc = Disc(iso)
    saved, catalog, counts = set(), [], Counter()
    with disc.file, tempfile.NamedTemporaryFile(dir=destination.parent, prefix=destination.name + '.',
                                                delete=False) as temporary:
        scratch = Path(temporary.name)
        try:
            with zipfile.ZipFile(temporary, 'w') as output:
                _, span, records = archive(disc, 'DATA/UNIFORM.DAT')
                if slots and not all(0 <= slot < len(records) for slot in slots):
                    raise ValueError('Uniform slot out of range')
                entries = [e for e in records if not slots or e['index'] in slots]
                workers = min(jobs, sum(bool(e['bytes']) for e in entries)) or 1
                for entry in entries:
                    if not entry['bytes']:
                        counts['empty_slots'] += 1
                        catalog.append(dict(slot=entry['index'], empty=True))
                for record, files in encoded_records(span, entries, workers, output, saved):
                    for name, contents in files.items():
                        if name not in saved:
                            output.writestr(name, contents)
                            saved.add(name)
                    catalog.append(record)
                    counts['nonempty_slots'] += 1
                    counts['indexed_planes'] += len(record['planes'])
                    counts['color_planes'] += sum('color' in plane for plane in record['planes'])
                    counts['color_variants'] += sum(len(plane['colors']) for plane in record['planes'])
                    if counts['nonempty_slots'] % 100 == 0:
                        print(f'Exported {counts["nonempty_slots"]} uniform records', file=sys.stderr, flush=True)
                catalog.sort(key=lambda record: record['slot'])
                counts['unique_files'] = len(saved)
                output.writestr('manifest.json', json.dumps(dict(scale=2, counts=counts, records=catalog)),
                                compress_type=zipfile.ZIP_DEFLATED)
            scratch.replace(destination)
        finally:
            if scratch.exists():
                scratch.unlink()
    return dict(counts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('output_zip', type=Path)
    parser.add_argument('slots', type=int, nargs='*', help='Export selected slots, or omit for the complete archive')
    parser.add_argument('--jobs', type=int, default=min(4, os.cpu_count() or 1),
                        help='Parallel record encoders (default up to four)')
    args = parser.parse_intermixed_args()
    try:
        print(json.dumps(export(args.iso, args.output_zip, set(args.slots), args.jobs), indent=2))
    except (OSError, ValueError) as error:
        parser.exit(1, str(error) + '\n')
