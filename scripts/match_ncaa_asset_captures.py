#!/usr/bin/env python3
"""Match NCAA 11 GS RGB captures and CDVD reads to decoded archive records."""

import argparse
from collections import defaultdict
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct
import zlib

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


def field_mesh_records(image):
    _, span, records = archive(image, 'DATA/FLDDATA.DAT')
    for record in records:
        size = record['decoded_bytes']
        if record['compression'] not in (0, 5) or size < 56:
            continue
        if record['compression'] == 5:
            stored = span.read(record['offset'], record['bytes'])
            header = decode_method5(stored, size, prefix=56)
        else:
            header = span.read(record['offset'], 56)
        name = header[8:36].split(b'\0', 1)[0]
        if header[:4] != b'SMF\0' or not name.startswith((b'mf', b'lg', b'tf')) or not name.endswith(b'.smf'):
            continue
        yield span, record, header


def resident_field_meshes(image, states):
    """Identify relocated field logo mesh headers in EE memory across captures."""
    headers = defaultdict(list)
    for _, record, header in field_mesh_records(image):
        # The game changes the relocation flags at byte seven.
        key = header[:7], header[8:36], struct.unpack_from('<5I', header, 36)
        headers[key].append(record['index'])

    # machine_state serializes the 20-byte file prefix and 1440-byte EE Cpu
    # before 32 MiB of RAM. Validate every pointer against the disc layout.
    ram_start = 1460
    ram_end = ram_start + (32 << 20)
    for path in states:
        with path.open('rb') as stream:
            if path.stat().st_size < ram_end:
                raise ValueError(f'{path}: truncated quick save')
            with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as state:
                version = struct.unpack_from('<I', state, 8)[0]
                if state[:8] != b'PS2STATE' or state[12:20] != b'ee'.ljust(8, b'\0') or not 2 <= version <= 18:
                    raise ValueError(f'{path}: unsupported quick save')
                end = len(state) - (16 if version >= 8 else 0)
                if state[end - 8:end] != b'end'.ljust(8, b'\0'):
                    raise ValueError(f'{path}: incomplete quick save')
                if version >= 8:
                    checksum, = struct.unpack_from('<I', state, len(state) - 4)
                    if zlib.crc32(memoryview(state)[:-4]) != checksum:
                        raise ValueError(f'{path}: quick save checksum mismatch')
                cursor = ram_start
                while (at := state.find(b'SMF\0', cursor, ram_end)) >= 0:
                    cursor = at + 4
                    if at + 56 > ram_end:
                        break
                    base = at - ram_start
                    pointers = struct.unpack_from('<5I', state, at + 36)
                    offsets = tuple(pointer - base for pointer in pointers)
                    name = state[at + 8:at + 36]
                    slots = headers.get((state[at:at + 7], name, offsets))
                    if slots and base and all(base <= ptr < ram_end - ram_start for ptr in pointers):
                        yield dict(state=str(path), mesh=name.split(b'\0', 1)[0].decode('ascii'),
                                   guest_address=hex(base), archive_slots=slots)


def field_draw_matches(image, captures):
    """Match draw-linked GS RGBA captures to every compatible source mip."""
    from build_ncaa_stadium_art import field_logo_planes

    draws = defaultdict(list)
    for directory in captures:
        log = (directory / 'draws.tsv').read_text()
        for kind, texture, draw in re.findall(r'^(texture|mip)\t(tex_\w+\.ppm)\tdraw (\d+)', log, re.M):
            path = directory / texture
            rgba = path.with_suffix('.rgba')
            if not rgba.exists() or not path.exists():
                continue
            with path.open('rb') as ppm:
                if ppm.readline().strip() != b'P6':
                    raise ValueError(f'Invalid capture header in {path}')
                w, h = map(int, ppm.readline().split())
            data = rgba.read_bytes()
            if len(data) != w * h * 4:
                raise ValueError(f'Incomplete GS colors in {rgba}')
            draws[w, h, hashlib.sha256(data).digest()].append(
                dict(capture=str(directory), texture=rgba.name, draw=int(draw), kind=kind))
    if not draws:
        return
    sizes = {(w, h) for w, h, _ in draws}
    low = bytes(v & 15 for v in range(256))
    high = bytes(v >> 4 for v in range(256))
    for span, record, header in field_mesh_records(image):
        stored = span.read(record['offset'], record['bytes'])
        data = decode_method5(stored, record['decoded_bytes']) if record['compression'] == 5 else stored
        for level, (w, h, palette, packed) in enumerate(field_logo_planes(data)):
            if (w, h) not in sizes:
                continue
            indices = bytearray(w * h)
            indices[::2], indices[1::2] = packed.translate(low), packed.translate(high)
            rgba = bytearray(w * h * 4)
            for channel in range(4):
                rgba[channel::4] = indices.translate(palette[channel::4].ljust(256, b'\0'))
            digest = hashlib.sha256(rgba).digest()
            for hit in draws.get((w, h, digest), ()):
                yield dict(slot=record['index'], mesh=header[8:36].split(b'\0', 1)[0].decode(),
                           source_level=level, rgba_sha256=digest.hex(), **hit)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('--capture', type=Path, action='append', default=[])
    parser.add_argument('--uniform-trace', type=Path)
    parser.add_argument('--field-state', type=Path, action='append', default=[],
                        help='Identify resident field logo meshes by their relocated SMF directories')
    parser.add_argument('--field-draw-capture', type=Path, action='append', default=[],
                        help='Match draw-linked field textures from a PS2_CAPTURE_RGBA capture directory')
    args = parser.parse_args()
    image = Image(args.iso)
    with image.file:
        result = {}
        if args.capture:
            result['logo_matches'] = list(logo_matches(image, args.capture))
        if args.field_state:
            result['resident_field_meshes'] = list(resident_field_meshes(image, args.field_state))
        if args.field_draw_capture:
            result['field_draw_matches'] = list(field_draw_matches(image, args.field_draw_capture))
        if args.uniform_trace:
            result['uniform_reads'] = list(uniform_reads(image, args.uniform_trace))
    print(json.dumps(result, indent=2))
