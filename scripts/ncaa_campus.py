"""Build school-specific textures from a local NCAA 11 disc and logo library."""
import io
import math
import struct

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from audit_ncaa_assets import Span, mmap_descriptors
from audit_ncaa_uniform_index import db_rows
from build_ncaa_stadium_art import field_logo_planes, gs_palette, material_texture_pairs, planes
from ea_madden import decode_method5
from export_ncaa_uniform_hd import CSM1, decode_indices, read_palettes, read_uniform_record
from extract_ncaa_menu_background import decode_one_4bit
from match_ncaa_asset_captures import archive
from ncaa_blue_bloods import PANTS, ROOT, SCHOOLS, bulls_helmet, pants, resize_material, seminoles_helmet
from ncaa_conferences import INACTIVE

FONT = ROOT / 'assets/hd/fonts/barlowcondensed/BarlowCondensed-BoldItalic.ttf'
LANCZOS = Image.Resampling.LANCZOS


def read(span, entry):
    raw = span.read(entry['offset'], entry['bytes'])
    return decode_method5(raw, entry['decoded_bytes']) if entry['compression'] == 5 else raw


def visible(im):
    im = im.convert('RGBA')
    im.putalpha(im.getchannel('A').point(lambda x: min(255, x * 2)))
    return im


def clean(im, size, material=False):
    # Work in premultiplied space at transparent edges, then sharpen color
    # without changing the opacity mask or adding white halos to the cutout.
    scaled = resize_material(im, size) if material else im.resize(size, LANCZOS)
    color = scaled.convert('RGB').filter(ImageFilter.UnsharpMask(1.35, 92, 4))
    color.putalpha(scaled.getchannel('A'))
    return color


def school_art(disc, roster, folder):
    """Replace generic FCS monograms with the actual marks on the disc."""
    folder.mkdir(parents=True, exist_ok=True)
    _, span, records = archive(disc, 'DATA/UIS_TMLO.DAT')
    paths = {}
    for row in roster:
        if row['division'] != 'FCS' or not row['source'].startswith('custom/'):
            continue
        raw = read(span, records[int(row['menu_slot'])])
        w, h, rgba, _, _ = decode_one_4bit(raw)
        mark = Image.frombytes('RGBA', (w, h), rgba)
        mask = mark.getchannel('A')
        if mask.getextrema()[1] <= 128:
            mark = visible(mark)
        mark = clean(mark, (512, 512))
        mark.putalpha(mark.getchannel('A').point(lambda a: max(0, min(255, round((a-6)*1.05)))))
        path = folder / (row['mesh_code'] + '.png')
        mark.save(path)
        paths[row['mesh_code']] = path
    return paths


def uniform_choices(disc, roster):
    _, _, sector, size = disc.find('DATA/STRMDATA.DB')
    disc.file.seek(sector * 2048)
    data = disc.file.read(size)
    schools = {int(r['team']): r for r in roster}
    found = set()
    for row in db_rows(data, b'TUNI'):
        team, choice = row[b'TOID'], row[b'TUCO']
        if team not in schools or choice > 1:
            continue
        if (team, choice) in found:
            raise ValueError(f'Duplicate kit {team}/{choice}')
        found.add((team, choice))
        school = schools[team]
        if school['division'] == 'FCS' or school['mesh_code'] in SCHOOLS:
            yield school, row[b'UFID'], choice
    if found != {(t, c) for t in schools if t not in INACTIVE for c in range(2)}:
        raise ValueError('Unexpected home/away uniform inventory')


def school_kits(disc, roster, affiliations, menu, arts):
    _, span, records = archive(disc, 'DATA/UNIFORM.DAT')
    choices = list(uniform_choices(disc, roster))
    slot = next(slot for row, slot, choice in choices if row['mesh_code'] == 'PENNST' and choice == 0)
    entry = records[slot]
    data, names, desc, palettes, ranges = read_uniform_record(entry, span.read(entry['offset'], entry['bytes']))
    _, _, first, pal = ranges[names.index('HIPTHIGH')]
    blank = Image.frombytes('P', (256, 256), decode_indices(data, desc[first]).translate(CSM1))
    blank.putpalette(palettes[pal], 'RGBA')
    blank = blank.convert('RGB')
    for row, slot, choice in choices:
        code = row['mesh_code']
        entry = records[slot]
        data, names, desc, palettes, ranges = read_uniform_record(entry, span.read(entry['offset'], entry['bytes']))
        parts = ['HELMET']
        if code in PANTS:
            parts.append('HIPTHIGH')
        if code not in SCHOOLS:
            parts.append('TORSOSLEEVE')
        for name in parts:
            helmet = name == 'HELMET'
            _, levels, first, pal = ranges[names.index(name)]
            if levels != 4 or len(palettes[pal]) != 1024:
                raise ValueError(f'Unsupported kit {slot} {name}')
            for level in range(levels):
                descriptor = desc[first + level]
                w, h, depth = descriptor[:3]
                if (w, h, depth) != (256 >> level, (128 if helmet else 256) >> level, 1):
                    raise ValueError(f'Invalid plane {slot}/{name}/{level}')
                source = Image.frombytes('P', (w, h), decode_indices(data, descriptor).translate(CSM1))
                source.putpalette(palettes[pal], 'RGBA')
                rgba = source.convert('RGBA')
                scale = 2 if not level and helmet else 1
                if level == 0 and name == 'HIPTHIGH':
                    paint = pants(rgba, blank, code, arts[code], choice == 0)
                elif level == 0 and helmet and code == 'FLORST':
                    paint = seminoles_helmet(rgba)
                elif level == 0 and helmet and code == 'USFXXX':
                    paint = bulls_helmet(rgba)
                elif level == 0:
                    # Keep each shell's original mirrored decals, vents and
                    # center stripe in UV space, including asymmetrical shells.
                    base = visible(rgba)
                    color = ImageEnhance.Color(base.convert('RGB')).enhance(1.085)
                    color = ImageEnhance.Contrast(color).enhance(1.045)
                    color.putalpha(base.getchannel('A'))
                    if helmet and code in SCHOOLS:
                        # Retain white, metallic and black shell details. Bring
                        # the colored areas closer to the program's palette.
                        primary, trim = (bytes.fromhex(c) for c in SCHOOLS[code])
                        def tint(pixel):
                            rgb = pixel[:3]
                            if max(rgb)-min(rgb) < 30:
                                return pixel
                            best = min((primary, trim), key=lambda c: sum((a-b)**2 for a,b in zip(rgb,c)))
                            if sum((a-b)**2 for a,b in zip(rgb,best)) > 85**2:
                                return pixel
                            return tuple(round(.55*a+.45*b) for a,b in zip(rgb,best))+(pixel[3],)
                        colors = {pixel:tint(pixel) for pixel in set(color.getdata())}
                        color.putdata([colors[pixel] for pixel in color.getdata()])
                    paint = clean(color, (512, 256 if helmet else 512), material=True)
                    if not helmet:
                        league = affiliations[code]
                        with Image.open(menu.get(league, arts[code])) as src:
                            badge = src.convert('RGBA')
                        badge = ImageOps.contain(badge.crop(badge.getchannel('A').getbbox()), (38, 28), LANCZOS)
                        trim = Image.new('RGBA', badge.size, '#ffffff' if not choice else '#181d2b')
                        trim.putalpha(badge.getchannel('A').filter(ImageFilter.MaxFilter(3)))
                        trim.alpha_composite(badge)
                        alpha = paint.getchannel('A')
                        paint.putalpha(255)
                        paint.alpha_composite(trim, (213 - badge.width//2, 348 - badge.height//2))
                        paint.putalpha(alpha)
                result = resize_material(paint, (w*scale, h*scale))
                label = row['school'] + (' Away ' if choice else ' Home ') + name
                yield slot, label, level, rgba, result


def fan_materials(disc):
    _, span, records = archive(disc, 'DATA/FANDATA.DAT')
    for slot in [*range(12, 17), 108, 109, 110, 111, 112, 119, 120]:
        data = read(span, records[slot])
        groups, desc = mmap_descriptors(Span(io.BytesIO(data), 0, len(data)), dict(offset=0, bytes=len(data)))
        palettes = read_palettes(data)
        if groups not in (1, 2) or len(palettes) != groups or len(desc) != groups:
            raise ValueError(f'Unrecognized fan material {slot}')
        for i, descriptor in enumerate(desc[:1]):
            w, h = descriptor[:2]
            source = Image.frombytes('P', (w, h), decode_indices(data, descriptor).translate(CSM1))
            source.putpalette(palettes[i], 'RGBA')
            im = visible(source)
            paint = clean(im, (2*w, 2*h), material=True)
            yield slot, i, source.convert('RGBA'), paint


# Day mesh slots. Night and weather variants with the same decoded
# texture share the same lookup key. Preserve the scoreboard's live area.
VENUES = {
    'GEORGA': (480, [(64, 67)]), 'OREGON': (1092, [(7, 7)]),
    'PENNST': (1116, [(10, 10)]), 'LSUXXX': (708, [(42, 45)]),
    'TENNES': (1344, [(31, 31)]), 'FLORST': (444, [(37, 42)]),
    'CLEMSO': (288, [(24, 24)]), 'MIAMFL': (756, [(5, 8)]),
    'OLEMIS': (1080, [(44, 47)]),
}
ADS = {
    'CLEMSO': (37, 39, [(217, 70, 251, 128), (217, 132, 251, 186)]),
    'MIAMFL': (32, 37, [(6, 21, 51, 56)]),
    'OLEMIS': (31, 31, [(3, 142, 65, 187), (190, 142, 253, 187)]),
}


def banner(im, code, path):
    base, trim = SCHOOLS[code]
    cloth = im.resize((im.width*2, im.height*2), LANCZOS)
    fabric = Image.new('RGBA', cloth.size, '#' + base)
    draw = ImageDraw.Draw(fabric)
    w, h = fabric.size
    for y in (h//10, h-h//10):
        draw.line((0, y, w, y), '#' + trim, max(2, h//32))
    with Image.open(path) as src:
        mark = src.convert('RGBA')
    mark = ImageOps.contain(mark.crop(mark.getchannel('A').getbbox()), (w*4//5, h*7//10), LANCZOS)
    pos = ((w-mark.width)//2, (h-mark.height)//2)
    border = ImageOps.expand(mark.getchannel('A'), 3).filter(ImageFilter.MaxFilter(5))
    fabric.paste('#ffffff', (pos[0]-3, pos[1]-3, pos[0]+mark.width+3, pos[1]+mark.height+3), border)
    fabric.alpha_composite(mark, pos)
    # Use a low-frequency fold pattern so old lettering doesn't show through.
    light = Image.new('L', (w, 1))
    light.putdata([round(227 + 18*math.sin(17*x/w) + 10*math.sin(39*x/w)) for x in range(w)])
    result = Image.composite(fabric, Image.new('RGBA', fabric.size, 'black'), light.resize(fabric.size))
    result.putalpha(cloth.getchannel('A'))
    return result


def billboard(im, cells):
    paint = clean(im, (im.width*2, im.height*2))
    for i, (x, y, right, bottom) in enumerate(cells):
        tile = Image.new('RGBA', (2*(right-x), 2*(bottom-y)), ['#092848', '#cf4c24'][i])
        draw = ImageDraw.Draw(tile)
        w, h = tile.size
        draw.polygon([(0, h), (w, h*3//4), (w, h)], fill='#f5ca52')
        face = ImageFont.truetype(str(FONT), size=min(w//3, h//3))
        draw.text((w//2, h*2//5), ['SUMMIT', 'RALLY'][i], font=face, anchor='mm', fill='white')
        paint.paste(tile, (2*x, 2*y))
    return paint


def stadium_art(disc, arts):
    _, span, records = archive(disc, 'DATA/STADIUMS.DAT')
    for code, (slot, banners) in VENUES.items():
        data = read(span, records[slot])
        if data[8:36].split(b'\0')[0] != (code+'f.smf').encode():
            raise ValueError(f'Unexpected stadium {slot}')
        pairs = material_texture_pairs(data)
        ts, ps = planes(data, 44), planes(data, 48)
        for ti, pi in banners + ([ADS[code][:2]] if code in ADS else []):
            if (ti, pi) not in pairs:
                raise ValueError(f'Missing {code} material {ti}/{pi}')
            t, p = ts[ti], ps[pi]
            w, h, mode, size = struct.unpack_from('<4I', data, t)
            indices = data[t+16:t+16+size]
            if mode == 1:
                pal = gs_palette(data, p)
            else:
                raise ValueError("Expected an 8-bit banner or ad")
            im = Image.frombytes('P', (w, h), indices)
            im.putpalette(pal, 'RGBA')
            if (ti, pi) in banners:
                paint = banner(visible(im), code, arts[code])
                label = 'banner'
            else:
                paint = billboard(visible(im), ADS[code][2])
                label = 'scoreboard ads'
            yield slot, code+' '+label, ti, im.convert('RGBA'), paint, mode


def endzone(textures, code):
    # Retain the custom wordmark, alignment, field cutouts and school-specific
    # lettering. Shape the paint at full resolution before filtering the mips.
    w, h, pal, raw = textures[0]
    img = Image.frombytes('P', (w,h), bytes(i for b in raw for i in (b&15,b>>4)))
    img.putpalette(pal, 'RGBA')
    img = visible(img)
    color = ImageEnhance.Color(img.convert('RGB')).enhance(1.16)
    color = ImageEnhance.Contrast(color).enhance(1.08)
    color.putalpha(img.getchannel('A'))
    if code == 'NOTDAM':  # traditional goal-line slashes
        return clean(color, color.size)
    mask = color.getchannel('A')
    if mask.getextrema()[0] == 0:
        border = Image.new('RGBA', color.size, '#' + SCHOOLS[code][1])
        border.putalpha(mask.filter(ImageFilter.MaxFilter(5)))
        border.alpha_composite(color)
        color = border
    return clean(color, color.size)


def guide_marks(roster, arts, output):
    """Build a launcher sheet in menu slot order from the same school art."""
    sheet = Image.new('RGBA', (16*96, 13*96))
    slots = set()
    for row in roster:
        slot = int(row['menu_slot'])
        if slot not in range(198) or slot in slots:
            raise ValueError(f'Invalid school slot {slot}')
        slots.add(slot)
        with Image.open(arts[row['mesh_code']]) as src:
            mark = src.convert('RGBA')
        bounds = mark.getchannel('A').getbbox()
        if not bounds:
            raise ValueError(f'Empty guide mark at slot {slot}')
        mark = ImageOps.contain(mark.crop(bounds), (88, 88), LANCZOS)
        sheet.paste(mark, (slot%16 * 96 + (96-mark.width)//2, slot//16 * 96 + (96-mark.height)//2))
    if len(slots) != 198:
        raise ValueError('Incomplete conference guide')
    sheet.save(output)
