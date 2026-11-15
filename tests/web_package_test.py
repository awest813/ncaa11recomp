#!/usr/bin/env python3
"""A release must not inherit private files or a preloaded game executable."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile

root = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('package_web', root / 'scripts/package_web.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
with tempfile.TemporaryDirectory() as folder:
    base = Path(folder)
    build = base / 'build'
    build.mkdir()
    info = b'{"isoBoot":true,"elfBytes":52,"elfSha256":"test","elfChecksum":0}\n'
    boot = b'cdrom0:\\SLUS_219.32;1\n'
    (build / 'game-build.json').write_bytes(info)
    (build / 'boot.txt').write_bytes(boot)
    for name, data in [('ps2web.html', b'<html></html>'), ('ps2web.js', b'// runtime'), ('ps2web.wasm', b'\0asm\1\0\0\0'), ('ps2web.data', boot + info), ('private.ps2', b'save'), ('private.state', b'snapshot'), ('disc.iso', b'disc')]:
        (build / name).write_bytes(data)
    out = base / 'release'
    with contextlib.redirect_stdout(io.StringIO()):
        module.package(build, out)
    public = out / 'public'
    names = {p.name for p in public.iterdir()}
    assert not names & {'private.ps2', 'private.state', 'disc.iso', 'core.elf', 'game-build.json', 'boot.txt'}
    assert {'index.html', 'ps2web.wasm', '_headers', 'release.json'} <= names
    release = json.loads((public / 'release.json').read_text())
    assert release['isoOnly'] and release['files']['ps2web.data']['bytes'] == len(boot + info)
    try:
        module.package(build, out)
        raise AssertionError('Existing release was overwritten')
    except ValueError:
        pass
    (build / 'ps2web.data').write_bytes(boot + info + b'\x7fELFsecret executable')
    try:
        module.package(build, base / 'unsafe')
        raise AssertionError('Bundled executable accepted')
    except ValueError:
        pass
    assert not (base / 'unsafe').exists()
print('Release allowlist, preload-content gate, asset manifest and overwrite protection passed')
