#!/usr/bin/env python3
"""Draw HD Xbox prompts for the title, play-call, and replay screens."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from build_ncaa_title_pack import game_alpha, start_prompt


def replay_icons(font_path, scale, size):
    ink, background = '#f3f4f5', '#121821'
    for role in ('play-call-dpad', 'replay-dpad', 'view', 'menu', 'left-stick', 'right-stick', 'l3', 'arrow', 'ring'):
        icon = Image.new('RGBA', (size * scale, size * scale))
        draw = ImageDraw.Draw(icon)
        def point(x, y):
            return x * scale, y * scale

        if role.endswith('dpad'):
            for rotation in (0, 90, 180, 270):
                arm = Image.new('RGBA', icon.size)
                painter = ImageDraw.Draw(arm)
                active = role == 'play-call-dpad' and rotation % 180 == 0
                painter.polygon([point(x, y) for x, y in ((49, 19), (79, 19), (79, 47), (64, 61), (49, 47))],
                                fill='#ffd267' if active else '#536174', outline=ink, width=2 * scale)
                painter.polygon([point(x, y) for x, y in ((58, 34), (64, 26), (70, 34))], fill=background)
                icon.alpha_composite(arm.rotate(rotation))
        elif role in ('view', 'menu'):
            draw.rounded_rectangle((*point(16, 33), *point(112, 95)), radius=17 * scale,
                                   fill=background, outline=ink, width=4 * scale)
            if role == 'view':
                draw.rounded_rectangle((*point(52, 46), *point(82, 69)), radius=3 * scale,
                                       fill=background, outline=ink, width=4 * scale)
                draw.rounded_rectangle((*point(44, 57), *point(74, 81)), radius=3 * scale,
                                       fill=background, outline=ink, width=4 * scale)
            else:
                for y in (50, 64, 78):
                    draw.rounded_rectangle((*point(42, y - 2), *point(86, y + 2)), radius=2 * scale, fill=ink)
        elif role == 'arrow':
            draw.polygon([point(x, y) for x, y in ((64, 23), (107, 66), (81, 66), (81, 103),
                                                   (47, 103), (47, 66), (21, 66))], fill=ink)
        else:
            radius = 38 if role == 'ring' else 47
            draw.ellipse((*point(64 - radius, 64 - radius), *point(64 + radius, 64 + radius)),
                         fill=None if role == 'ring' else background, outline=ink, width=5 * scale)
            if role != 'ring':
                label = {'left-stick': 'L', 'right-stick': 'R', 'l3': 'LS'}[role]
                font = ImageFont.truetype(str(font_path), (56 if len(label) == 1 else 43) * scale)
                left, top, right, bottom = draw.textbbox((0, 0), label, font=font)
                center_y = 55 if role == 'l3' else size / 2
                draw.text(((size * scale - left - right) / 2, center_y * scale - (top + bottom) / 2),
                          label, fill=ink, font=font)
                if role == 'l3':
                    draw.line([point(52, 78), point(64, 88), point(76, 78)], fill=ink, width=4 * scale)
        yield game_alpha(icon.resize((size, size), Image.Resampling.LANCZOS))


def camera_arrows():
    """Four inward camera-tilt arrows around the transparent right-stick opening."""
    scale = 4
    size = 256
    top = Image.new('RGBA', (size * scale, size * scale))
    draw = ImageDraw.Draw(top)
    # The original top arrow turns down from the upper right.
    points = [(149, 12), (144, 17), (139, 24), (136, 32), (135, 37),
              (150, 37), (128, 59), (104, 37), (115, 37), (117, 29),
              (121, 21), (128, 15), (135, 12)]
    points = [(x * scale, y * scale) for x, y in points]
    draw.polygon(points, fill='#f3f4f5')
    draw.line(points + points[:1], fill='#18202a', width=3 * scale, joint='curve')
    icon = top.copy()
    for angle in (Image.Transpose.ROTATE_90, Image.Transpose.ROTATE_180, Image.Transpose.ROTATE_270):
        icon.alpha_composite(top.transpose(angle))
    return game_alpha(icon.resize((size, size), Image.Resampling.LANCZOS))


def build(font_path, receiver_capture=None):
    # Keep the centers and approximate visible extents of the live prompts.
    scale, size = 4, 128
    buttons = (
        ('A', '#73df72'), ('B', '#ff8080'), ('X', '#82bdff'), ('Y', '#ffdc6a'),
        ('LT', '#f3f4f5'), ('RT', '#f3f4f5'), ('LB', '#f3f4f5'), ('RB', '#f3f4f5'),
    )
    circle_font = ImageFont.truetype(str(font_path), 65 * scale)
    trigger_font = ImageFont.truetype(str(font_path), 46 * scale)
    payload = bytearray(b'N11PAD03')
    for label, accent in buttons:
        image = Image.new('RGBA', (size * scale, size * scale))
        draw = ImageDraw.Draw(image)
        face = len(label) == 1
        if face:
            draw.ellipse((20*scale, 20*scale, 108*scale-1, 108*scale-1), fill='#121821',
                         outline=accent, width=6*scale)
        else:
            draw.rounded_rectangle((12*scale, 35*scale, 116*scale-1, 93*scale-1), radius=10*scale,
                                   fill='#121821', outline=accent, width=4*scale)
        font = circle_font if face else trigger_font
        left, top, right, bottom = draw.textbbox((0, 0), label, font=font)
        x = (size * scale - left - right) / 2
        y = (size * scale - top - bottom) / 2
        draw.text((x, y), label, fill=accent, font=font)
        payload.extend(game_alpha(image.resize((size, size), Image.Resampling.LANCZOS)))
    for icon in replay_icons(font_path, scale, size):
        payload.extend(icon)
    payload.extend(start_prompt(font_path))
    if receiver_capture:
        from build_ncaa_receiver_prompts import build as build_receivers
        payload[:8] = b'N11PAD05'
        payload.extend(camera_arrows())
        payload.extend(build_receivers(receiver_capture, font_path))
    return payload


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('font', type=Path, help='Open-licensed semibold or medium TTF')
    parser.add_argument('output', type=Path)
    parser.add_argument('--receiver-capture', type=Path)
    args = parser.parse_args()
    try:
        args.output.write_bytes(build(args.font, args.receiver_capture))
    except OSError as error:
        parser.exit(1, str(error) + '\n')
