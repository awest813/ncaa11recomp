#!/usr/bin/env python3
"""Create an allowlisted ISO-only static release; never copy a build directory."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import shutil


def package(build, output):
    build, output = Path(build).resolve(), Path(output).resolve()
    info_bytes = (build / 'game-build.json').read_bytes()
    info = json.loads(info_bytes)
    if info.get('isoBoot') is not True:
        raise ValueError('Rebuild NCAA 11 in ISO-only mode before packaging')
    boot = (build / 'boot.txt').read_bytes()
    if (build / 'ps2web.data').read_bytes() not in (boot + info_bytes, info_bytes + boot):
        raise ValueError('Preload data contains unexpected content; refusing to package game assets')
    names = ['ps2web.html', 'ps2web.js', 'ps2web.wasm', 'ps2web.data']
    for name in names:
        path = build / name
        if path.is_symlink() or not path.is_file():
            raise ValueError('Missing or linked release artifact: ' + name)
    if output.exists():
        raise ValueError('Output already exists; use a new release directory')
    public = output / 'public'
    public.mkdir(parents=True)
    for name in names:
        shutil.copyfile(build / name, public / name)
    shutil.copyfile(public / 'ps2web.html', public / 'index.html')
    for name in ['ps2web.js', 'ps2web.wasm', 'ps2web.data']:
        (public / (name + '.gz')).write_bytes(gzip.compress((public / name).read_bytes(), compresslevel=9, mtime=0))
    root = Path(__file__).resolve().parent.parent
    shutil.copyfile(root / 'deploy/_headers', public / '_headers')
    shutil.copyfile(root / 'deploy/nginx.conf', output / 'nginx.conf')
    shutil.copyfile(root / 'scripts/serve_release.py', output / 'serve.py')
    shutil.copyfile(root / 'docs/deployment.md', output / 'README.md')
    shutil.copyfile(root / 'LICENSE', output / 'LICENSE')
    files = {p.name: dict(bytes=p.stat().st_size, sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(public.iterdir())}
    release = dict(format=1, game='NCAA Football 11 (USA)', bootId='SLUS_219.32', isoOnly=True, files=files)
    (public / 'release.json').write_text(json.dumps(release, indent=2) + '\n')
    print(json.dumps(dict(output=str(output), files=len(files), preloadedBytes=len(boot + info_bytes), wasmBytes=files['ps2web.wasm']['bytes']), indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    try:
        package(args.build, args.out)
    except (OSError, ValueError) as error:
        parser.exit(1, str(error) + '\n')


if __name__ == '__main__':
    main()
