#!/usr/bin/env python3
"""Prepare supplied title art and a gamepad prompt for the local web preview."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


def game_alpha(image):
    pixels = bytearray(image.tobytes())
    pixels[3::4] = bytes((alpha + 1) // 2 for alpha in pixels[3::4])
    return pixels


def start_prompt(font_path):
    prompt = Image.new('RGBA', (1024, 128))
    font = ImageFont.truetype(str(font_path), 64)
    draw = ImageDraw.Draw(prompt)
    label = 'Press '
    tail = ' to start'
    width = draw.textlength(label + tail, font=font) + 70
    x = (1024 - width) / 2
    draw.rounded_rectangle((x - 28, 14, x + width + 28, 114), radius=39,
                           fill='#f5f9ff', outline='#243d56', width=5)
    draw.text((x, 64), label, font=font, fill='#121e2a', anchor='lm')
    left = x + draw.textlength(label, font=font) + 3
    draw.rounded_rectangle((left, 32, left + 63, 96), radius=18, fill='#121e2a')
    for y in (53, 64, 75):
        draw.rounded_rectangle((left + 18, y - 2, left + 45, y + 2), radius=2, fill='white')
    draw.text((left + 67, 64), tail, font=font, fill='#121e2a', anchor='lm')
    return game_alpha(prompt)


def build(art, font_path):
    with Image.open(art) as source:
        # The title quad extends beyond both widescreen edges. Put the
        # supplied composition in the texels the visible viewport samples.
        visible = ImageOps.fit(source.convert('RGBA'), (1672, 941), Image.Resampling.LANCZOS)
        image = visible.resize((1528, 1024), Image.Resampling.LANCZOS)
    background = Image.new('RGBA', (2048, 1024), 'white')
    background.paste(image, (256, 0), image)
    background.paste(background.crop((256, 0, 257, 1024)).resize((256, 1024)), (0, 0))
    background.paste(background.crop((1783, 0, 1784, 1024)).resize((264, 1024)), (1784, 0))
    return b'N11TITLE' + game_alpha(background) + start_prompt(font_path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('art', type=Path)
    parser.add_argument('font', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.write_bytes(build(args.art, args.font))
