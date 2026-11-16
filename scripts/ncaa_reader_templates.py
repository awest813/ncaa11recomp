#!/usr/bin/env python3
"""Prepare checked relocatable reader templates from a local captured code image.

The tracked configuration contains hashes and observed placements, not game
code. Build artifacts and the captured source stay local. See docs/templates.md.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


def prepare(config_path, builder, output):
    config = json.loads(config_path.read_text())
    if config.get('format') != 1:
        raise ValueError('Unsupported reader template configuration')
    offset, size = config['offset'], config['bytes']
    if (not isinstance(offset, int) or not isinstance(size, int) or offset < 0
            or not 8 <= size <= (32 << 20) or (offset | size) & 3):
        raise ValueError('Reader range must be positive and word aligned')
    source = config_path.parent / config['source']
    with source.open('rb') as captured:
        captured.seek(offset)
        body = captured.read(size)
    if len(body) != size:
        raise ValueError('Captured image does not contain the entire reader range')
    if hashlib.sha256(body).hexdigest() != config['sha256']:
        raise ValueError('Captured reader bytes do not match the verified code hash')
    placements = []
    for item in config['placements']:
        base = int(item['base'], 16)
        if base < 8 or base + size > 32 << 20 or base & 3:
            raise ValueError('Reader placement must be word aligned inside EE RAM')
        if not re.fullmatch(r'[A-Za-z0-9_-]+', item['label']):
            raise ValueError('Reader placement label contains unsupported characters')
        placements.append((item['label'], base))
    if not placements:
        raise ValueError('At least one observed reader placement is required')
    search_area = config.get('search_area')
    if search_area is not None:
        try:
            begin, end = (int(search_area[key], 16) for key in ('begin', 'end'))
        except (KeyError, TypeError, ValueError):
            raise ValueError('Reader search area must contain hexadecimal begin/end addresses')
        if begin < 8 or end > 32 << 20 or begin >= end or (begin | end) & 3:
            raise ValueError('Reader search area must be word aligned inside EE RAM')
        if any(base < begin or base + size > end for _, base in placements):
            raise ValueError('Reader search area must contain every observed placement')
    if output.exists() and any(not re.fullmatch(r'T[0-9]+\.(bin|txt)|templates\.txt|reader-manifest\.json', p.name)
                               or not p.is_file() or p.is_symlink() for p in output.iterdir()):
        raise ValueError('Refusing to replace a directory containing non-template files')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='ncaa-readers-', dir=output.parent) as temporary:
        stage = Path(temporary)
        blob = stage / 'readers.bin'
        blob.write_bytes(body)
        generated = stage / 'templates'
        generated.mkdir()
        subprocess.run([str(builder.resolve()), f'{placements[0][1]:x}', str(generated), str(blob)], check=True)
        metadata = sorted(generated.glob('T*.txt'))
        if not metadata:
            raise ValueError('Builder produced no reader templates')
        for meta in metadata:
            text = meta.read_text()
            original = [line.split() for line in text.splitlines() if line.startswith('at ')]
            if len(original) != 1:
                raise ValueError('Expected one source occurrence per generated reader template')
            relative = int(original[0][2], 16) - placements[0][1]
            text = '\n'.join(line for line in text.splitlines() if not line.startswith('at ')) + '\n'
            for label, base in placements:
                text += f'at {label} {base + relative:x}\n'
            if search_area is not None:
                text += f'search {begin:x} {end:x}\n'
            meta.write_text(text)
        manifest = dict(format=1, code_sha256=config['sha256'], bytes=size,
                        placements=config['placements'], templates=len(metadata))
        if search_area is not None:
            manifest['search_area'] = dict(begin=f'{begin:08X}', end=f'{end:08X}')
        (generated / 'reader-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
        if output.exists():
            shutil.rmtree(output)
        generated.rename(output)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--builder', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.config, args.builder, args.out), indent=2))
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        parser.exit(1, str(error) + '\n')


if __name__ == '__main__':
    main()
