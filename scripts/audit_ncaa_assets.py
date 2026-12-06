#!/usr/bin/env python3
"""Index NCAA 11 ISO files and TERF records without extracting game payloads.

Hashes identify stored bytes, not decoded textures. MMAP/DMF tags are probes;
archive records may contain several child assets. No school IDs are guessed.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import struct

from disc import Image


def u32(data, offset=0):
    return struct.unpack_from('<I', data, offset)[0]


class Span:
    def __init__(self, file, start, size):
        self.file, self.start, self.size = file, start, size

    def read(self, offset, count):
        if offset < 0 or count < 0 or offset + count > self.size:
            raise ValueError('read exceeds container bounds')
        self.file.seek(self.start + offset)
        data = self.file.read(count)
        if len(data) != count:
            raise ValueError('short container read')
        return data

    def digest(self, offset=0, count=None):
        count = self.size - offset if count is None else count
        if offset < 0 or count < 0 or offset + count > self.size:
            raise ValueError('hash range exceeds container bounds')
        digest = hashlib.sha256()
        for at in range(0, count, 1 << 20):
            digest.update(self.read(offset + at, min(1 << 20, count - at)))
        return digest.hexdigest()


def terf_records(span):
    header = span.read(0, 16)
    if header[:4] != b'TERF':
        raise ValueError('not TERF')
    count = struct.unpack_from('<H', header, 14)[0]
    alignment_hint = struct.unpack_from('<H', header, 12)[0]
    pos, chunks = u32(header, 4), {}
    for _ in range(32):
        tag, length = struct.unpack('<4sI', span.read(pos, 8))
        if tag not in (b'DIR1', b'COMP', b'HSH1', b'DATA') or tag in chunks or length < 8 or pos + length > span.size:
            raise ValueError('invalid or unsupported TERF chunk')
        chunks[tag] = (pos, length)
        if tag == b'DATA':
            break
        pos += length
    if b'DIR1' not in chunks or b'DATA' not in chunks:
        raise ValueError('missing TERF directory/data chunk')
    directory, directory_size = chunks[b'DIR1']
    if 8 + count * 8 > directory_size:
        raise ValueError('TERF count exceeds directory')
    table = span.read(directory + 8, count * 8)
    comp = None
    if b'COMP' in chunks:
        at, length = chunks[b'COMP']
        if 8 + count * 8 > length:
            raise ValueError('TERF count exceeds compression table')
        comp = span.read(at + 8, count * 8)
    data_start, data_size = chunks[b'DATA']
    result = []
    for index in range(count):
        relative, size = struct.unpack_from('<II', table, index * 8)
        if relative + size > data_size or (size and relative < 8):
            raise ValueError('TERF record exceeds DATA bounds')
        method, decoded = struct.unpack_from('<II', comp, index * 8) if comp else (0, size)
        result.append(dict(index=index, offset=data_start + relative, bytes=size,
                           compression=method, decoded_bytes=decoded))
    return result, dict(count=count, alignment_hint=alignment_hint,
                        chunks={tag.decode(): dict(offset=at, bytes=size) for tag, (at, size) in chunks.items()})


def qkl_references(span):
    if span.read(0, 4) != b'QL01':
        raise ValueError('not QL01')
    pos = u32(span.read(4, 4))
    tag, length, count = struct.unpack('<4sII', span.read(pos, 12))
    if tag != b'FILS' or length != 12 + count * 48 or pos + length > span.size:
        raise ValueError('unsupported QL01 FILS layout')
    return [span.read(pos + 12 + i * 48, 48).split(b'\0', 1)[0].decode('ascii') for i in range(count)]


def mmap_descriptors(span, record, *, max_dimension=4096):
    """Index the bounded descriptors of the observed little-endian MMAP v2 layout."""
    start, length = record['offset'], record['bytes']
    if length < 40:
        raise ValueError('short MMAP header')
    header = span.read(start, 40)
    if header[:12] != b'MMAP\x02\x00\x00\x00\x00\x01\x02\x03':
        raise ValueError('unsupported MMAP header')
    groups, count = struct.unpack_from('<HH', header, 12)
    end, table_offset = struct.unpack_from('<II', header, 20)
    table_end = table_offset + 16 * count
    if not (0 < groups <= count <= 256 and 40 <= table_offset <= table_end <= end <= length):
        raise ValueError('MMAP descriptor table exceeds record bounds')
    table = span.read(start + table_offset, 16 * count)
    entries = list(struct.iter_unpack('<HHHHII', table))
    cursor = table_end
    for width, height, _, _, size, offset in sorted(entries, key=lambda entry: entry[5]):
        if not (0 < width <= max_dimension and 0 < height <= max_dimension):
            raise ValueError('unsupported MMAP dimensions')
        if not (size and cursor <= offset < offset + size <= end):
            raise ValueError('MMAP payload exceeds bounds or overlaps another payload')
        cursor = offset + size
    return groups, entries


def family(name):
    base = Path(name).stem
    if base in ('SPCHDATA', 'SPCHHDRS', 'SOUNDDAT', 'FESNDDAT', 'CMNTDATA'):
        return 'audio', 'keep_original'
    if base == 'ICONS':
        return 'memory_card_icons', 'keep_original'
    if base == 'MOVIEDAT':
        return 'video', 'review_video_separately'
    if base == 'UNIFORM':
        return 'uniform_candidates', 'modern_uniform'
    if base == 'UIS_TMLO':
        return 'school_conference_logo_candidates', 'modern_logo_after_mapping'
    if base in ('UIS_MODL', 'PLYDATA', 'PLADATA', 'STADATA', 'MSCTDATA', 'HEISDATA'):
        return 'model_bundle_candidates', 'audit_model_dependencies'
    if base in ('STADIUMS', 'FLDDATA'):
        return 'stadium_field_candidates', 'upscale_and_map_branding'
    if base in ('FONTS', 'UIS_FONT'):
        return 'font_candidates', 'upscale_preserve_glyph_metrics'
    if base in ('COACFACE', 'PLYRFACE'):
        return 'portrait_candidates', 'upscale_original'
    if base in ('ANIMDATA', 'LEAGUE', 'JERSEY', 'EXAMS', 'SUPERSIM', 'STRMDATA'):
        return 'animation_or_game_data', 'audit_dependencies'
    if name.startswith('DATA/') and name.endswith('.DAT'):
        return 'mixed_visual_candidates', 'decode_before_deciding'
    return 'runtime_or_index', 'audit_dependencies'


ANNOTATIONS = ['width', 'height', 'entity_id', 'conference_id', 'uniform_slot', 'variant', 'target_scale', 'owner', 'notes']
FIELDS = ['asset_id', 'parent_id', 'container', 'record_index', 'offset', 'stored_bytes', 'decoded_bytes',
          'compression_method', 'signature', 'stored_sha256', 'kind_probe', 'family_hint', 'action',
          'status', *ANNOTATIONS]


def merge_annotations(row, previous):
    if previous and previous['stored_sha256'] == row['stored_sha256']:
        for key in ANNOTATIONS:
            row[key] = previous.get(key, '')
        if previous.get('status') not in ('indexed', 'needs_decode', 'empty_slot', 'parse_error'):
            row['status'] = previous['status']
        if not (row.get('family_hint') == 'memory_card_icons' and previous.get('action') == 'decode_before_deciding'):
            row['action'] = previous.get('action', row['action'])
    return row


def audit(iso, output):
    image = Image(str(iso))
    iso_hash = Span(image.file, 0, image.size).digest()
    output.mkdir(parents=True, exist_ok=True)
    prior = {}
    csv_path = output / 'assets.csv'
    if csv_path.exists():
        with csv_path.open(newline='') as source:
            prior = {row['asset_id']: row for row in csv.DictReader(source)}
    assets, containers, references, descriptors, errors = [], [], [], [], []
    file_ids = {}

    def add(row):
        assets.append(merge_annotations(row, prior.get(row['asset_id'])))

    for name, layer, sector, size in image.files():
        span = Span(image.file, sector * 2048, size)
        identity = f'{iso_hash}:L{layer.index}:{name}'
        file_ids.setdefault((layer.index, name.casefold()), []).append(identity)
        hint, action = family(name)
        header = span.read(0, min(16, size))
        container = dict(path=name, bytes=size, sector=sector, sha256=span.digest(),
                         format=header[:4].hex(), family_hint=hint, action=action)
        add(dict(asset_id=identity, parent_id=iso_hash, container=name, record_index='', offset=0,
                 stored_bytes=size, decoded_bytes='', compression_method='', signature=header[:4].hex(),
                 stored_sha256=container['sha256'], kind_probe='disc_file', family_hint=hint,
                 action=action, status='indexed', width='', height=''))
        try:
            if header[:4] == b'TERF':
                records, details = terf_records(span)
                container['terf'] = details
                record_counts = Counter()
                descriptor_count = 0
                for record in records:
                    signature = span.read(record['offset'], min(4, record['bytes']))
                    kind = 'compressed_record' if record['compression'] else {
                        b'MMAP': 'MMAP_resource', b'DMF\0': 'DMF_resource', b'FNTS': 'FNTS_resource',
                        b'DB\0\x08': 'database_resource'}.get(signature, 'unidentified_record')
                    rid = f"{identity}#{record['index']:05d}"
                    digest = span.digest(record['offset'], record['bytes'])
                    # Exact view.ico bytes in the game's settings, profile and RTG saves.
                    if name == 'DATA/ICONS.DAT' and digest == '826b5c9e4d41e5113db47ffeddabce6d70bfad04b0615dbe56ab2cd38a31fc90':
                        kind = 'memory_card_view_icon'
                    record_counts[kind if record['bytes'] else 'empty_slot'] += 1
                    add(dict(asset_id=rid, parent_id=identity,
                             container=name, record_index=record['index'], offset=record['offset'],
                             stored_bytes=record['bytes'], decoded_bytes=record['decoded_bytes'],
                             compression_method=record['compression'], signature=signature.hex(),
                             stored_sha256=digest, kind_probe=kind,
                             family_hint=hint, action=action,
                             status=('identified' if kind == 'memory_card_view_icon' else
                                     'needs_decode' if record['bytes'] else 'empty_slot'), width='', height=''))
                    if kind == 'MMAP_resource':
                        try:
                            groups, entries = mmap_descriptors(span, record)
                        except ValueError as error:
                            errors.append(dict(container=name, record=record['index'], error=str(error)))
                            continue
                        for i, (width, height, flags, mode, size, offset) in enumerate(entries):
                            absolute = record['offset'] + offset
                            descriptors.append(dict(asset_id=f'{rid}/mmap:{i:04d}', parent_id=rid,
                                container=name, record_index=record['index'], descriptor_index=i,
                                header_group_count=groups, width=width, height=height,
                                flags_raw=flags, mode_raw=mode, record_offset=offset, stored_bytes=size,
                                payload_sha256=span.digest(absolute, size)))
                        descriptor_count += len(entries)
                container['record_disposition'] = dict(record_counts)
                container['compression_methods'] = dict(Counter(
                    record['compression'] for record in records if record['bytes']))
                container['mmap_descriptors'] = descriptor_count
            elif header[:4] == b'QL01':
                names = qkl_references(span)
                container['referenced_files'] = len(names)
                references.extend(dict(container=name, layer=layer.index, file_index=i, reference=value)
                                  for i, value in enumerate(names))
                container['remaining'] = 'DTLS descriptors and packed preload DATA need semantic decoding'
            elif name.endswith('.QIX'):
                container['remaining'] = 'module archive; child layout not decoded by this visual audit'
        except (ValueError, UnicodeError, struct.error) as error:
            errors.append(dict(container=name, error=str(error)))
            container['error'] = str(error)
        containers.append(container)
    staged_csv = csv_path.with_suffix('.csv.tmp')
    with staged_csv.open('w', newline='') as target:
        writer = csv.DictWriter(target, FIELDS, extrasaction='raise')
        writer.writeheader()
        writer.writerows(assets)
    staged_csv.replace(csv_path)
    for row in references:
        parent = row['container'].rpartition('/')[0]
        path = f"{parent}/{row['reference']}".lstrip('/').casefold()
        matches = file_ids.get((row['layer'], path), [])
        row['target_file_id'] = matches[0] if len(matches) == 1 else ''
        row['status'] = 'file_resolved' if len(matches) == 1 else 'needs_mapping'
    with (output / 'qkl-references.csv').open('w', newline='') as target:
        writer = csv.DictWriter(target, ['container', 'layer', 'file_index', 'reference', 'target_file_id', 'status'])
        writer.writeheader()
        writer.writerows(references)
    with (output / 'mmap-descriptors.csv').open('w', newline='') as target:
        writer = csv.DictWriter(target, ['asset_id', 'parent_id', 'container', 'record_index', 'descriptor_index',
            'header_group_count', 'width', 'height', 'flags_raw', 'mode_raw', 'record_offset',
            'stored_bytes', 'payload_sha256'])
        writer.writeheader()
        writer.writerows(descriptors)
    records = [a for a in assets if a['record_index'] != '']
    summary = dict(format=2, iso_sha256=iso_hash, iso_bytes=image.size, disc_files=len(containers),
                   terf_containers=sum('terf' in c for c in containers), terf_record_slots=len(records),
                   nonempty_terf_records=sum(bool(r['stored_bytes']) for r in records),
                   probed_kinds=dict(Counter(r['kind_probe'] for r in records)),
                   compression_methods=dict(Counter(r['compression_method'] for r in records)),
                   qkl_references=len(references),
                   qkl_file_links_resolved=sum(row['status'] == 'file_resolved' for row in references),
                   mmap_records_with_descriptors=len({row['parent_id'] for row in descriptors}),
                   mmap_descriptors=len(descriptors), errors=errors, containers=containers,
                   coverage_note='Files, TERF slots, observed uncompressed MMAP v2 descriptors and QKL file links are indexed. Pixel decoding, model topology, entity mapping and QKL preload aliases remain open.')
    (output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    image.file.close()
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--iso', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    summary = audit(args.iso, args.out)
    print(json.dumps({k: v for k, v in summary.items() if k != 'containers'}, indent=2))
    return bool(summary['errors'])


if __name__ == '__main__':
    raise SystemExit(main())
