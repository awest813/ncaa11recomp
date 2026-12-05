#!/usr/bin/env python3
"""Build a local NCAA 11 texture pack from selected uniform and field records."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

from audit_ncaa_assets import Image as Disc
from audit_ncaa_ui_sources import rgba_image
from ea_madden import decode_method5
from expand_ncaa_uniform_palettes import source_indices
from export_ncaa_uniform_hd import CSM1, decode_indices, read_uniform_record
from extract_ncaa_uniform_preview import materials
from match_ncaa_asset_captures import archive


FIELD_IMAGES = (
    (75, (64, 64), True, (
        '8e6e1dd95e075d7455262c72f00b9649fa6d6e5e0a14b942cfeeb455527c6161',
        '584a499e83457595d4131f928a3cf95d7cc877215e0b10163bfc89bc9a542c80',
        'ef421ee665f2ba09229753155cd465bfff7e506dc5eac99cf7270684648fedff',
        '3f0f89fc66a41dff1a43fe2d995d33dfe0b8989f95900c794280f7542590db8d',
    )),
    (79, (128, 64), False, (
        '8f84b8067ebea2bd084d999f3ebec73475256189afa390d79a8fc316310a6341',
        '43109b8aaf541928fbfd790227033608e1942afa402bd1ab419127f91c8cbe8e',
        '59a7de4bffb13fcadcdde971276fd0af40fd6996b541be9bc57a70acba7b029c',
        '87909bec07b0260edd4c3b7aa3a1de508aaf3a7dd65bde6d43c1916b560777b8',
        '6ac3a7943a850ceaea244e3e4c8498aa4624a57dde694ed7e66e1870e286599f',
        '1a5d5458473adc3f0c6c5e987c0e0df9b6163ee3f95a29c504eb6d644c976812',
    )),
)


# N11UNIF3 group order, after the legacy body atlases and before the field.
DETAIL_GROUPS = ((4, 32, 32), (8, 64, 64), (4, 128, 64),
                 (4, 128, 128), (4, 256, 256), (8, 256, 128))
DETAIL_MATERIALS = {'FMASK', 'FMASKL', 'DECAL', 'DECAL1', 'DECAL2', 'SOCKS', 'NUM0', 'NUM2', 'HELMET'}


def upscale_accessory(image):
    size = (image.width * 2, image.height * 2)
    result = image.resize(size, Image.Resampling.LANCZOS)
    # Coverage must stay between the neighboring GS alpha values.
    result.putalpha(image.getchannel('A').resize(size, Image.Resampling.BILINEAR))
    return result


def iso_detail_planes(span, records, slots):
    for slot in sorted(set(slots)):
        entry = records[slot]
        stored = span.read(entry['offset'], entry['bytes'])
        data, names, descriptors, palettes, ranges = read_uniform_record(entry, stored)
        for material, (count, levels, first, palette) in zip(names, ranges):
            if not levels or material not in DETAIL_MATERIALS:
                continue
            descriptor = descriptors[first]
            w, h, flags = descriptor[:3]
            bits = 8 if flags else 4
            if (bits, w, h) not in DETAIL_GROUPS:
                continue
            indices = decode_indices(data, descriptor)
            for rgba in palettes[palette:palette + count]:
                yield material, w, h, bits, indices, rgba, None


def archive_detail_planes(source, slots, evidence):
    catalog = json.loads(source.read('manifest.json'))
    records = {record['slot']: record for record in catalog['records'] if record['slot'] in slots}
    used = set()
    for hit in (hit for report in evidence for hit in json.loads(report.read_text())):
        slot, material, palette = hit['slot'], hit['material'], hit['palette']
        key = slot, material, palette
        if slot not in records or hit['level'] or material not in DETAIL_MATERIALS or key in used:
            continue
        record = records[slot]
        plane, = (plane for plane in record['planes'] if plane['material'] == material and plane['level'] == 0)
        w, h = plane['source_size']
        bits = plane['index_bits']
        rgba = source.read(record['palettes'][palette])
        indices = source_indices(source, plane)
        used.add(key)
        yield material, w, h, bits, indices, rgba, hit['rgba_sha256']


def detail_groups(planes):
    groups = {group: {} for group in DETAIL_GROUPS}
    for material, w, h, bits, indices, rgba, digest in planes:
        group = groups[bits, w, h]
        base = Image.frombytes('P', (w, h), indices.translate(CSM1) if bits == 8 else indices)
        base.putpalette(rgba, 'RGBA')
        # The runtime samples GS alpha directly. PNG previews use display alpha.
        color = base.convert('RGBA')
        fingerprint = color.tobytes()
        if digest is not None and hashlib.sha256(fingerprint).hexdigest() != digest:
            raise ValueError(f'Uniform accessory evidence does not match {material}')
        if fingerprint in group:
            continue
        if material in ('NUM0', 'NUM2'):
            # GS region clamp isolates each 64x128 number cell.
            enlarged = Image.new('RGBA', (w * 2, h * 2))
            for y in range(0, h, 128):
                for x in range(0, w, 64):
                    cell = color.crop((x, y, x + 64, y + 128))
                    enlarged.paste(upscale_accessory(cell), (x * 2, y * 2))
        else:
            enlarged = upscale_accessory(color)
        group[fingerprint] = enlarged.tobytes()
    return list(groups.values())


def field_planes(disc):
    _, span, records = archive(disc, 'DATA/FLDDATA.DAT')
    for base, (base_width, base_height), repeat_v, digests in FIELD_IMAGES:
        for level, digest in enumerate(digests):
            slot = base + level
            entry = records[slot]
            stored = span.read(entry['offset'], entry['bytes'])
            if entry['compression'] not in (0, 5) or hashlib.sha256(stored).hexdigest() != digest:
                raise ValueError(f'Field texture {slot} differs from the audited ISO')
            data = decode_method5(stored, entry['decoded_bytes']) if entry['compression'] else stored
            w, h, rgba = rgba_image(data)
            width, height = base_width >> level, base_height >> level
            if w < width or h < height:
                raise ValueError(f'Field texture {slot} has unexpected dimensions')
            image = Image.frombytes('RGBA', (w, h), rgba).crop((0, 0, width, height))
            # The strip clamps vertically, so extend only its U axis.
            tile_rows = 3 if repeat_v else 1
            tiled = Image.new('RGBA', (3 * width, tile_rows * height))
            for x in range(3):
                for y in range(tile_rows):
                    tiled.paste(image, (x * width, y * height))
            enlarged = tiled.resize((tiled.width * 2, tiled.height * 2), Image.Resampling.LANCZOS)
            top = 2 * height if repeat_v else 0
            yield image.tobytes()
            yield enlarged.crop((2 * width, top, 4 * width, top + 2 * height)).tobytes()


def build(iso, slots, field=False, indexed_archive=None, evidence=(), iso_accessories=False):
    sizes = ((256, 256), (256, 128))
    groups = {size: {} for size in sizes}
    disc = Disc(iso)
    with disc.file:
        _, span, records = archive(disc, 'DATA/UNIFORM.DAT')
        for slot in slots:
            if not 0 <= slot < len(records):
                raise ValueError(f'Uniform slot {slot} is out of range')
            for _, size, source in materials(span, records[slot]):
                groups[size].setdefault(source, None)
                if len(groups[size]) > 8:
                    raise ValueError('A pack can hold up to eight distinct atlases of each size')
        details = detail_groups(iso_detail_planes(span, records, slots)) if iso_accessories else []
        field_payload = b''.join(field_planes(disc)) if field else b''
    counts = [len(groups[size]) for size in sizes]
    if indexed_archive:
        with ZipFile(indexed_archive) as source:
            details = detail_groups(archive_detail_planes(source, set(slots), evidence))
    if (iso_accessories or indexed_archive) and not any(details):
        raise ValueError('No verified accessories matched the selected uniform slots')
    detail_counts = [len(group) for group in details]
    if max(counts + detail_counts) > 8:
        raise ValueError('A pack can hold up to eight distinct atlases of each size')
    if not field and not any(counts):
        raise ValueError('Select at least one uniform slot or pass --field')
    if details:
        pack = bytearray(b'N11UNIF3' + bytes([*counts, int(field), *detail_counts]))
    else:
        pack = bytearray(b'N11UNIF2' + bytes([*counts, 1]) if field else b'N11UNIF1' + bytes(counts))
    for width, height in sizes:
        for source in groups[width, height]:
            image = Image.frombytes('RGBA', (width, height), source)
            enlarged = image.resize((width * 2, height * 2), Image.Resampling.LANCZOS)
            pack.extend(source)
            pack.extend(enlarged.tobytes())
    for group in details:
        for source, enlarged in group.items():
            pack.extend(source)
            pack.extend(enlarged)
    pack.extend(field_payload)
    return pack


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('slots', type=int, nargs='*')
    parser.add_argument('--field', action='store_true', help='Include the two verified repeating field textures')
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument('--iso-accessories', action='store_true', help='Build accessory colors from the selected ISO material records')
    inputs.add_argument('--accessories', type=Path, help='Indexed uniform ZIP from export_ncaa_uniform_hd.py')
    parser.add_argument('--evidence', type=Path, action='append', default=[], help='Live capture palette audit JSON')
    args = parser.parse_intermixed_args()
    if bool(args.accessories) != bool(args.evidence):
        parser.error('--accessories and --evidence are required together')
    try:
        args.output.write_bytes(build(args.iso, args.slots, args.field, args.accessories, args.evidence, args.iso_accessories))
    except (OSError, ValueError) as error:
        parser.exit(1, str(error) + '\n')
