#!/usr/bin/env python3
"""Read stadium material tables and render audited replacement artwork."""
import hashlib
import math
import struct

from PIL import Image as Raster

# Texture and GS palette indices paired by decoding and inspecting the original fabric.
BANNERS = {
    'LSUXXX': (41, 44, 'LSU_Tigers-300x300.png', (205,159,52)),
    'OREGON': (9, 9, 'Oregon_Ducks_logo-300x300.png', (243,210,45)),
}

# The primary day and night meshes both bind these texture/palette pairs.
DECALS = {
    'FLORID': (
        (77, 81, 'Southeastern_Conference_logo-300x300.png', 'Florida SEC stadium decal'),
        (78, 82, 'Florida_Gators_logo-300x300.png', 'Florida Gators stadium decal'),
    ),
}

# The material census found this source in 233 of 240 venue codes.
SHARED_RIBBED_SURFACE = (
    0, 20, 20,
    'a674fabeab6bbb6f39ed62762724a9e4ccda9b4f9ea5cf4f83689c0e8943976c',
)


def planes(data, directory):
    table = struct.unpack_from('<I',data,directory)[0]
    count = struct.unpack_from('<I',data,table)[0]
    return struct.unpack_from(f'<{count}I',data,table+4)


def field_logo_planes(data):
    textures, palettes = planes(data, 44), planes(data, 48)
    if len(textures) != 3 or len(palettes) != 1:
        return
    p = palettes[0]
    if struct.unpack_from('<4I', data, p) != (0, 3, 64, 0):
        return
    palette = data[p+16:p+80]
    for offset in textures:
        width, height, mode, size = struct.unpack_from('<4I', data, offset)
        if mode or size != width * height // 2 or offset + 16 + size > len(data):
            raise ValueError('Unexpected field logo texture')
        yield width, height, palette, data[offset+16:offset+16+size]


def material_texture_pairs(data):
    """Read texture and palette bindings from a primary stadium mesh."""
    if len(data) < 56 or data[:4] != b'SMF\0':
        raise ValueError('Expected a stadium SMF mesh')
    table = struct.unpack_from('<I', data, 40)[0]
    end = struct.unpack_from('<I', data, 52)[0]
    if not 56 <= table <= end - 4 or end > len(data):
        raise ValueError('Stadium has no supported material table')
    count = struct.unpack_from('<I', data, table)[0]
    if table + 4 + count * 24 != end:
        raise ValueError('Unrecognized stadium material layout')
    return {struct.unpack_from('<2H', data, table + 8 + 24 * i)
            for i in range(count)}


def shared_ribbed_surface(data):
    _, ti, pi, digest = SHARED_RIBBED_SURFACE
    if (ti, pi) not in material_texture_pairs(data):
        raise ValueError('Shared stadium surface binding differs from the audit')
    texture, palette = planes(data, 44)[ti], planes(data, 48)[pi]
    if (struct.unpack_from('<4I', data, texture) != (32, 32, 0, 512)
            or struct.unpack_from('<4I', data, palette) != (0, 3, 64, 0)):
        raise ValueError('Shared stadium surface has an unexpected layout')
    colors = data[palette + 16:palette + 80]
    indices = data[texture + 16:texture + 528]
    key = struct.pack('<3I', 32, 32, 0) + colors + indices
    if hashlib.sha256(key).hexdigest() != digest:
        raise ValueError('Shared stadium surface differs from the audit')

    # Draw an original, seamless ribbed material. Keep the broad four-band
    # shading and dark neutral range so it sits naturally in existing lighting.
    side = 128
    values = bytearray()
    for y in range(side):
        phase = (4 * y / side + 0.25) % 1
        recess = math.exp(-((phase - 0.82) / 0.097)**2)
        bevel = math.exp(-((phase - 0.23) / 0.135)**2)
        face = 33 + 19 * bevel - 28 * recess
        for x in range(side):
            grain = (1.8 * math.sin(math.tau * (11*x + 7*y)/side)
                     + 1.1 * math.sin(math.tau * (29*x - 13*y)/side))
            values.append(round(face + grain))
    paint = Raster.frombytes('L', (side, side), bytes(values)).convert('RGBA')
    return indices, colors, paint


def gs_palette(data, offset):
    if struct.unpack_from('<4I', data, offset) != (1, 3, 1024, 0):
        raise ValueError('Unrecognized stadium palette layout')
    swizzled = data[offset + 16:offset + 1040]
    palette = bytearray()
    for i in range(256):
        j = (i & ~24) | ((i & 8) << 1) | ((i & 16) >> 1)
        palette.extend(swizzled[j * 4:j * 4 + 4])
    return bytes(palette)


def decal_art(data, texture, palette, artwork, scale):
    width, height, mode, size = struct.unpack_from('<4I', data, texture)
    if mode != 1 or size != width * height:
        raise ValueError('Unrecognized stadium decal layout')
    indices = data[texture + 16:texture + 16 + size]
    alpha = palette[3::4]
    mask = Raster.frombytes('L', (width, height),
                            bytes(255 if alpha[index] >= 64 else 0 for index in indices))
    box = mask.getbbox()
    if box is None:
        raise ValueError('Stadium decal has no visible area')
    x0, y0, x1, y1 = (edge * scale for edge in box)
    with Raster.open(artwork) as source:
        logo = source.convert('RGBA')
    logo = logo.crop(logo.getchannel('A').getbbox())
    logo.thumbnail((x1 - x0, y1 - y0), Raster.Resampling.LANCZOS)
    result = Raster.new('RGBA', (width * scale, height * scale))
    result.alpha_composite(logo, ((x0 + x1 - logo.width) // 2, (y0 + y1 - logo.height) // 2))
    return width, height, indices, result


def revised_banner(data, texture, palette, artwork, background, preview):
    w,h,mode,size = struct.unpack_from('<4I',data,texture)
    if (w,h,mode,size) != (128,64,1,8192) or struct.unpack_from('<4I',data,palette) != (1,3,1024,0):
        raise ValueError('Unrecognized stadium banner layout')
    colors = []
    for i in range(256):
        j = (i & ~24) | ((i & 8)<<1) | ((i & 16)>>1)
        r,g,b,a = data[palette+16+4*j:palette+20+4*j]
        colors.append((r,g,b,min(255,2*a)))
    raw = data[texture+16:texture+16+size]
    with Raster.open(artwork) as source:
        mark = source.convert('RGBA')
    mark = mark.crop(mark.getchannel('A').getbbox())
    mark.thumbnail((101,49),Raster.Resampling.LANCZOS)
    canvas = Raster.new('RGBA',(w,h),background+(255,))
    canvas.alpha_composite(mark,((w-mark.width)//2,(h-mark.height)//2))
    # Keep the cutout silhouette. Sample the art along each hanging column
    # so the wordmark follows the original drape at both edges of the cloth.
    output = bytearray(raw)
    nearest = {}
    for x in range(w):
        rows = [y for y in range(h) if colors[raw[y*w+x]][3] >= 128]
        if not rows:
            continue
        for y in range(min(rows),max(rows)+1):
            old_alpha = colors[raw[y*w+x]][3]
            if old_alpha < 128:
                continue
            v = (y-min(rows))/max(1,max(rows)-min(rows))
            rgb = canvas.getpixel((x,round(v*(h-1))))[:3]
            light = 0.86+0.09*math.cos(x*0.1+v*2)+0.04*math.sin(x*0.27-v)
            key = tuple(round(c*light/4)*4 for c in rgb)
            if key not in nearest:
                nearest[key] = min((i for i,c in enumerate(colors) if c[3]>=230),
                                    key=lambda i:sum((a-b)**2 for a,b in zip(key,colors[i])))
            output[y*w+x] = nearest[key]
    image = Raster.frombytes('RGBA',(w,h),b''.join(bytes(colors[i]) for i in output))
    image.save(preview)
    return raw, bytes(output)
