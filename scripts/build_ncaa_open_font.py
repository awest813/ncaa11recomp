#!/usr/bin/env python3
"""Fit open-font glyphs to audited NCAA menu and scoreboard atlases."""

import argparse
from pathlib import Path
from struct import unpack_from

from PIL import Image as Raster, ImageDraw, ImageFont

from audit_ncaa_assets import Image, u32
from audit_ncaa_ui_sources import font_rgba
from match_ncaa_asset_captures import archive


TARGETS = {
    'menu': (9, 184, 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789', b'N11MENU2'),
    'team-headings': (8, 127, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789', b'N11FONT1'),
    'scoreboard': (2, 96, '0123456789:', b'N11DIGT1'),
}


def glyph_mask(iso, font_path, target):
    if target == 'play-call':
        slot, width, rows, scale = 0, 128, 125, 4
        characters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-/:'
    else:
        slot, rows, characters, _ = TARGETS[target]
        width, scale = 256, 2
    disc = Image(iso)
    with disc.file:
        _, archive_span, records = archive(disc, 'DATA/UIS_FONT.DAT')
        entry = records[slot]
        if entry['compression']:
            raise ValueError('unexpected font compression')
        data = archive_span.read(entry['offset'], entry['bytes'])
    original = Raster.frombytes('RGBA', (width, rows), font_rgba(data, width, rows)).getchannel('A')
    table, count = u32(data, 20), unpack_from('<H', data, 10)[0]
    if table + 12 * count > 16 + u32(data, 28):
        raise ValueError('glyph table exceeds the font record')

    font = ImageFont.truetype(str(font_path), 192)
    # 255 leaves the verified HD atlas unchanged at that pixel. GS alpha
    # in the new glyph masks is limited to 0–128.
    output = Raster.new('L', (width * scale, rows * scale), 255)
    occupied = Raster.new('1', (width, rows))
    replaced = set()
    wanted = set(characters)
    texture_height = 1 << (rows - 1).bit_length()
    for index in range(count):
        code, w, h, x, y = unpack_from('<HBBHH', data, table + 12 * index)
        letter = chr(code)
        box = (x, y, x + w, y + h)
        if not w or not h or x + w > width or y + h > texture_height or (
                letter in wanted and y + h > rows):
            raise ValueError(f'invalid glyph cell for U+{code:04X}')
        # The menu atlas has an unused ampersand that extends beyond the
        # audited rows. Keep its in-bounds pixels reserved for the game.
        if y >= rows:
            continue
        active_box = (x, y, x + w, min(y + h, rows))
        if occupied.crop(active_box).getbbox():
            raise ValueError(f'invalid or overlapping glyph cell for U+{code:04X}')
        occupied.paste(1, active_box)
        if letter not in wanted:
            continue
        ink = original.crop(box).getbbox()
        if not ink:
            raise ValueError(f'empty source glyph for {letter}')
        left, top, right, bottom = font.getbbox(letter)
        glyph = Raster.new('L', (right - left, bottom - top))
        ImageDraw.Draw(glyph).text((-left, -top), letter, font=font, fill=255)
        glyph_bounds = glyph.getbbox()
        if not glyph_bounds:
            raise ValueError(f'empty replacement glyph for {letter}')
        gx, gy, gr, gb = (coordinate * scale for coordinate in ink)
        # The menu puts some neighboring glyph bounds a single texel apart.
        # Give the new, squared-off letterforms a little extra space.
        if target == 'menu' and gr - gx >= 8:
            gx += 1
            gr -= 1
        glyph = glyph.crop(glyph_bounds).resize((gr - gx, gb - gy), Raster.Resampling.LANCZOS)
        output.paste(0, tuple(coordinate * scale for coordinate in box))
        output.paste(glyph.point([(alpha + 1) // 2 for alpha in range(256)]), (x * scale + gx, y * scale + gy))
        replaced.add(letter)
    if replaced != wanted:
        raise ValueError('the atlas is missing the requested glyphs')
    return output.tobytes()


def build(iso, font_path, target='team-headings'):
    mask = glyph_mask(iso, font_path, target)
    if target == 'menu':
        mask += glyph_mask(iso, font_path, 'play-call')
    return TARGETS[target][3] + mask


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('font', type=Path, help='Open font in TTF format')
    parser.add_argument('output', type=Path)
    parser.add_argument('--target', choices=TARGETS, default='team-headings')
    args = parser.parse_args()
    try:
        args.output.write_bytes(build(args.iso, args.font, args.target))
    except (OSError, ValueError) as error:
        parser.exit(1, str(error) + '\n')
