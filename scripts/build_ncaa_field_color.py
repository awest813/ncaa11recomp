"""Build shared grass, turf and mud color textures for the HD artwork pack."""

from random import Random
import struct

from PIL import Image as Raster, ImageChops, ImageDraw

from build_ncaa_stadium_art import planes


FIELD_COLOR_NAMES = frozenset((
    'fieldcolor_grass.smf', 'fieldcolor_turf.smf', 'fieldcolor_mud.smf',
))
DETAIL_SIZE = 512


def field_color_planes(mesh):
    """Yield the original indexed texture and palette for each field color mip."""
    texture_offsets = planes(mesh, 44)
    palette_offset, = planes(mesh, 48)
    if len(texture_offsets) != 6 or struct.unpack_from('<4I', mesh, palette_offset) != (0, 3, 64, 0):
        raise ValueError('Unexpected field color mesh layout')
    palette = mesh[palette_offset + 16:palette_offset + 80]
    for level, offset in enumerate(texture_offsets):
        size = 256 >> level
        length = size * size // 2
        if struct.unpack_from('<4I', mesh, offset) != (size, size, 0, length):
            raise ValueError('Unexpected field color mip layout')
        packed = mesh[offset + 16:offset + 16 + length]
        if len(palette) != 64 or len(packed) != length:
            raise ValueError('Truncated field color mesh')
        yield size, palette, packed


def detail_pattern(turf):
    """Draw new blade or fiber detail on a wraparound surface."""
    side = DETAIL_SIZE
    rim = 12
    random = Random(2010 if turf else 2011)
    background = bytes(random.randrange(96, 160) for _ in range(side * side))
    tile = Raster.frombytes('L', (side, side), background)
    padded = Raster.new('L', (side + 2 * rim, side + 2 * rim))
    padded.paste(tile, (rim, rim))
    draw = ImageDraw.Draw(padded)
    for _ in range(48000 if turf else 34000):
        x, y = random.randrange(side), random.randrange(side)
        dx = random.randint(-1, 1) if turf else random.randint(-3, 3)
        dy = random.randint(1, 3) if turf else random.randint(2, 7)
        shade = random.randrange(50, 208)
        x_wrap = ((x + dx) % side) - (x + dx)
        y_wrap = ((y + dy) % side) - (y + dy)
        for ox in ((0, x_wrap) if x_wrap else (0,)):
            for oy in ((0, y_wrap) if y_wrap else (0,)):
                start_x, start_y = x + ox + rim, y + oy + rim
                draw.line((start_x, start_y, start_x + dx, start_y + dy), fill=shade)
    return padded.crop((rim, rim, rim + side, rim + side))


def upscale_field_color(size, palette, indices, pattern):
    if any(palette[4 * index + 3] != 128 for index in set(indices)):
        raise ValueError('Expected opaque field color texels')
    original = Raster.frombytes('P', (size, size), indices)
    original.putpalette([value for i, value in enumerate(palette) if i % 4 != 3])
    resized = original.convert('RGB').resize((size * 2, size * 2), Raster.Resampling.BICUBIC)
    # Add a small, seamless variation to the two levels nearest the camera.
    if size >= 128:
        detail = pattern.resize(resized.size, Raster.Resampling.BOX).point(
            [(value - 128) // 32 + 128 for value in range(256)]
        )
        resized = ImageChops.add(resized, Raster.merge('RGB', (detail, detail, detail)), offset=-128)
    return resized.convert('RGBA')
