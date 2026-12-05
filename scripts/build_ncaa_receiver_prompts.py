"""Prepare matched receiver target textures from a local Mascot Passing capture."""
import argparse
from hashlib import sha256
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from build_ncaa_title_pack import game_alpha


TARGETS = (
    ('RB', '#f3f4f5', 'c142eab4c8c6a6865e2381dc31e46fdec900b7f478f0f61fbd35be4c7f40a7b2'),
    ('LB', '#f3f4f5', '754e706bd389a2c11adb6c62f326277169b168500aa7b9da2583557048581088'),
    ('B', '#ff8080', '685be152db18f1d3f5756c9bd1358acc737a3deef58404f62ab1266f80dea903'),
    ('Y', '#ffdc6a', 'de176c9f10a16ad82d5c625279bafa37265778e19bb78b3effbc8c2bb7f75140'),
    ('X', '#82bdff', 'afd4d76f998e545873016abd46cd95e8d7b7012b492bed09b08d0650deb93bd2'),
)


def build(capture, font_path):
    wanted = {digest for _, _, digest in TARGETS}
    sources = {}
    for path in capture.glob('tex_*_psm13.rgba'):
        if path.stat().st_size == 64 * 64 * 4:
            raw = path.read_bytes()
            digest = sha256(raw).hexdigest()
            if digest in wanted:
                sources[digest] = raw
    if sources.keys() != wanted:
        raise ValueError('Capture lacks one or more verified receiver textures')
    face_font = ImageFont.truetype(str(font_path), 143)
    shoulder_font = ImageFont.truetype(str(font_path), 95)
    payload = bytearray()
    for label, accent, digest in TARGETS:
        image = Image.new('RGBA', (256, 256))
        draw = ImageDraw.Draw(image)
        font = face_font
        if len(label) == 2:
            font = shoulder_font
            draw.rounded_rectangle((12, 52, 244, 204), radius=20, fill='#18212d', outline='#ffdf83', width=10)
        else:
            draw.ellipse((26, 26, 230, 230), fill='#18212d', outline='#ffdf83', width=10)
            draw.ellipse((41, 41, 215, 215), outline=accent, width=5)
        left, top, right, bottom = draw.textbbox((0, 0), label, font=font)
        draw.text(((256 - left - right) / 2, (256 - top - bottom) / 2), label, font=font, fill=accent)
        payload.extend(sources[digest])
        payload.extend(game_alpha(image))
    return payload


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('font', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.write_bytes(build(args.capture, args.font))
