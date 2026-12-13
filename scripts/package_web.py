#!/usr/bin/env python3
"""Create an allowlisted ISO-only static release; never copy a build directory."""
import argparse
import csv
import gzip
import html as markup
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct


def write_opening_schedule(path, guide, plan):
    names = {row['id']: row['name'] for row in guide}
    with path.open('w', encoding='utf-8', newline='') as output:
        writer = csv.writer(output)
        writer.writerow(['Week', 'Away', 'Home', 'Matchup', 'Published week', 'Neutral in 2026'])
        for week, games in enumerate(plan['openingWeeks'], 1):
            for away, home, published, neutral in sorted(games, key=lambda game: names[game[1]]):
                status = 'Substitute' if not published else 'Scheduled' if published == week else 'Moved'
                writer.writerow([week, names[away], names[home], status, published or '',
                                 ('Yes' if neutral else 'No') if published else ''])


def write_shortened_names(path, guide, plan):
    """Keep the printable name key in sync with the embedded roster."""
    with path.open('w', encoding='utf-8', newline='') as output:
        writer = csv.writer(output)
        writer.writerow(['School', 'Jersey', 'Roster name', 'In-game name'])
        for school in sorted(guide, key=lambda row: row['name']):
            names = plan['fullNames'].get(school['id'], {})
            rows = []
            for key, full in names.items():
                _, number, short = key.split('|', 2)
                rows.append([school['name'], int(number), full, short])
            writer.writerows(sorted(rows))


def enable_bundled_asset(html, marker_id, content=b'available'):
    marker = rb'<meta\b(?=[^>]*\bid=(?:"' + marker_id + rb'"|' + marker_id + rb')(?=\s|>))[^>]*>'
    html, markers = re.subn(marker, lambda _: b'<meta id="' + marker_id + b'" content="' + content + b'">', html)
    if markers != 1:
        raise ValueError('Rebuild the launcher with bundled asset support')
    return html


def package(build, output, private_logo_pack=None, heading_font=None, score_font=None, controller_prompts=None,
            title_pack=None, menu_font=None, original_uniforms=False, team_art=None, logos_only=False, blue_bloods=False):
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
    guide_sheet = None
    if blue_bloods:
        if controller_prompts or private_logo_pack or not team_art or b'blue-bloods' not in html:
            raise ValueError('Use the season launcher and 2026 team artwork without legacy logos or controller packs')
        logos_only = True
        from ncaa_conferences import display_guide
        html = enable_bundled_asset(html, b'blue-bloods', b'2026')
        marker = b'/* SEASON_PLAYOFF */'
        if html.count(marker) != 1 or not re.fullmatch('[0-9a-f]{64}', info.get('elfSha256', '')):
            raise ValueError('Rebuild with the playoff launcher and game fingerprint')
        playoff = (Path(__file__).resolve().parents[1] / 'web/playoff.js').read_bytes()
        from ncaa_dynasty import dynasty_plan
        dynasty = (Path(__file__).resolve().parents[1] / 'web/dynasty.js').read_bytes()
        announcer = (Path(__file__).resolve().parents[1] / 'web/announcer.js').read_bytes()
        lineup = (Path(__file__).resolve().parents[1] / 'web/lineup.js').read_bytes()
        equipment = (Path(__file__).resolve().parents[1] / 'web/equipment.js').read_bytes()
        season = dynasty_plan()
        plan = json.dumps(season, separators=(',', ':')).encode()
        html = html.replace(marker, announcer + b'\ninstallStadiumAnnouncer(roster);\n' + lineup + b'\n' + equipment + b'\n' + dynasty + b'\ninstallDynasty(' + plan + b',roster);\n' + playoff + b"\n  mountPlayoff(roster, '" + info['elfSha256'].encode() +
                            b"', () => setMenu(true, document.getElementById('launch-playoff'), 'playoff-toggle'), closeMenu);")
        guide_rows = display_guide()
        featured_count = sum(row['tier'] is not None for row in guide_rows)
        fcs_count = sum(row['division'] == 'FCS' and row['level'] != 'Inactive' for row in guide_rows)
        guide = json.dumps(guide_rows, separators=(',', ':'))
        html = enable_bundled_asset(html, b'conference-data', markup.escape(guide).encode())
    if logos_only:
        if not team_art or b'logos-only' not in html:
            raise ValueError('Custom logos require --team-art and a launcher with logos-only support')
        original_uniforms = True
        html = enable_bundled_asset(html, b'original-uniforms', b'logos-only')
    elif original_uniforms:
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
            if buckets != 4096 or not 0 < count <= 8192 or pool != 8196+6*count or pool+words > (128<<18):
                raise ValueError('Invalid team artwork directory')
            remaining = (pool+words-4)*4
            if blue_bloods:
                descriptors = src.read((pool - 4) * 4)
                remaining -= len(descriptors)
                if len(descriptors) != (pool - 4) * 4:
                    raise ValueError('Truncated team artwork directory')
                entries = list(struct.iter_unpack('<6I', descriptors[8192*4:]))
                shirt_count = sum(dim == 0x01000100 and group == 4 and scale == 2
                                  for _, dim, _, _, scale, group in entries)
                # Kentucky, Louisville, Mississippi State and JMU have HD
                # shirts. JMU moves out of the native FCS texture count.
                regional = header[:8] == b'N11MARK2' and shirt_count == 2 * (featured_count + 6) + 2
                if regional:
                    featured_count += 4
                    fcs_count -= 1
                extended = header[:8] == b'N11MARK2' and shirt_count == 2 * (featured_count + 2) + 1 + int(regional)
                if extended:
                    featured_count += 2
                if groups != 7 or shirt_count != 2 * featured_count + int(extended) + int(regional):
                    raise ValueError('Missing featured home and away jersey textures')
                if any(dim == 0x00800100 and group == 4 for _, dim, _, _, _, group in entries):
                    helmets = sum(dim == 0x00800100 and group == 4 and scale == 2 for _, dim, _, _, scale, group in entries)
                    native_kits = sum(dim == 0x01000100 and group == 4 and scale == 1 for _, dim, _, _, scale, group in entries)
                    # Historical editions added 15 pants, then USF's pair.
                    # Both Penn State choices match one additional source.
                    # Five full-size digit sheets also use native 256 px
                    # square textures. The extra shirt is Ole Miss H1.
                    pants_count = native_kits - 2 * fcs_count - (5 if extended else 0)
                    native_shells = sum(dim == 0x00800100 and group == 4 and scale == 1
                                        for _, dim, _, _, scale, group in entries)
                    allowed_pants = (30,) if regional else (22,) if extended else (0, 15, 17, 18)
                    if regional and native_shells:
                        # 43 additional schools. One has separate helmet
                        # sources. Nine reuse a single pants texture.
                        # Newer packs add twelve distinct full-size thigh
                        # sources for nine featured schools. Six share
                        # their home and road source.
                        pants_count -= 86 + 77
                        allowed_pants = (30, 42)
                        if native_shells != 44:
                            raise ValueError('Incomplete Power Four helmets')
                        if pants_count == 42:
                            # The new set has a distinct source at every
                            # distance. Also require the full far-view pack.
                            for size, minimum in ((128, 421), (64, 421), (32, 416)):
                                square = size | (size << 16)
                                if sum(dim == square and group == 4 and scale == 1
                                       for _, dim, _, _, scale, group in entries) < minimum:
                                    raise ValueError('Incomplete distant uniform textures')
                        for row in guide_rows:
                            if row['league'] in ('ACC', 'Big Ten', 'Big 12', 'SEC'):
                                row['powerFour'] = True
                        guide = json.dumps(guide_rows, separators=(',', ':'))
                        html = enable_bundled_asset(html, b'conference-data', markup.escape(guide).encode())
                    if helmets != fcs_count + featured_count or pants_count not in allowed_pants:
                        raise ValueError('Incomplete campus helmets, FCS jerseys or pants')
                    if pants_count == 18 or extended:
                        variant = json.loads(Path(team_art).with_name('penn-state.json').read_text())
                        switches = variant['switches']
                        if (variant['sha256'] != hashlib.sha256(payload).hexdigest() or
                                len(switches) != 8 or len({item[0] for item in switches}) != 8):
                            raise ValueError('Mismatched Penn State uniform data')
                        for index, expected, replacement in switches:
                            entry, field = divmod(index - 8196, 6)
                            if not 0 <= entry < count or field != 3:
                                raise ValueError('Invalid uniform descriptor')
                            _, dim, _, dst, scale, group = entries[entry]
                            pixels = (dim & 65535) * (dim >> 16) * scale**2
                            length = 17 + pixels//8 if scale == 1 else 257 + pixels//4
                            if (group != 4 or expected != dst or replacement < pool or
                                    replacement + (length if header[:8] == b'N11MARK1' else 1) > pool + words):
                                raise ValueError('Invalid uniform texture offset')
                        html = enable_bundled_asset(html, b'penn-state-data', json.dumps(switches).encode())
                    if extended:
                        controls = variant['controls']
                        used = {item[0] for item in switches}
                        required = {'rebel-shirt', 'rebel-shell', 'rebel-pants', 'knights', 'frogs', 'jackets'}
                        if regional:
                            required.update(('lsu', 'cardinals', 'wildcats'))
                        if set(controls) != required:
                            raise ValueError('Missing school uniform controls')
                        for item in controls.values():
                            if not item['rows'] or len(item['labels']) < 3:
                                raise ValueError('Missing uniform options')
                            for index, expected, *choices in item['rows']:
                                entry, field = divmod(index - 8196, 6)
                                if (index in used or not 0 <= entry < count or field != 3 or
                                        entries[entry][5] != 4 or entries[entry][3] != expected or
                                        len(choices) != len(item['labels']) - 2 or
                                        any(not pool <= x < pool + words for x in choices)):
                                    raise ValueError('Invalid school uniform redirect')
                                used.add(index)
                        if regional:
                            tags = json.loads(Path(__file__).with_name('ncaa_uniform_tags.json').read_text())
                            for name, tag in tags.items():
                                item = controls[name]
                                if len(item['rows']) != len(tag['changes']) or len(item['labels']) != 3:
                                    raise ValueError('Unexpected shared uniform control')
                                item['tag'] = tag
                            gear = (Path(__file__).resolve().parents[1] / 'web/auto_gear.js').read_bytes()
                            html = html.replace(b'/* SEASON_GEAR */', gear)
                        html = enable_bundled_asset(html, b'kit-options', markup.escape(json.dumps(controls)).encode())
                    html = enable_bundled_asset(html, b'campus-kits', b'2026')
                    sheet = Path(team_art).with_name('school-guide.png')
                    if sheet.is_symlink():
                        raise ValueError('Stage school-guide.png as a regular file to include school marks')
                    if sheet.is_file():
                        guide_sheet = sheet.read_bytes()
                        if (guide_sheet[:8] != b'\x89PNG\r\n\x1a\n' or
                                guide_sheet[16:24] != struct.pack('>II', 1536, 1248)):
                            raise ValueError('Unexpected school guide image')
                        html = enable_bundled_asset(html, b'guide-marks', b'school-guide.png')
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
    if guide_sheet:
        (public / 'school-guide.png').write_bytes(guide_sheet)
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
    for launcher in ('Play.command', 'Play.cmd'):
        shutil.copy(root / 'deploy' / launcher, output / launcher)
    if blue_bloods:
        docs = root / 'docs/hd'
        write_opening_schedule(output / 'schedule-2026.csv', guide_rows, season)
        write_shortened_names(output / 'shortened-names.csv', guide_rows, season)
        from check_ncaa_packaged_names import check as check_packaged_names
        check_packaged_names(output)
        shutil.copyfile(docs / 'season-start.md', output / 'README.md')
        shutil.copyfile(root / 'docs/deployment.md', output / 'Deployment.md')
        for guide_name in ('dynasty-2026.md', 'playoff-mode.md', 'season-performance.md', 'season-uniforms.md'):
            shutil.copyfile(docs / guide_name, output / guide_name)
    else:
        shutil.copyfile(root / 'docs/deployment.md', output / 'README.md')
    shutil.copyfile(root / 'LICENSE', output / 'LICENSE')
    files = {p.name: dict(bytes=p.stat().st_size, sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(public.iterdir())}
    release = dict(format=1, game='NCAA Football 11 (USA)', bootId='SLUS_219.32', isoOnly=True, files=files)
    if team_art:
        release['bundledTeamArtwork'] = 'team-art.n11gz'
    if blue_bloods:
        release['jerseySeason'] = 2026
        if guide_sheet:
            release['bundledGuideMarks'] = 'school-guide.png'
    elif logos_only:
        release['logosOnly'] = True
    if original_uniforms and not blue_bloods:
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
    parser.add_argument('--blue-bloods', action='store_true', help='Enable the 2026 jersey switch with matching team artwork')
    parser.add_argument('--logos-only', action='store_true', help='Default to original uniforms, menus and prompts with custom team artwork')
    parser.add_argument('--original-uniforms', action='store_true', help='Enable HD artwork defaults and keep original uniform textures')
    args = parser.parse_args()
    try:
        package(args.build, args.out, args.private_logo_pack, args.heading_font, args.score_font,
                args.controller_prompts, args.title_pack, args.menu_font, args.original_uniforms, args.team_art, args.logos_only, args.blue_bloods)
    except (OSError, ValueError) as error:
        parser.exit(1, str(error) + '\n')


if __name__ == '__main__':
    main()
