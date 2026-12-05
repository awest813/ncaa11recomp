#!/usr/bin/env python3
"""Match full RGBA uniform atlases to live draw captures."""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re

from audit_ncaa_assets import Image
from extract_ncaa_uniform_preview import materials
from match_ncaa_asset_captures import archive


def audit(iso, capture, slots):
    by_fingerprint = defaultdict(list)
    disc = Image(iso)
    with disc.file:
        _, span, records = archive(disc, 'DATA/UNIFORM.DAT')
        for slot in slots:
            if not 0 <= slot < len(records):
                raise ValueError(f'Uniform slot {slot} is out of range')
            for name, size, rgba in materials(span, records[slot]):
                by_fingerprint[hashlib.sha256(rgba).hexdigest()].append(
                    dict(slot=slot, material=name, size=list(size)))
    trace = (capture / 'draws.tsv').read_text()
    draws = {fields[0]: fields for line in trace.splitlines()
             if (fields := line.split('\t'))[0].isdigit()}
    sizes = {256 * 256 * 4, 256 * 128 * 4}
    for file, draw in re.findall(r'^texture\t(\S+_psm13\.ppm)\tdraw (\d+)$', trace, re.M):
        path = (capture / file).with_suffix('.rgba')
        if not path.is_file() or path.stat().st_size not in sizes:
            continue
        tex0, tex1 = (int(word, 16) for word in draws[draw][7:9])
        size = [1 << ((tex0 >> 26) & 15), 1 << ((tex0 >> 30) & 15)]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        for source in by_fingerprint.get(digest, ()):
            if size == source['size']:
                yield dict(source, rgba_sha256=digest, draw=int(draw), capture=path.name,
                           gs_maximum_mip=(tex1 >> 2) & 7)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('capture', type=Path)
    parser.add_argument('slots', type=int, nargs='+')
    args = parser.parse_args()
    print(json.dumps(list(audit(args.iso, args.capture, args.slots)), indent=2))
