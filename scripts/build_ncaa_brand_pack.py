#!/usr/bin/env python3
"""Build a private NCAA 11 display pack from audited texture slots."""

import argparse
import hashlib
import json
from pathlib import Path
import struct

from PIL import Image as Raster

from audit_ncaa_assets import Image
from ea_madden import decode_method5
from extract_ncaa_menu_background import decode_one_4bit
from match_ncaa_asset_captures import archive

MARKS = (('lsu', 44), ('oregon', 73), ('sec', 338))
LIBRARY_MARKS = (
    ('lsu', 44, 'LSU_Tigers-300x300.png'),
    ('oregon', 73, 'Oregon_Ducks_logo-300x300.png'),
    ('sec', 338, 'Southeastern_Conference_logo-300x300.png'),
    ('arkansas', 5, 'Arkansas_Razorbacks_logo-300x300.png'),
    ('kansas', 38, 'Kansas_Jayhawks_logo-300x300.png'),
    ('louisiana-tech', 42, 'Louisiana_Tech_Bulldogs_logo-300x300.png'),
    ('north-carolina', 61, 'North_Carolina_Tar_Heels_logo-300x300.png'),
    ('north-texas', 63, 'North_Texas_Mean_Green_logo-300x300.png'),
    ('northern-illinois', 65, 'Northern_Illinois_Huskies-300x300.png'),
    ('northwestern', 66, 'Northwestern_Wildcats_logo-300x300.png'),
    ('notre-dame', 67, 'Notre_Dame_Fighting_Irish_logo-300x300.png'),
    ('ohio', 68, 'Ohio_Bobcats_logo-300x300.png'),
    ('ohio-state', 69, 'Ohio_State_Buckeyes_logo-300x300.png'),
    ('oklahoma', 70, 'Oklahoma_Sooners_logo-300x300.png'),
    ('oklahoma-state', 71, 'Oklahoma_State_Cowboys_logo-300x300.png'),
    ('ole-miss', 72, 'Ole_Miss_Rebels_logo-300x300.png'),
    ('oregon-state', 74, 'Oregon_State_Beavers_logo-300x300.png'),
    ('penn-state', 75, 'Penn_State_Nittany_Lions_logo-300x300.png'),
    ('pittsburgh', 76, 'Pitt_Panthers_logo-300x300.png'),
    ('tulane', 95, 'Tulane_Green_Wave_logo-300x300.png'),
    ('alabama', 2, 'Alabama_Crimson_Tide_logo-300x300.png'),
    ('auburn', 8, 'Auburn_Tigers_logo-300x300.png'),
    ('clemson', 20, 'Clemson_Tigers_logo-300x300.png'),
    ('florida', 26, 'Florida_Gators_logo-300x300.png'),
    ('florida-state', 27, 'Florida_State_Seminoles_logo-300x300.png'),
    ('georgia', 29, 'Georgia_Bulldogs_logo-300x300.png'),
    ('michigan', 50, 'Michigan_Wolverines_logo-300x300.png'),
    ('purdue', 77, 'Purdue_Boilermakers_logo-300x300.png'),
    ('tennessee', 90, 'Tennessee_Volunteers_logo-300x300.png'),
    ('texas', 91, 'Texas_Longhorns_logo-300x300.png'),
)

# The order matches the renderer's menu replacement groups.
MENU = (
    ('menu-text', 7, (256, 256), 184, 2, Raster.Resampling.BILINEAR),
    ('prompt-text', 28, (256, 128), 96, 2, Raster.Resampling.BILINEAR),
    ('cross-icon', 8, (32, 32), 32, 4, Raster.Resampling.LANCZOS),
    ('circle-icon', 31, (32, 32), 32, 4, Raster.Resampling.LANCZOS),
    ('square-icon', 33, (32, 32), 32, 4, Raster.Resampling.LANCZOS),
    ('whistle', 4, (64, 512), 512, 2, Raster.Resampling.LANCZOS),
)
PLAY_CALL_TEXT = ('play-call-text', 454, (128, 128), 128, 4, Raster.Resampling.BILINEAR)
PLAY_CALL_ICONS = (
    ('r2-icon', 453, (32, 32), 32, 4, Raster.Resampling.LANCZOS),
    ('l2-icon', 455, (32, 32), 32, 4, Raster.Resampling.LANCZOS),
    ('triangle-icon', 458, (32, 32), 32, 4, Raster.Resampling.LANCZOS),
    ('dpad-icon', 464, (32, 32), 32, 4, Raster.Resampling.LANCZOS),
)
SCOREBOARD_BADGE = ('scoreboard-badge', 529, (64, 64), 64, 4, Raster.Resampling.LANCZOS)


def gs_rgba(image):
    pixels = bytearray(image.tobytes())
    pixels[3::4] = bytes((a + 1) // 2 for a in pixels[3::4])
    return pixels


def menu_payload(path, size, height, scale, filter_):
    source = path.read_bytes()
    if len(source) != size[0] * size[1] * 4:
        raise ValueError(f'{path.name}: unexpected RGBA capture size')
    size = size[0], height
    source = source[:size[0] * size[1] * 4]
    rgba = bytearray(source)
    rgba[3::4] = bytes(min(a * 2, 255) for a in rgba[3::4])
    image = Raster.frombytes('RGBA', size, bytes(rgba))
    enlarged = image.resize((size[0] * scale, size[1] * scale), filter_)
    return source, enlarged


def mark_payload(source, art_path):
    width, height, rgba, indices, palette = decode_one_4bit(source)
    if (width, height) != (128, 128):
        raise ValueError('expected an audited 128×128 logo')
    original = Raster.frombytes('RGBA', (width, height), rgba)
    bounds = original.getchannel('A').getbbox()
    if not bounds:
        raise ValueError('source logo has no visible area')
    rect = tuple(v * 4 for v in bounds)
    with Raster.open(art_path) as img:
        if max(img.size) > 4096:
            raise ValueError('artwork must fit within 4096×4096')
        art = img.convert('RGBA')
    alpha = art.getchannel('A')
    if alpha.getextrema() != (0, 255):
        raise ValueError(f'{art_path.name} must include transparent and fully opaque pixels')
    art = art.crop(alpha.getbbox())
    available = rect[2] - rect[0], rect[3] - rect[1]
    scale = min(available[0] / art.width, available[1] / art.height)
    size = max(1, round(art.width * scale)), max(1, round(art.height * scale))
    art = art.resize(size, Raster.Resampling.LANCZOS)
    rendered = Raster.new('RGBA', (512, 512))
    rendered.paste(art, (rect[0] + (available[0] - size[0]) // 2,
                         rect[1] + (available[1] - size[1]) // 2))
    # The GS uses 0x80 as the opaque reference. Keep straight RGB for TFX.
    replacement = gs_rgba(rendered)
    expected = b''.join(palette[i * 4:i * 4 + 4] for b in indices for i in (b & 15, b >> 4))
    return expected + replacement, bounds, rendered


def build(iso, output, artwork, ui_capture=None, play_call_capture=None, logo_library=None):
    if play_call_capture and not ui_capture:
        raise ValueError('play-call art requires the Game Modes capture')
    disc = Image(iso)
    payload = bytearray(b'N11BRND3' if play_call_capture else b'N11BRND2' if ui_capture else b'N11BRND1')
    marks = MARKS
    if logo_library:
        if ui_capture or play_call_capture:
            raise ValueError('library packs use the ISO-derived menu art')
        marks = [(name, slot) for name, slot, _ in LIBRARY_MARKS]
        artwork = {name: logo_library / filename for name, _, filename in LIBRARY_MARKS}
        if not 1 <= len(marks) <= 30:
            raise ValueError('library packs support up to 30 verified textures')
        payload = bytearray(struct.pack('<8sI', b'N11BRND4', len(marks)))
    report = []
    previews = []
    with disc.file:
        _, span, records = archive(disc, 'DATA/UIS_TMLO.DAT')
        for name, slot in marks:
            info = records[slot]
            if not info['bytes'] or info['compression'] != 5:
                raise ValueError(f'unexpected TERF compression for {name}')
            compressed = span.read(info['offset'], info['bytes'])
            source = decode_method5(compressed, info['decoded_bytes'])
            pack, bounds, preview = mark_payload(source, artwork[name])
            payload.extend(pack)
            report.append(dict(mark=name, terf_slot=slot, asset=artwork[name].name, original_bounds=bounds,
                               original_record_sha256=hashlib.sha256(source).hexdigest(),
                               artwork_sha256=hashlib.sha256(artwork[name].read_bytes()).hexdigest(),
                               packed_sha256=hashlib.sha256(pack).hexdigest()))
            previews.append((f'{name}-512', preview))
    if ui_capture:
        sources = [(ui_capture, item) for item in MENU]
        if play_call_capture:
            sources = ([(play_call_capture, PLAY_CALL_TEXT)] + sources[:-1]
                       + [(play_call_capture, icon) for icon in PLAY_CALL_ICONS]
                       + sources[-1:] + [(play_call_capture, SCOREBOARD_BADGE)])
        for directory, (name, index, size, height, scale, filter_) in sources:
            captures = list(directory.glob(f'tex_{index:06d}_*.rgba'))
            if len(captures) != 1:
                raise ValueError(f'expected one RGBA capture for texture {index}')
            capture, = captures
            source, enlarged = menu_payload(capture, size, height, scale, filter_)
            payload.extend(source)
            payload.extend(gs_rgba(enlarged))
            report.append(dict(asset=name, capture=capture.name, source_size=(size[0], height), output_size=enlarged.size,
                               source_rgba_sha256=hashlib.sha256(source).hexdigest(), filter=filter_.name.lower()))
            previews.append((name, enlarged))
    output.mkdir(parents=True, exist_ok=True)
    for name, preview in previews:
        preview.save(output / f'{name}.png')
    (output / 'modern-logos.n11brand').write_bytes(payload)
    (output / 'modern-logos.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('output', type=Path)
    for name, _ in MARKS:
        parser.add_argument('--' + name, type=Path, help='Transparent PNG for ' + name.upper())
    parser.add_argument('--logo-library', type=Path, help='Folder containing the supplied 512 px FBS logo library')
    parser.add_argument('--ui-capture', type=Path, help='RGBA captures from Game Modes field 2200')
    parser.add_argument('--play-call-capture', type=Path, help='RGBA captures from defensive play calling at field 9808')
    args = parser.parse_args()
    overrides = [getattr(args, name) for name, _ in MARKS]
    if args.logo_library:
        if any(overrides) or args.ui_capture or args.play_call_capture:
            parser.error('--logo-library accepts its own logo sources and uses ISO-derived menu art')
    elif not all(overrides):
        parser.error('supply --logo-library or all of --lsu, --oregon and --sec')
    build(args.iso, args.output, vars(args), args.ui_capture, args.play_call_capture, args.logo_library)
