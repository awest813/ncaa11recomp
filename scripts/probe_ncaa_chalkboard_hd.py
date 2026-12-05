#!/usr/bin/env python3
"""Build and run an isolated native 720p comparison of the Game Modes texture."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess

from PIL import Image, ImageChops

from audit_ncaa_assets import Image as DiscImage, Span, terf_records
from extract_ncaa_menu_background import CONTAINER, SLOT, decode_one_4bit


ROOT = Path(__file__).resolve().parents[1]


def change(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f'expected one source anchor: {old}')
    return source.replace(old, new, 1)


def export(iso, out):
    disc = DiscImage(iso)
    with disc.file:
        _, _, sector, size = disc.find(CONTAINER)
        archive = Span(disc.file, sector * 2048, size)
        record = terf_records(archive)[0][SLOT]
        source = archive.read(record['offset'], record['bytes'])
    width, height, rgba, indices, palette = decode_one_4bit(source)
    if (width, height) != (300, 210):
        raise ValueError('unexpected source dimensions')
    expected = b''.join(palette[i * 4:i * 4 + 4] for value in indices
                        for i in (value & 15, value >> 4))
    original = Image.frombytes('RGBA', (width, height), rgba)
    hd = original.resize((width * 6, height * 6), Image.Resampling.LANCZOS)
    hd.save(out / 'chalkboard-6x.png')
    packed = bytearray(hd.tobytes())
    packed[3::4] = bytes((alpha + 1) // 2 for alpha in packed[3::4])
    (out / 'chalkboard.rgba').write_bytes(expected + packed)
    return hashlib.sha256(source).hexdigest()


def build(native, out):
    present = (ROOT / 'scripts/ncaa_chalkboard_probe.inc').read_text()
    gpu_path = 'runtime/src/gs/gpu/gpu.cpp'
    gs_path = 'runtime/src/gs/gs.cpp'
    gpu = (ROOT / gpu_path).read_text()
    # Use the production blit pipeline and shader against an offscreen target.
    a = gpu.index('    WGPUShaderSourceWGSL source =', gpu.index('bool attach_surface'))
    b = gpu.index('\nvoid resize_surface', a)
    make_blit, end_attach = gpu[a:b].rsplit('    return g_blit != nullptr;', 1)
    anchor = gpu.index('bool attach_surface')
    gpu = (gpu[:anchor] + 'static void make_blit() {\n' + make_blit + '}\n\n'
           + gpu[anchor:a] + '    make_blit();\n    return g_blit != nullptr;' + end_attach + gpu[b:])
    gpu = change(gpu, 'bool display(const DisplaySource &src,',
                 present + '\nbool display(const DisplaySource &src,')
    gpu = change(gpu, '    flush_all();\n    const std::uint32_t param = push_params({src.fbp, src.fbw, src.psm, src.dbx, src.dby, src.width, src.height, src.halved ? 1u : 0u});\n    g_commands.push_back({kDisplay,',
                 '''    if (std::getenv("PS2_HD_PROBE_720P")) return display_720p(src, rgba, width, height);
    flush_all();
    const std::uint32_t param = push_params({src.fbp, src.fbw, src.psm, src.dbx, src.dby, src.width, src.height, src.halved ? 1u : 0u});
    g_commands.push_back({kDisplay,''')
    gs = (ROOT / gs_path).read_text()
    gs = change(gs, 'if (!cpu_raster()) return gpu::display(src, rgba, width, height);',
                'if (!cpu_raster() || std::getenv("PS2_HD_PROBE_720P")) return gpu::display(src, rgba, width, height);')
    wgsl = (ROOT / 'runtime/src/gs/gpu/gs.wgsl').read_text()
    wgsl_cpp = 'extern const char kGsShader[];\nconst char kGsShader[] = R"WGSL(' + wgsl + ')WGSL";\n'
    commands = subprocess.check_output([str(ROOT / 'tools/bin/ninja'), '-C', str(native),
                                        '-t', 'commands', 'ps2run'], text=True).splitlines()
    objects = []
    for relative, source in ((gpu_path, gpu), (gs_path, gs), ('gs_wgsl.cpp', wgsl_cpp)):
        path = out / Path(relative).name
        path.write_text(source)
        cmd = next(shlex.split(line) for line in commands if line.endswith('/' + relative))
        original = Path(cmd[-1])
        obj = path.with_suffix('.o')
        for option, value in (('-o', obj), ('-MF', obj.with_suffix('.d')), ('-MT', obj)):
            cmd[cmd.index(option) + 1] = str(value)
        cmd[-1] = str(path)
        cmd.extend(['-iquote', str(original.parent)])
        subprocess.run(cmd, cwd=native, check=True)
        objects.append(str(obj))
    cmd = shlex.split(commands[-1])[2:-2]
    runner = out / 'ps2run-chalkboard'
    cmd[cmd.index('-o') + 1] = str(runner)
    i = cmd.index('libps2runtime.a')
    cmd[i:i] = objects
    subprocess.run(cmd, cwd=native, check=True)
    return runner


def run(runner, iso, state, out, card=None):
    env = dict(os.environ, PS2_SCALE='2', PS2_GS='both', PS2_INTERP='1', PS2_HD_PROBE_720P='1')
    env.pop('PS2_HD_CHALKBOARD', None)
    shots, captures = {}, {}
    for name, asset in (('stock', None), ('fallback', out / 'absent.rgba'), ('hd', out / 'chalkboard.rgba')):
        dest = out / name
        dest.mkdir(exist_ok=True)
        run_env = dict(env)
        if asset is not None:
            run_env['PS2_HD_CHALKBOARD'] = str(asset)
        card_args = []
        if card:
            local_card = dest / 'card.ps2'
            shutil.copyfile(card, local_card)
            card_args = ['--memcard', str(local_card)]
        with (dest / 'run.log').open('w') as log:
            subprocess.run([str(runner), str(iso), '--widescreen', '--load-state', str(state),
                            '--run', '4', '--frames-dir', str(dest), '--frame-every', '1', *card_args],
                           env=run_env, stdout=log, stderr=log, timeout=45, check=True)
        log = (dest / 'run.log').read_text()
        if ('[gpu] HD chalkboard ready' in log) != (name == 'hd'):
            raise ValueError(f'unexpected chalkboard match state for {name}')
        frames = sorted(dest.glob('frame_*.ppm'))
        if len(frames) != 4:
            raise ValueError(f'expected four captured fields for {name}')
        captures[name] = {frame.stem: hashlib.sha256(frame.read_bytes()).hexdigest() for frame in frames}
        shot = Image.open(frames[-1]).convert('RGB')
        if shot.size != (1280, 720):
            raise ValueError('unexpected 720p output dimensions')
        shot.save(out / f'game-modes-{name}-720p.png')
        shots[name] = shot
    if captures['stock'] != captures['fallback']:
        raise ValueError('missing texture changed the stock screenshot')
    diff = ImageChops.difference(shots['stock'], shots['hd'])
    changed = sum(any(pixel) for pixel in diff.getdata())
    if not changed:
        raise ValueError('HD texture did not affect the rendered frame')
    return dict(capture_size=[1280, 720], gs_raster_scale=2, compared_field=frames[-1].stem,
                changed_pixels=changed, total_pixels=1280 * 720, fallback_matches_stock=True,
                compared_fields=list(captures['stock']),
                screenshot_sha256={name: hashlib.sha256(image.tobytes()).hexdigest()
                                   for name, image in shots.items()})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('state', type=Path)
    parser.add_argument('native_build', type=Path)
    parser.add_argument('output_dir', type=Path)
    parser.add_argument('--card', type=Path, help='Matching checkpoint card, copied for each run')
    args = parser.parse_args()
    out = args.output_dir.resolve()
    out.mkdir(parents=True)
    record_sha256 = export(args.iso, out)
    runner = build(args.native_build.resolve(), out)
    report = run(runner, args.iso.resolve(), args.state.resolve(), out, args.card)
    report.update(source_record_sha256=record_sha256, hd_dimensions=[1800, 1260])
    (out / 'validation.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
