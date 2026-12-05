#!/usr/bin/env python3
"""Export HD color variants for uniform palettes observed in GPU captures."""

import argparse
from collections import Counter, defaultdict
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import zipfile

from PIL import Image

from export_ncaa_uniform_hd import CSM1, STANDARD, add_image, color_plane


def source_indices(source, plane):
    with Image.open(io.BytesIO(source.read(plane['indices']))) as image:
        indices = image.resize(tuple(plane['source_size']), Image.Resampling.NEAREST).tobytes()
    if hashlib.sha256(indices).hexdigest() != plane['source_indices_sha256']:
        raise ValueError('Indexed plane does not match its source fingerprint')
    return indices


def infer_palettes(source, records, evidence):
    observed = defaultdict(lambda: defaultdict(set))
    checks = set()
    for report in evidence:
        for hit in json.loads(report.read_text()):
            record = records.get(hit['slot'])
            if not record or '|'.join(record.get('materials', ())) != STANDARD:
                continue
            key = hit['slot'], hit['material'], hit['level'], hit['palette']
            if key in checks:
                continue
            matches = [p for p in record['planes']
                       if (p['material'], p['level']) == (hit['material'], hit['level'])]
            if len(matches) != 1 or not 0 <= hit['palette'] < len(record['palettes']):
                raise ValueError(f'Invalid palette evidence for uniform slot {hit["slot"]}')
            plane, = matches
            indices = source_indices(source, plane)
            bits = plane['index_bits']
            rgba = source.read(record['palettes'][hit['palette']])
            indexed = Image.frombytes('P', tuple(plane['source_size']), indices.translate(CSM1) if bits == 8 else indices)
            indexed.putpalette(rgba, 'RGBA')
            actual = hashlib.sha256(indexed.convert('RGBA').tobytes()).hexdigest()
            if actual != hit['rgba_sha256']:
                raise ValueError(f'Palette evidence differs from slot {hit["slot"]}')
            observed[hit['material']][hit['palette']].add(hit['slot'])
            checks.add(key)
    return {material: sorted(palette for palette, slots in candidates.items() if len(slots) >= 2)
            for material, candidates in observed.items()}


def expand(source_path, destination, evidence):
    if destination.exists():
        raise ValueError('Choose a new output ZIP path')
    with zipfile.ZipFile(source_path) as source:
        raw_manifest = source.read('manifest.json')
        records = {r['slot']: r for r in json.loads(raw_manifest)['records']}
        rules = infer_palettes(source, records, evidence)
        saved, catalog, counts = set(), [], Counter()
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=destination.name + '.',
                                        delete=False) as scratch:
            temporary = Path(scratch.name)
            try:
                with zipfile.ZipFile(scratch, 'w') as output:
                    for record in records.values():
                        if '|'.join(record.get('materials', ())) != STANDARD or len(record['palettes']) != 27:
                            continue
                        expanded = []
                        for plane in record['planes']:
                            palettes = rules.get(plane['material'], ())
                            if 'color' in plane or not palettes:
                                continue
                            width, height = plane['source_size']
                            bits = plane['index_bits']
                            variants = []
                            indices = None
                            for palette in palettes:
                                palette_path = record['palettes'][palette]
                                path = (f'color/{width}x{height}-{plane["source_indices_sha256"]}-'
                                        f'{Path(palette_path).stem}.png')
                                if path not in saved:
                                    if indices is None:
                                        indices = source_indices(source, plane)
                                    image = color_plane(indices, (width, height), bits, source.read(palette_path))
                                    add_image(output, saved, path, image.resize(tuple(plane['upscale_size']),
                                                                                Image.Resampling.LANCZOS))
                                variants.append(dict(palette=palette, color=path))
                            expanded.append(dict(plane, colors=variants))
                            counts['new_color_planes'] += 1
                            counts['palette_variants'] += len(variants)
                        if expanded:
                            catalog.append(dict(slot=record['slot'], planes=expanded))
                            counts['slots'] += 1
                        if expanded and counts['slots'] % 100 == 0:
                            print(f'Expanded palettes for {counts["slots"]} uniform records', file=sys.stderr, flush=True)
                    counts['unique_color_files'] = len(saved)
                    output.writestr('manifest.json', json.dumps(dict(
                        base_archive=source_path.name, base_manifest_sha256=hashlib.sha256(raw_manifest).hexdigest(),
                        counts=counts, observed_palettes=rules, records=catalog)), compress_type=zipfile.ZIP_DEFLATED)
                temporary.replace(destination)
            finally:
                if temporary.exists():
                    temporary.unlink()
    return dict(counts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('uniform_zip', type=Path)
    parser.add_argument('output_zip', type=Path)
    parser.add_argument('evidence', type=Path, nargs='+', help='Reports from audit_ncaa_uniform_palettes.py')
    args = parser.parse_args()
    try:
        print(json.dumps(expand(args.uniform_zip, args.output_zip, args.evidence), indent=2))
    except (OSError, ValueError) as error:
        parser.exit(1, str(error) + '\n')
