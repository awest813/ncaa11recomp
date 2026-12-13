#!/usr/bin/env python3
"""Index team, field and stadium artwork by the original GS texture colors."""
import argparse
from array import array
from collections import defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys

from PIL import Image as Raster, ImageFilter, ImageOps
from audit_ncaa_assets import Image
from audit_ncaa_ui_sources import rgba_image
from build_ncaa_brand_pack import mark_payload
from build_ncaa_event_marks import INVENTORIES as MENU_BADGE_INVENTORIES, badge, SEASON_BADGES, season_badge
from ncaa_uniform_sets import OPTIONS, photo_sets
from ncaa_power import power_sets
from ncaa_campus import endzone, guide_marks, fan_materials, school_art, school_kits, stadium_art
from ncaa_blue_bloods import SCHOOLS, jerseys, midfield, penn_state_alternate, resize_material
from ncaa_conferences import field_affiliations, field_region
from build_ncaa_family_controller import family_texture
from build_ncaa_field_color import FIELD_COLOR_NAMES, detail_pattern, field_color_planes, upscale_field_color
from build_ncaa_stadium_art import (
    BANNERS, DECALS, SHARED_RIBBED_SURFACE, decal_art, field_logo_planes, gs_palette, planes,
    revised_banner, shared_ribbed_surface,
)
from ea_madden import decode_method5
from extract_ncaa_menu_background import decode_one_4bit
from match_ncaa_asset_captures import archive

ROOT=Path(__file__).resolve().parents[1]
BUCKETS=4096


def indexed(indices, palette, bits):
    if bits==4:
        indices=bytes(a|(b<<4) for a,b in zip(indices[::2],indices[1::2]))
    return struct.pack('<I',bits)+palette.ljust(4*(1<<bits),b'\0')+indices


def artwork_pixels(art,colors):
    im=art.quantize(colors=colors,method=Raster.Quantize.FASTOCTREE)
    palette=bytearray(im.getpalette('RGBA')[:4*colors])
    palette[3::4]=bytes((a+1)//2 for a in palette[3::4])
    return indexed(im.tobytes(),palette,4 if colors==16 else 8)


def material_pixels(art, colors=256):
    # Pillow merges alpha-zero entries during RGBA quantization. A one-unit
    # bias preserves the color channels. Remove it before writing GS alpha.
    image = art.copy()
    image.putalpha(art.getchannel('A').point(lambda a: min(255, a+1)))
    im = image.quantize(colors=colors, method=Raster.Quantize.FASTOCTREE)
    palette = bytearray(im.getpalette('RGBA')[:4*colors])
    palette[3::4] = bytes(128 if a == 255 else a//2 for a in palette[3::4])
    return indexed(im.tobytes(), palette, 4 if colors == 16 else 8)


def menu_pixels(paint, colors, budget=False):
    """Use a smaller palette only on simple marks with small visible changes."""
    if budget and colors == 256:
        from PIL import ImageChops, ImageStat
        original = paint.quantize(colors=256, method=Raster.Quantize.FASTOCTREE).convert('RGBA')
        reduced = original.quantize(colors=16, method=Raster.Quantize.FASTOCTREE).convert('RGBA')
        delta = ImageChops.difference(original.convert('RGBa'), reduced.convert('RGBa'))
        if max(high for _, high in delta.getextrema()) <= 64 and sum(ImageStat.Stat(delta).mean) <= 3.2:
            return artwork_pixels(original, 16)
    return artwork_pixels(paint, colors)


def unpack(packed):
    return bytes(i for b in packed for i in (b&15,b>>4))


def wide_field_art(texture, regions, school, menu):
    """Replace only the audited cells of the base-level stadium decal atlas."""
    width, height, palette, packed = texture
    original = Raster.frombytes('P', (width, height), unpack(packed))
    palette = bytearray(palette)
    palette[3::4] = bytes(min(255, a * 2) for a in palette[3::4])
    original.putpalette(bytes(palette), 'RGBA')
    original = original.convert('RGBA')
    out = original.resize((2 * width, 2 * height), Raster.Resampling.LANCZOS)
    for region in regions:
        left, right = int(region['left']), int(region['right'])
        top, bottom = int(region['top']), int(region['bottom'])
        if not (0 <= left < right <= width and 0 <= top < bottom <= height):
            raise ValueError(f"Invalid field atlas bounds for {region['mesh']}")
        cell = original.crop((left, top, right, bottom))
        background = tuple(bytes.fromhex(region['background_rgba'] or '00000000'))
        bounds = cell.getchannel('A').point(lambda alpha: 255 if alpha > background[3] + 4 else 0).getbbox()
        if bounds is None:
            raise ValueError(f"Empty field atlas cell in {region['mesh']}")
        x0, y0, x1, y1 = bounds
        source = region['source']
        if source != 'school' and not source.isdigit():
            mark = badge(dict(kind='conference', headline=source.upper(), subhead='FOOTBALL',
                              accent='77bcf7'), ROOT / 'assets/hd/fonts/barlowcondensed/BarlowCondensed-BoldItalic.ttf')
        else:
            path = school if source == 'school' else menu[int(source)]
            with Raster.open(path) as src:
                mark = src.convert('RGBA')
        mark = mark.crop(mark.getchannel('A').getbbox()).rotate(int(region['ccw_degrees']), expand=True)
        box = (2 * (x0 + left), 2 * (y0 + top), 2 * (x1 + left), 2 * (y1 + top))
        available = box[2] - box[0], box[3] - box[1]
        # The supplied navy ACC wordmark loses its edge against shaded turf.
        # Keep a white paint outline inside the existing field placement.
        border = max(1, round(min(available) * 0.025)) if region['source'] == '325' else 0
        ratio = min((available[0] - 2*border) / mark.width, (available[1] - 2*border) / mark.height)
        mark = mark.resize((max(1, round(mark.width * ratio)), max(1, round(mark.height * ratio))), Raster.Resampling.LANCZOS)
        if border:
            mark = ImageOps.expand(mark, border, (0, 0, 0, 0))
            outline = Raster.new('RGBA', mark.size, 'white')
            outline.putalpha(mark.getchannel('A').filter(ImageFilter.MaxFilter(2*border + 1)))
            outline.alpha_composite(mark)
            mark = outline
        out.paste(background, (2 * left, 2 * top, 2 * right, 2 * bottom))
        out.alpha_composite(mark, ((box[0] + box[2] - mark.width) // 2, (box[1] + box[3] - mark.height) // 2))
    return out


def source4(packed,palette):
    return struct.pack('<I',4)+palette+packed


def exact_indexed_source(rgba):
    palette = {}
    indices = bytearray()
    for at in range(0, len(rgba), 4):
        color = rgba[at:at + 4]
        indices.append(palette.setdefault(color, len(palette)))
    return indexed(indices, b''.join(palette), 8)


def source_colors(texture):
    """Return the exact GS colors read by the renderer, independent of CLUT order."""
    bits = texture[0]
    palette_end = 4 + 4 * (1 << bits)
    palette = texture[4:palette_end]
    indices = texture[palette_end:]
    if bits == 4:
        indices = unpack(indices)
    return tuple(indices.translate(palette[channel::4].ljust(256, b'\0'))
                 for channel in range(4))


def keyed_color(texture,index):
    bits=texture[0]
    at=4+4*(1<<bits)
    value=(texture[at+index//2]>>(4*(index%2)))&15 if bits==4 else texture[at+index]
    return struct.unpack_from('<I',texture,4+4*value)[0]


TILED_INDEX = 0x100
TILE_SIZE = 8


def tiled_art(texture, width, height):
    """Deduplicate 8x8 replacement tiles without changing any palette index."""
    bits = texture[0]
    palette_end = 4 + 4 * (1 << bits)
    if (width & (width - 1) or width % TILE_SIZE or height % TILE_SIZE
            or width * height > 65536 * TILE_SIZE**2):
        return texture
    pitch = width * bits // 8
    row_bytes = TILE_SIZE * bits // 8
    indices = memoryview(texture)[palette_end:]
    tiles = {}
    directory = array('H')
    for top in range(0, height, TILE_SIZE):
        for left in range(0, pitch, row_bytes):
            tile = b''.join(indices[y*pitch + left:y*pitch + left + row_bytes]
                            for y in range(top, top + TILE_SIZE))
            directory.append(tiles.setdefault(tile, len(tiles)))
    if len(directory) % 2:
        directory.append(0)
    if sys.byteorder != 'little':
        directory.byteswap()
    map_data = directory.tobytes()
    if 8 + len(map_data) + len(tiles) * row_bytes * TILE_SIZE >= len(indices):
        return texture
    return (struct.pack('<3I', TILED_INDEX | bits, width.bit_length()-1, len(map_data)//4)
            + texture[4:palette_end] + map_data + b''.join(tiles))


def key(w,h,texture):
    value=w*65536+h
    for i in range(16):
        x=((i*37+17)%61+1)*w//64
        y=((i*23+29)%59+2)*h//64
        value=((value^keyed_color(texture,y*w+x))*16777619)&0xffffffff
    return value


def build(iso,library,output,report,conflict_report=None,family_font=None,compact=False,field_season=2010,logos_only=False,blue_bloods=False,campus=False):
    if campus and not blue_bloods:
        raise ValueError('Campus art requires the 2026 featured uniforms')
    if blue_bloods and (field_season != 2026 or not logos_only or family_font):
        raise ValueError('Use --blue-bloods with --field-season 2026 --logos-only and no Family Play pack')
    roster=list(csv.DictReader((ROOT/'docs/hd/team-logo-roster.csv').open()))
    arts={r['mesh_code']:(ROOT/'assets/hd/custom-marks'/Path(r['source']).name
          if r['source'].startswith('custom/') else library/r['source']) for r in roster}
    for r in csv.DictReader((ROOT/'docs/hd/field-logo-library.csv').open()):
        arts.setdefault(r['mesh_code'],library/r['library_png'])
    menu={int(r['menu_slot']):arts[r['mesh_code']] for r in roster}
    badge_colors = {}
    for path in MENU_BADGE_INVENTORIES:
        with path.open(newline='') as inventory:
            for row in csv.DictReader(inventory):
                slot = int(row['slot'])
                if row['library']:
                    menu[slot] = library / row['library']
                else:
                    menu[slot] = ROOT / 'assets/hd/event-marks' / f'{slot}.png'
                    badge_colors[slot] = 16
    affiliations = field_affiliations(roster) if field_season == 2026 else {}
    wide_regions = defaultdict(list)
    with (ROOT / 'docs/hd/field-wide-marks.csv').open(newline='') as inventory:
        for row in csv.DictReader(inventory):
            wide_regions[int(row['slot'])].append(field_region(row, affiliations))
    native_wide = set()
    pool=bytearray()
    images={}
    sizes = {}
    replacements = {}
    matches={}
    seen={}
    registrations = {}
    conflicts = set()
    invisible = set()
    def intern(blob):
        digest=hashlib.sha256(blob).digest()
        if digest not in images:
            offset = len(pool)//4
            images[digest] = offset
            pool.extend(blob)
            pool.extend(bytes(-len(pool)%4))
            sizes[offset] = len(pool)//4 - offset
        return images[digest]
    variants = {}
    kit_options = {}
    photo_edition = campus and compact
    photo_slots = {155,156,159,160,348,349}
    def add(w,h,src,dst,scale,group,archive_name,slot,name,plane=0,alternate=None,control=None,options=()):
        # The shader reads colors rather than palette indices. Treat exact
        # colors in a different palette order as the same source.
        colors = source_colors(src)
        ident = (w, h, hashlib.sha256(b''.join(colors)).digest())
        if compact:
            layout = (w * scale, h * scale, dst)
            if layout not in replacements:
                replacements[layout] = intern(tiled_art(dst, *layout[:2]))
            replacement = replacements[layout]
        else:
            replacement = intern(dst)
        if control:
            choices = [intern(tiled_art(material_pixels(art), *art.size)) for art in options]
            if kit_options.setdefault(ident, (control, choices)) != (control, choices):
                raise ValueError(f'Incompatible variants for {name}')
        if alternate is not None:
            # The two-color striped pants fit a 4-bit palette. Keep the
            # chest embroidery and standard kit at full palette depth.
            alt = material_pixels(alternate, 16 if name.endswith(' HIPTHIGH') else 256)
            if compact:
                alt = tiled_art(alt, *alternate.size)
            variants[ident] = intern(alt)
        alpha_range = (min(colors[3]), max(colors[3]))
        registrations.setdefault(ident, set()).add(
            (archive_name, slot, name, plane, *alpha_range))
        previous = matches.get(ident)
        if previous and (previous[1], previous[2]) != (replacement, scale):
            conflicts.add(ident)
        # 128 is opaque on the GS. These placeholder planes are blank or
        # have at most 1.6% opacity and must not gain visible school artwork.
        # A few field logos have isolated opaque specks in an otherwise
        # empty plane. Their total alpha covers less than 0.1% of the area.
        field_logo = archive_name == 'FLDDATA' and name.startswith(('mf', 'lg', 'tf'))
        sparse_logo = field_logo and 1000 * sum(colors[3]) < 128 * w * h
        if group == 2 and (alpha_range[1] <= 2 or sparse_logo):
            invisible.add(ident)
        groups = group if previous is None else previous[3] | group
        matches[ident] = (key(w,h,src), replacement, scale, groups, intern(src))
    disc=Image(iso)
    with disc.file, report.open('w') as audit:
        log=csv.writer(audit)
        log.writerow(['archive','slot','asset','planes'])
        if campus:
            arts.update(school_art(disc, roster, output.parent / 'school-marks'))
            guide_marks(roster, arts, output.parent / 'school-guide.png')
            menu.update({int(r['menu_slot']):arts[r['mesh_code']] for r in roster})
        featured = {int(r['menu_slot']) for r in roster if r['mesh_code'] in SCHOOLS}
        _,span,records=archive(disc,'DATA/UIS_TMLO.DAT')
        for slot,art in sorted(menu.items()):
            r=records[slot]
            data=decode_method5(span.read(r['offset'],r['bytes']),r['decoded_bytes'])
            w,h,_,packed,palette=decode_one_4bit(data)
            if blue_bloods and slot in SEASON_BADGES:
                paint = season_badge(slot)
            elif slot in badge_colors:
                # The badge already uses the full logo allocation.
                # Keep a consistent headline size across the menu list.
                with Raster.open(art) as badge:
                    paint = badge.convert('RGBA')
                if paint.size != (512, 512):
                    raise ValueError(f'Unexpected menu badge dimensions for slot {slot}')
            else:
                _,_,paint=mark_payload(data,art)
            scale = 2 if campus and slot not in featured else 4
            if scale == 2:
                paint = paint.resize((w*scale, h*scale), Raster.Resampling.LANCZOS)
            add(w,h,source4(packed,palette),menu_pixels(paint,badge_colors.get(slot,256),blue_bloods and not compact),scale,1,'UIS_TMLO',slot,art.name)
            label = ' '.join(SEASON_BADGES[slot][:2]) if blue_bloods and slot in SEASON_BADGES else art.name
            log.writerow(['UIS_TMLO',slot,label,1])
        if blue_bloods:
            for slot, label, level, rgba, paint in jerseys(disc, roster, affiliations, menu, arts):
                if photo_edition and slot in photo_slots:
                    continue
                side = 256 >> level
                alternate = None
                if campus and label == 'Penn State Home':
                    if not level:
                        alt_shirt = penn_state_alternate(paint, False)
                    alternate = resize_material(alt_shirt, paint.size)
                add(side, side, exact_indexed_source(rgba), material_pixels(paint),
                    1 if level else 2, 4, 'UNIFORM', slot, label, level, alternate)
                if not level:
                    log.writerow(['UNIFORM', slot, label, 4])
        if campus:
            if photo_edition:
                for slot, label, level, image, paint in power_sets(disc, roster, affiliations, menu, arts):
                    legs = label.endswith(' HIPTHIGH')
                    add(*image.size, exact_indexed_source(image.tobytes()),
                        material_pixels(paint, 16 if legs else 256), 1, 4, 'UNIFORM', slot, label, level)
                    if not level:
                        log.writerow(['UNIFORM', slot, label, 4])
                for slot, label, level, image, paints, control in photo_sets(disc, roster, arts):
                    paint = paints[0]
                    add(*image.size, exact_indexed_source(image.tobytes()), material_pixels(paint),
                        paint.width // image.width, 4, 'UNIFORM', slot, label, level,
                        control=control, options=paints[1:])
                    if not level:
                        log.writerow(['UNIFORM', slot, label, 4])
            for slot, label, level, image, paint in school_kits(disc, roster, affiliations, menu, arts):
                if photo_edition and slot in photo_slots | {210,211,233,234}:
                    continue
                alternate = None
                if label == 'Penn State Home HIPTHIGH':
                    if not level:
                        alt_pants = penn_state_alternate(paint, True)
                    alternate = resize_material(alt_pants, paint.size)
                add(*image.size, exact_indexed_source(image.tobytes()), material_pixels(paint),
                    paint.width // image.width, 4, 'UNIFORM', slot, label, level, alternate)
                if not level:
                    log.writerow(['UNIFORM', slot, label, 4])
            for slot, level, image, paint in fan_materials(disc):
                add(*image.size, exact_indexed_source(image.tobytes()), material_pixels(paint),
                    2, 2, 'FANDATA', slot, 'Fan', level)
                log.writerow(['FANDATA', slot, 'Fan', 1])
            for slot, label, ti, image, paint, mode in stadium_art(disc, arts):
                add(*image.size, exact_indexed_source(image.tobytes()), artwork_pixels(paint, 256),
                    2, 2, 'STADIUMS', slot, label, ti)
                log.writerow(['STADIUMS', slot, label, 1])
        _,span,records=archive(disc,'DATA/FLDDATA.DAT')
        color_patterns = {turf: detail_pattern(turf) for turf in (False, True)}
        field_colors = {}
        for r in records:
            if not r['bytes']:continue
            old=span.read(r['offset'],r['bytes'])
            size=r['decoded_bytes']
            head=decode_method5(old,size,prefix=min(36,size)) if r['compression']==5 else old
            if head[:4]!=b'SMF\0':continue
            name=head[8:36].split(b'\0')[0].decode('ascii')
            if campus and name.startswith('ez') and name[2:8] in SCHOOLS:
                data = decode_method5(old, size) if r['compression'] == 5 else old
                textures = list(field_logo_planes(data))
                paint = endzone(textures, name[2:8])
                for level, (w,h,pal,pixels) in enumerate(textures):
                    out = paint.resize((w,h), Raster.Resampling.LANCZOS)
                    add(w,h,source4(pixels,pal),artwork_pixels(out,16),1,2,'FLDDATA',r['index'],name,level)
                log.writerow(['FLDDATA', r['index'], name, len(textures)])
                continue
            if name in FIELD_COLOR_NAMES:
                if logos_only:
                    continue
                data = decode_method5(old, size) if r['compression'] == 5 else old
                pattern = color_patterns[name == 'fieldcolor_turf.smf']
                for level, (side, palette, packed) in enumerate(field_color_planes(data)):
                    source = source4(packed, palette)
                    if source not in field_colors:
                        paint = upscale_field_color(side, palette, unpack(packed), pattern)
                        field_colors[source] = artwork_pixels(paint, 256)
                    add(side, side, source, field_colors[source], 2, 2, 'FLDDATA', r['index'], name, level)
                log.writerow(['FLDDATA', r['index'], name, 6])
                continue
            code=name[2:-4]
            if name[:2] not in ('mf','tf','lg') or code not in arts:continue
            data=decode_method5(old,size) if r['compression']==5 else old
            textures = list(field_logo_planes(data))
            if not textures:
                continue
            factor = 1 if campus and code not in SCHOOLS else 2
            if name.startswith('lg'):
                regions = wide_regions[r['index']]
                if not regions or any(row['mesh'] != name for row in regions):
                    raise ValueError(f"Missing wide field atlas mapping for slot {r['index']}: {name}")
                paint = wide_field_art(textures[0], regions, arts[code], menu) if regions[0]['source'] else None
                # Mixed atlases retain goal-line glyphs and secondary marks.
                # Reserve enough colors for those details alongside the new mark.
                width, height = textures[0][:2]
                mixed = paint is not None and (len(regions) > 1 or
                    tuple(int(regions[0][axis]) for axis in ('left', 'top', 'right', 'bottom')) != (0, 0, width, height))
                for plane, (w, h, pal, pixels) in enumerate(textures):
                    src = source4(pixels, pal)
                    if paint is None:
                        colors = source_colors(src)
                        native_wide.add((w, h, hashlib.sha256(b''.join(colors)).digest()))
                    else:
                        level = paint.resize((factor*w, factor*h), Raster.Resampling.LANCZOS)
                        add(w, h, src, artwork_pixels(level, 256 if mixed else 16), factor, 2, 'FLDDATA', r['index'], name, plane)
                log.writerow(['FLDDATA', r['index'], name, len(textures) if paint is not None else 0])
                continue
            for plane, (w, h, pal, pixels) in enumerate(textures):
                modern = blue_bloods and code in SCHOOLS and name.startswith('mf')
                dstkey=(code,w,h,modern)
                if modern and dstkey not in seen:
                    paint = midfield(arts[code], code).resize((2*w,2*h), Raster.Resampling.LANCZOS)
                    seen[dstkey] = artwork_pixels(paint, 16)
                if dstkey not in seen:
                    with Raster.open(arts[code]) as f: im=f.convert('RGBA')
                    im=im.crop(im.getchannel('A').getbbox())
                    im.thumbnail((504,504),Raster.Resampling.LANCZOS)
                    box=Raster.new('RGBA',(512,512))
                    box.paste(im,((512-im.width)//2,(512-im.height)//2))
                    seen[dstkey]=artwork_pixels(box.resize((factor*w,factor*h),Raster.Resampling.LANCZOS),16)
                add(w,h,source4(pixels,pal),seen[dstkey],factor,2,'FLDDATA',r['index'],name,plane)
            log.writerow(['FLDDATA',r['index'],name,len(textures)])
        _,span,records=archive(disc,'DATA/STADIUMS.DAT')
        if not logos_only:
            slot, texture, _, _ = SHARED_RIBBED_SURFACE
            record = records[slot]
            data = span.read(record['offset'], record['bytes'])
            if record['compression'] == 5:
                data = decode_method5(data, record['decoded_bytes'])
            indices, palette, paint = shared_ribbed_surface(data)
            label = 'Shared ribbed stadium surface'
            add(32, 32, source4(indices, palette), artwork_pixels(paint, 16), 4, 2,
                'STADIUMS', slot, label, texture)
            log.writerow(['STADIUMS',slot,label,1])
        for team,slot in [('LSUXXX',708),('OREGON',1092)]:
            r=records[slot]
            data=decode_method5(span.read(r['offset'],r['bytes']),r['decoded_bytes'])
            ti,pi,art,bg=BANNERS[team]
            off=planes(data,44)[ti];p=planes(data,48)[pi]
            preview=output.parent/(team+'-banner.png')
            old,_=revised_banner(data,off,p,library/art,bg,preview)
            pal=gs_palette(data,p)
            src=indexed(old,pal,8)
            with Raster.open(preview) as im:dst=artwork_pixels(im.resize((256,128),Raster.Resampling.LANCZOS),256)
            add(128,64,src,dst,2,2,'STADIUMS',slot,team,ti)
            log.writerow(['STADIUMS',slot,team+' cloth banner',1])
        for team, slots in {'FLORID': (432, 436)}.items():
            base_keys = {}
            for slot in slots:
                record = records[slot]
                data = decode_method5(span.read(record['offset'], record['bytes']), record['decoded_bytes'])
                if data[8:36].split(b'\0', 1)[0] not in (f'{team}f.smf'.encode(), f'{team}n.smf'.encode()):
                    raise ValueError('Unexpected stadium decal mesh')
                textures, palettes = planes(data, 44), planes(data, 48)
                for tex, pal, artwork, label in DECALS[team]:
                    palette = gs_palette(data, palettes[pal])
                    w, h, indices, paint = decal_art(data, textures[tex], palette, library / artwork, 4)
                    original = indexed(indices, palette, 8)
                    if tex in base_keys and original != base_keys[tex]:
                        raise ValueError(f'{label} differs in the alternate stadium mesh')
                    base_keys[tex] = original
                    add(w, h, original, artwork_pixels(paint, 256), 4, 2, 'STADIUMS', slot, label, tex)
                    log.writerow(['STADIUMS',slot,label,1])
        if family_font:
            _, span, records = archive(disc, 'DATA/UIS_COMN.DAT')
            slot = 63
            record = records[slot]
            data = span.read(record['offset'], record['bytes'])
            if record['compression'] == 5:
                data = decode_method5(data, record['decoded_bytes'])
            w, h, rgba = rgba_image(data)
            if (w, h) != (256, 128):
                raise ValueError('Unexpected Family Play controller texture dimensions')
            paint = artwork_pixels(family_texture(family_font), 256)
            add(w, h, exact_indexed_source(rgba), paint, 4, 4, 'UIS_COMN', slot, 'Family Play controller')
            log.writerow(['UIS_COMN',slot,'Family Play controller',1])
    if conflict_report:
        with conflict_report.open('w', newline='') as audit:
            log = csv.writer(audit)
            log.writerow(['reason', 'archive', 'slot', 'asset', 'plane', 'width', 'height',
                          'source_sha256', 'alpha_min', 'alpha_max'])
            for w, h, digest in sorted(conflicts | invisible):
                reason = 'invisible' if (w, h, digest) in invisible else 'ambiguous'
                for archive_name, slot, name, plane, alpha_min, alpha_max in sorted(registrations[w,h,digest]):
                    log.writerow([reason, archive_name, slot, name, plane, w, h, digest.hex(), alpha_min, alpha_max])
    buckets=defaultdict(list)
    for ident,(digest,dst,scale,group,src) in matches.items():
        if ident in conflicts or ident in invisible or ident in native_wide:continue
        w,h,_=ident
        buckets[digest%BUCKETS].append((digest,w|(h<<16),src,dst,scale,group))
    count=sum(map(len,buckets.values()))
    # Drop texture data that has no live descriptor. This also removes
    # replaced encodings left by palette-order aliases.
    referenced = {offset for bucket in buckets.values()
                  for _, _, src, dst, _, _ in bucket for offset in (src, dst)}
    # Keep alternate artwork in the same pool. Only change the eight
    # selected descriptors when the player explicitly chooses it.
    referenced.update(variants.values())
    redirects = {matches[key]: value for key, value in variants.items()}
    controls = {key: dict(labels=labels, rows=[]) for key, labels in OPTIONS.items()}
    selections = {matches[key]: value for key, value in kit_options.items()}
    for _, choices in selections.values():
        referenced.update(choices)
    switches = []
    offsets = {}
    cursor = 0
    for offset in sorted(referenced):
        offsets[offset] = cursor
        size = sizes[offset]
        pool[4*cursor:4*(cursor+size)] = pool[4*offset:4*(offset+size)]
        cursor += size
    del pool[4*cursor:]
    pool_base=4+BUCKETS*2+count*6
    words=array('I',[BUCKETS,count,pool_base,len(pool)//4])
    cursor=4+BUCKETS*2
    for i in range(BUCKETS):
        n=len(buckets[i]);words.extend((cursor,n));cursor+=6*n
    for i in range(BUCKETS):
        for digest,dim,src,dst,scale,group in buckets[i]:
            selection = selections.get((digest, dst, scale, group, src))
            if selection:
                control, choices = selection
                controls[control]['rows'].append([len(words)+3, pool_base+offsets[dst],
                                                  *(pool_base+offsets[x] for x in choices)])
            replacement = redirects.get((digest, dst, scale, group, src))
            if replacement is not None:
                switches.append([len(words)+3, pool_base+offsets[dst], pool_base+offsets[replacement]])
            words.extend((digest,dim,pool_base+offsets[src],pool_base+offsets[dst],scale,group))
    if sys.byteorder!='little':words.byteswap()
    # Bucket chains support multiple exact matches. Keep the shader hash
    # width fixed and bound the descriptor scan separately in the loader.
    if count > 2 * BUCKETS:
        raise ValueError(f'Team art exceeds descriptor limit at {count} keys')
    if len(pool) + len(words)*4 + 12 > 128*1024*1024:
        raise ValueError(f'Team art exceeds browser limit at {len(pool)/1048576:.2f} MiB')
    with gzip.GzipFile(str(output),'wb',compresslevel=6,mtime=0) as out:
        version = b'N11MARK2' if compact else b'N11MARK1'
        out.write(version+struct.pack('<I',7 if family_font or blue_bloods else 3));out.write(words.tobytes());out.write(pool)
    if campus:
        if len(switches) != 8:
            raise ValueError('Missing Penn State alternate texture levels')
        output.with_name('penn-state.json').write_text(json.dumps({
            'sha256': hashlib.sha256(output.read_bytes()).hexdigest(), 'switches': switches,
            'controls': controls if photo_edition else {}}))
    print(f'{count} verified texture keys, {len(conflicts - invisible)} ambiguous and '
          f'{len(invisible)} invisible source keys omitted, {(len(pool)+len(words)*4)/1048576:.1f} MiB of GPU tables')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('iso','library','output','report'):parser.add_argument(name,type=Path)
    parser.add_argument('--conflict-report', type=Path)
    parser.add_argument('--family-font', type=Path, help='Open-licensed TTF for the Xbox Family Play diagram')
    parser.add_argument('--campus', action='store_true', help='Include FCS kits, helmets, stadium and fan materials')
    parser.add_argument('--blue-bloods', action='store_true', help='2026 jerseys and midfield marks for featured schools')
    parser.add_argument('--logos-only', action='store_true',
                        help='Keep stock turf and stadium surface textures alongside the replacement marks')
    parser.add_argument('--field-season', type=int, choices=(2010, 2026), default=2010,
                        help='Football affiliations for mapped field badges only (default 2010)')
    parser.add_argument('--compact', action='store_true', help='Use the experimental tiled replacement layout')
    build(**vars(parser.parse_args()))
