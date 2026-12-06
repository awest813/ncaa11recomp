#!/usr/bin/env python3
"""Create an allowlisted ISO-only static release; never copy a build directory."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct


def enable_bundled_asset(html, marker_id, content=b'available'):
    marker = rb'<meta\b(?=[^>]*\bid=(?:"' + marker_id + rb'"|' + marker_id + rb')(?=\s|>))[^>]*>'
    html, markers = re.subn(marker, b'<meta id="' + marker_id + b'" content="' + content + b'">', html)
    if markers != 1:
        raise ValueError('Rebuild the launcher with bundled asset support')
    return html


def package(build, output, private_logo_pack=None, heading_font=None, score_font=None, controller_prompts=None,
            title_pack=None, menu_font=None, original_uniforms=False, team_art=None):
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
    html = (build / 'ps2web.html').read_bytes()
    if original_uniforms:
        html = enable_bundled_asset(html, b'original-uniforms', b'enabled')
    if private_logo_pack:
        private_logo_pack = Path(private_logo_pack)
        with private_logo_pack.open('rb') as source:
            header = source.read(12)
        count = struct.unpack_from('<I', header, 8)[0] if len(header) == 12 else 0
        logo_bytes = 4 * (128**2 + 512**2)
        if (header[:8] != b'N11BRND4' or not 1 <= count <= 30
                or private_logo_pack.stat().st_size != 12 + count * logo_bytes):
            raise ValueError('Expected an intact NCAA 11 library logo pack for the private launcher')
        # Emscripten may reorder the attributes and remove optional quotes.
        html = enable_bundled_asset(html, b'bundled-logo-pack')
    font_artifacts = {}
    for source, kind, name, signature, rows in (
        (heading_font, 'heading', 'team-heading.n11font', b'N11FONT1', 254),
        (score_font, 'score', 'score-digits.n11font', b'N11DIGT1', 192),
        (menu_font, 'menu', 'menu-lettering.n11font', b'N11MENU1', 368),
    ):
        if not source:
            continue
        mask = Path(source).read_bytes()
        if kind == 'menu' and mask[:8] == b'N11MENU2':
            signature = b'N11MENU2'
            rows += 500  # The play-call atlas has 125 active rows at 4×.
            if b'N11MENU2' not in html:
                raise ValueError('Rebuild the launcher with play-call font support')
        if (len(mask) != 8 + 512 * rows or mask[:8] != signature
                or any(value > 128 and value != 255 for value in mask[8:])):
            raise ValueError(f'Expected a valid NCAA 11 open-font {kind} mask')
        html = enable_bundled_asset(html, f'bundled-{kind}-font'.encode())
        font_artifacts[name] = mask
    if controller_prompts:
        prompts = Path(controller_prompts).read_bytes()
        pixels = {b'N11PAD01': 6 * 128 * 128, b'N11PAD02': 8 * 128 * 128,
                  b'N11PAD03': 17 * 128 * 128 + 1024 * 128,
                  b'N11PAD04': 17 * 128 * 128 + 1024 * 128 + 5 * 64 * 64 * 17,
                  b'N11PAD05': 17 * 128 * 128 + 1024 * 128 + 256 * 256 + 5 * 64 * 64 * 17}.get(prompts[:8], 0)
        if (not pixels or len(prompts) != 8 + pixels * 4
                or any(alpha > 128 for alpha in prompts[11::4])):
            raise ValueError('Expected a valid NCAA 11 lettered controller prompt pack')
        html = enable_bundled_asset(html, b'bundled-controller-prompts',
                                    b'available' if prompts[:8] == b'N11PAD01' else b'with-bumpers')
    if title_pack:
        title = Path(title_pack).read_bytes()
        if title[:8] != b'N11TITLE' or len(title) != 8 + (512 * 256 + 256 * 32) * 16 * 4:
            raise ValueError('Expected a valid NCAA 11 title pack')
        html = enable_bundled_asset(html, b'bundled-title-pack')
    if team_art:
        payload = Path(team_art).read_bytes()
        with gzip.open(team_art,'rb') as src:
            header = src.read(28)
            if len(header) != 28 or header[:8] not in (b'N11MARK1', b'N11MARK2'):
                raise ValueError('Invalid team artwork pack')
            groups, buckets, count, pool, words = struct.unpack_from('<5I',header,8)
            if buckets != 4096 or not 0 < count <= 4096 or pool != 8196+6*count or pool+words > (128<<18):
                raise ValueError('Invalid team artwork directory')
            remaining = (pool+words-4)*4
            while remaining:
                chunk = src.read(min(remaining,1<<20))
                if not chunk: raise ValueError('Truncated team artwork')
                remaining -= len(chunk)
            if src.read(1): raise ValueError('Unexpected team artwork data')
        html = enable_bundled_asset(html, b'bundled-field-logos')
        if groups & 1 and not private_logo_pack:
            if b'indexed-menu' not in html:
                raise ValueError('Rebuild the launcher with indexed menu logo support')
            html = enable_bundled_asset(html, b'bundled-logo-pack', b'indexed-menu')
    if output.exists():
        raise ValueError('Output already exists; use a new release directory')
    public = output / 'public'
    public.mkdir(parents=True)
    for name in names:
        shutil.copyfile(build / name, public / name)
    (public / 'ps2web.html').write_bytes(html)
    (public / 'index.html').write_bytes(html)
    if private_logo_pack:
        shutil.copyfile(private_logo_pack, public / 'branding.n11brand')
    for name, mask in font_artifacts.items():
        (public / name).write_bytes(mask)
    if controller_prompts:
        (public / 'lettered-prompts.n11pad').write_bytes(prompts)
    if team_art:
        (public / 'team-art.n11gz').write_bytes(payload)
    if title_pack:
        (public / 'start-menu.n11title').write_bytes(title)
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
    if team_art:
        release['bundledTeamArtwork'] = 'team-art.n11gz'
    if original_uniforms:
        release['originalUniforms'] = True
    if private_logo_pack:
        release['bundledLogoPack'] = 'branding.n11brand'
    if heading_font:
        release['bundledHeadingFont'] = 'team-heading.n11font'
    if score_font:
        release['bundledScoreFont'] = 'score-digits.n11font'
    if menu_font:
        release['bundledMenuFont'] = 'menu-lettering.n11font'
    if controller_prompts:
        release['bundledControllerPrompts'] = 'lettered-prompts.n11pad'
    if title_pack:
        release['bundledTitlePack'] = 'start-menu.n11title'
    (public / 'release.json').write_text(json.dumps(release, indent=2) + '\n')
    print(json.dumps(dict(output=str(output), files=len(files), preloadedBytes=len(boot + info_bytes), wasmBytes=files['ps2web.wasm']['bytes']), indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--private-logo-pack', type=Path, help='Use this library logo pack by default in a private launcher')
    parser.add_argument('--heading-font', type=Path, help='Bundle an optional open-font heading mask')
    parser.add_argument('--score-font', type=Path, help='Bundle an optional open-font scoreboard mask')
    parser.add_argument('--menu-font', type=Path, help='Bundle an optional open-font menu mask')
    parser.add_argument('--controller-prompts', type=Path, help='Bundle optional ABXY and shoulder prompt textures')
    parser.add_argument('--title-pack', type=Path, help='Bundle supplied art and the generated title prompt')
    parser.add_argument('--team-art', type=Path, help='Bundle indexed school, conference, and stadium artwork')
    parser.add_argument('--original-uniforms', action='store_true', help='Enable HD artwork defaults and keep original uniform textures')
    args = parser.parse_args()
    try:
        package(args.build, args.out, args.private_logo_pack, args.heading_font, args.score_font,
                args.controller_prompts, args.title_pack, args.menu_font, args.original_uniforms, args.team_art)
    except (OSError, ValueError) as error:
        parser.exit(1, str(error) + '\n')


if __name__ == '__main__':
    main()
