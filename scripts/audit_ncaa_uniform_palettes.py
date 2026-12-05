#!/usr/bin/env python3
"""Match indexed uniform planes and palette choices to full live RGBA captures."""

import argparse
from collections import defaultdict
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile
import zipfile

from PIL import Image

from export_ncaa_uniform_hd import CSM1


def test_colors(source, slots):
    manifest = json.loads(source.read('manifest.json'))
    fingerprints = defaultdict(list)
    for record in manifest['records']:
        if record['slot'] not in slots or record.get('empty'):
            continue
        palettes = [source.read(path) for path in record['palettes']]
        for plane in record['planes']:
            width, height = plane['source_size']
            if width > 1024 or height > 1024 or width & (width - 1) or height & (height - 1):
                continue
            with Image.open(io.BytesIO(source.read(plane['indices']))) as image:
                indices = image.resize((width, height), Image.Resampling.NEAREST).tobytes()
            bits = plane['index_bits']
            raw = Image.frombytes('P', (width, height), indices.translate(CSM1) if bits == 8 else indices)
            for index, rgba in enumerate(palettes):
                if len(rgba) != 4 * (1 << bits):
                    continue
                raw.putpalette(rgba, 'RGBA')
                fingerprint = hashlib.sha256(raw.convert('RGBA').tobytes()).hexdigest()
                fingerprints[width, height, bits, fingerprint].append(dict(
                    slot=record['slot'], material=plane['material'], level=plane['level'],
                    palette=index, rgba_sha256=fingerprint))
    return fingerprints


def capture_hits(capture, archive, fingerprints):
    trace = (capture / 'draws.tsv').read_text()
    draws = {fields[0]: fields for line in trace.splitlines()
             if (fields := line.split('\t'))[0].isdigit()}
    textures = {}
    for name, draw in re.findall(r'^texture\t(\S+_psm1[34]\.ppm)\tdraw (\d+)$', trace, re.M):
        tex0 = int(draws[draw][7], 16)
        bits = 8 if (tex0 >> 20) & 63 == 19 else 4
        width, height = 1 << ((tex0 >> 26) & 15), 1 << ((tex0 >> 30) & 15)
        textures[Path(name).with_suffix('.rgba').name] = (int(draw), width, height, bits)

    def match(name, rgba):
        draw, w, h, bits = textures[name]
        if len(rgba) == w * h * 4:
            digest = hashlib.sha256(rgba).hexdigest()
            for candidate in fingerprints.get((w, h, bits, digest), ()):
                yield dict(candidate, draw=draw, capture=name)

    if archive:
        with tarfile.open(archive, 'r|*') as files:
            for member in files:
                name = Path(member.name).name
                if member.isfile() and name in textures:
                    with files.extractfile(member) as stream:
                        yield from match(name, stream.read())
    else:
        for name in textures:
            path = capture / name
            if path.is_file():
                yield from match(name, path.read_bytes())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('uniform_zip', type=Path)
    parser.add_argument('capture', type=Path, help='Capture directory containing draws.tsv')
    parser.add_argument('slots', type=int, nargs='+')
    parser.add_argument('--texture-archive', type=Path, help='Optional tar archive of the captured RGBA files')
    args = parser.parse_args()
    with zipfile.ZipFile(args.uniform_zip) as source:
        fingerprints = test_colors(source, set(args.slots))
    print(json.dumps(list(capture_hits(args.capture, args.texture_archive, fingerprints)), indent=2))
