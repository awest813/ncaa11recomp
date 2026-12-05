#!/usr/bin/env python3
"""Draw an original Xbox-style controller diagram for the Family Play guide."""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


BUTTONS = {
    'Y': (248, 46, '#ffdc6a'),
    'B': (273, 70, '#ff8080'),
    'X': (223, 70, '#82bdff'),
    'A': (248, 94, '#73df72'),
}
SIZE = (320, 160)


def diagram(font_path, scale=4):
    image = Image.new('RGBA', tuple(dimension * scale for dimension in SIZE))
    draw = ImageDraw.Draw(image)
    outline = '#aeb9c7'
    control = '#17202a'
    body = '#354251'

    def scaled(coords):
        return tuple(round(value * scale) for value in coords)

    def rounded(bounds, radius, fill):
        draw.rounded_rectangle(scaled(bounds), radius * scale, fill=fill,
                               outline=outline, width=2 * scale)

    def circle(x, y, radius, stroke=outline):
        draw.ellipse(scaled((x-radius, y-radius, x+radius, y+radius)),
                     fill=control, outline=stroke, width=2 * scale)

    # Separate grip silhouettes and a continuous face give the diagram a
    # clear outline at the small size used by the on-field help panel.
    rounded((41, 16, 127, 42), 8, control)
    rounded((193, 16, 279, 42), 8, control)
    shape = [(32, 41), (52, 28), (268, 28), (288, 41), (310, 118),
             (309, 136), (300, 148), (282, 151), (264, 143), (229, 112),
             (91, 112), (56, 143), (38, 151), (20, 148), (11, 136),
             (10, 118)]
    points = [scaled(point) for point in shape]
    draw.polygon(points, fill=body)
    draw.line(points + points[:1], fill=outline, width=3 * scale, joint='curve')
    for x, y in ((74, 59), (194, 94)):
        circle(x, y, 19)
        circle(x, y, 13, '#65778a')
    rounded((111, 78, 148, 115), 10, control)
    draw.rectangle(scaled((126, 84, 133, 109)), fill=outline)
    draw.rectangle(scaled((117, 93, 142, 100)), fill=outline)
    rounded((123, 49, 144, 62), 4, control)
    rounded((176, 49, 197, 62), 4, control)
    circle(160, 42, 9, '#dce3e9')

    font = ImageFont.truetype(str(font_path), 15 * scale)
    for letter, (x, y, color) in BUTTONS.items():
        circle(x, y, 11, color)
        draw.text(scaled((x, y)), letter, font=font, anchor='mm', fill=color)
    return image


def family_texture(font_path):
    """Place the center of each face button under the game's fixed leader line."""
    art = diagram(font_path)
    texture = Image.new('RGBA', (1024, 512))
    # The common UI image is padded to 256x128. Its face buttons are
    # centered on x=175 and y=54, with roughly 12 texels between neighbors.
    width, height = 640, 320
    art = art.resize((width, height), Image.Resampling.LANCZOS)
    texture.alpha_composite(art, (204, 76))
    return texture


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('font', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--family-texture', action='store_true')
    args = parser.parse_args()
    (family_texture(args.font) if args.family_texture else diagram(args.font)).save(args.output)
