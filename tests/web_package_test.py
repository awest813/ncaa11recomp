#!/usr/bin/env python3
"""A release must not inherit private files or a preloaded game executable."""
import contextlib
import csv
import gzip
import importlib.util
import io
import json
from pathlib import Path
import struct
import tempfile

root = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('package_web', root / 'scripts/package_web.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
with tempfile.TemporaryDirectory() as folder:
    base = Path(folder)
    names = base / 'shortened-names.csv'
    module.write_shortened_names(names, [{'id': 3, 'name': 'Alabama'}, {'id': 4, 'name': 'Unused'}],
                                 {'fullNames': {3: {'2|25|Steve Mboumoua': 'Steve Bolo Mboumoua',
                                                    '3|1|Ryan C-Williams': 'Ryan Coleman-Williams'}}})
    with names.open(encoding='utf-8', newline='') as source:
        assert list(csv.reader(source)) == [
            ['School', 'Jersey', 'Roster name', 'In-game name'],
            ['Alabama', '1', 'Ryan Coleman-Williams', 'Ryan C-Williams'],
            ['Alabama', '25', 'Steve Bolo Mboumoua', 'Steve Mboumoua'],
        ]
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
    assert (out / 'Play.command').stat().st_mode & 0o111
    assert (out / 'Play.cmd').is_file()
    assert not {'Play.command', 'Play.cmd', 'serve.py'} & names
    preview = importlib.util.spec_from_file_location('preview', out / 'serve.py')
    launcher = importlib.util.module_from_spec(preview)
    preview.loader.exec_module(launcher)
    launcher.verify_release(public)
    js = public / 'ps2web.js'
    initial = js.read_bytes()
    for broken in (b'', bytes(len(initial)), None):
        if broken is None:
            js.unlink()
        else:
            js.write_bytes(broken)
        try:
            launcher.verify_release(public)
        except ValueError as error:
            assert 'ps2web.js' in str(error)
        else:
            raise AssertionError('Damaged or missing player files accepted')
    js.write_bytes(initial)
    launcher.verify_release(public)
    release = json.loads((public / 'release.json').read_text())
    assert release['isoOnly'] and release['files']['ps2web.data']['bytes'] == len(boot + info)
    assert 'branding.n11brand' not in names
    assert 'start-menu.n11title' not in names
    (build / 'ps2web.html').write_bytes(
        b'<html><meta id="original-uniforms" content=""><meta content=""id=bundled-logo-pack><meta id="bundled-heading-font" content="">'
        b'<meta id="bundled-score-font" content=""><meta id="bundled-controller-prompts" content="">'
        b'<meta id="bundled-title-pack" content=""><meta id="bundled-menu-font" content=""></html>')
    pack = base / 'logos.n11brand'
    font = base / 'heading.n11font'
    mask = b'N11FONT1' + bytes([255]) * (512 * 254)
    font.write_bytes(mask)
    score = base / 'score.n11font'
    score_mask = b'N11DIGT1' + bytes([255]) * (512 * 192)
    score.write_bytes(score_mask)
    prompts = base / 'lettered.n11pad'
    prompt_pack = b'N11PAD01' + bytes(6 * 128 * 128 * 4)
    prompts.write_bytes(prompt_pack)
    logo_bytes = b'N11BRND4' + struct.pack('<I', 1) + bytes(4 * (128**2 + 512**2))
    pack.write_bytes(logo_bytes)
    private = base / 'private'
    title = base / 'start-menu.n11title'
    title_bytes = b'N11TITLE' + bytes((512 * 256 + 256 * 32) * 16 * 4)
    # Leave the blank pixel area sparse on filesystems that support it.
    with title.open('wb') as fixture:
        fixture.write(b'N11TITLE')
        fixture.truncate(len(title_bytes))
    menu_font = base / 'menu-lettering.n11font'
    menu_bytes = b'N11MENU1' + bytes([255]) * (512 * 368)
    menu_font.write_bytes(menu_bytes)
    with contextlib.redirect_stdout(io.StringIO()):
        module.package(build, private, pack, font, score, prompts, title, menu_font, original_uniforms=True)
    assert json.loads((private / "public/release.json").read_text())["originalUniforms"]
    assert b'<meta id="original-uniforms" content="enabled">' in (private / "public/index.html").read_bytes()
    assert (private / 'public/branding.n11brand').read_bytes() == logo_bytes
    assert b'<meta id="bundled-logo-pack" content="available">' in (private / 'public/index.html').read_bytes()
    assert b'<meta id="bundled-heading-font" content="available">' in (private / 'public/index.html').read_bytes()
    assert (private / 'public/team-heading.n11font').read_bytes() == mask
    assert b'<meta id="bundled-score-font" content="available">' in (private / 'public/index.html').read_bytes()
    assert (private / 'public/score-digits.n11font').read_bytes() == score_mask
    assert b'<meta id="bundled-controller-prompts" content="available">' in (private / 'public/index.html').read_bytes()
    assert (private / 'public/lettered-prompts.n11pad').read_bytes() == prompt_pack
    assert (private / 'public/start-menu.n11title').read_bytes() == title_bytes
    assert b'<meta id="bundled-title-pack" content="available">' in (private / 'public/index.html').read_bytes()
    assert (private / 'public/menu-lettering.n11font').read_bytes() == menu_bytes
    assert b'<meta id="bundled-menu-font" content="available">' in (private / 'public/index.html').read_bytes()
    assert json.loads((private / 'public/release.json').read_text())['bundledTitlePack'] == 'start-menu.n11title'
    assert (private / 'public/index.html').read_bytes() == (private / 'public/ps2web.html').read_bytes()
    combined = b'N11MENU2' + menu_bytes[8:] + bytes([128]) * (512 * 500)
    menu_font.write_bytes(combined)
    try:
        module.package(build, base / 'old-shell', menu_font=menu_font)
    except ValueError as error:
        assert 'play-call font support' in str(error)
    else:
        raise AssertionError('Combined mask accepted by an older launcher')
    shell = build / 'ps2web.html'
    registry = base / 'team-art.n11gz'
    shell.write_bytes(shell.read_bytes().replace(b'</html>', b'<meta id="bundled-field-logos" content=""></html>'))
    for groups in (1, 2, 7):
        directory_words = 8196 + 6
        raw = b'N11MARK1' + struct.pack('<5I', groups, 4096, 1, directory_words, 0)
        registry.write_bytes(gzip.compress(raw + bytes((directory_words - 4) * 4)))
        if groups == 1:
            try:
                module.package(build, base / 'older-indexed', team_art=registry)
            except ValueError as error:
                assert 'indexed menu logo support' in str(error)
            else:
                raise AssertionError('Indexed menu silently disabled by an older shell')
            shell.write_bytes(shell.read_bytes().replace(b'</html>', b'<!-- indexed-menu --></html>'))
        release_dir = base / f'registry-{groups}'
        with contextlib.redirect_stdout(io.StringIO()):
            module.package(build, release_dir, team_art=registry)
        html = (release_dir / 'public/index.html').read_bytes()
        assert (b'<meta id="bundled-logo-pack" content="indexed-menu">' in html) == bool(groups & 1)
        assert not (release_dir / 'public/branding.n11brand').exists()
        assert (release_dir / 'public/team-art.n11gz').read_bytes() == registry.read_bytes()
    shell.write_bytes(shell.read_bytes().replace(b'</html>', b'<script>const version="N11MENU2"</script></html>'))
    with contextlib.redirect_stdout(io.StringIO()):
        module.package(build, base / 'play-call', menu_font=menu_font)
    assert (base / 'play-call/public/menu-lettering.n11font').read_bytes() == combined
    menu_font.write_bytes(combined[:-1])
    try:
        module.package(build, base / 'short-play-call', menu_font=menu_font)
    except ValueError as error:
        assert 'menu mask' in str(error)
    else:
        raise AssertionError('Truncated play-call lettering accepted')
    menu_font.write_bytes(menu_bytes)
    extended_prompts = b'N11PAD02' + bytes(8 * 128 * 128 * 4)
    prompts.write_bytes(extended_prompts)
    with contextlib.redirect_stdout(io.StringIO()):
        module.package(build, base / 'shoulders', controller_prompts=prompts)
    assert (base / 'shoulders/public/lettered-prompts.n11pad').read_bytes() == extended_prompts
    assert b'<meta id="bundled-controller-prompts" content="with-bumpers">' in (base / 'shoulders/public/index.html').read_bytes()
    replay_prompts = b'N11PAD03' + bytes((17 * 128 * 128 + 1024 * 128) * 4)
    prompts.write_bytes(replay_prompts)
    with contextlib.redirect_stdout(io.StringIO()):
        module.package(build, base / 'replay', controller_prompts=prompts)
    assert (base / 'replay/public/lettered-prompts.n11pad').read_bytes() == replay_prompts
    prompts.write_bytes(replay_prompts[:-1] + b'\x81')
    try:
        module.package(build, base / 'broken-replay', controller_prompts=prompts)
        raise AssertionError('Invalid replay prompt alpha accepted')
    except ValueError:
        pass
    pack.write_bytes(logo_bytes[:-1])
    try:
        module.package(build, base / 'broken-logo-pack', pack)
        raise AssertionError('Truncated default logo pack accepted')
    except ValueError:
        pass
    font.write_bytes(mask[:-1] + b'\x81')
    try:
        module.package(build, base / 'broken-heading-mask', heading_font=font)
        raise AssertionError('Invalid heading mask alpha accepted')
    except ValueError:
        pass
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
print('Release allowlist, preload-content gate, private logo pack and overwrite protection passed')
