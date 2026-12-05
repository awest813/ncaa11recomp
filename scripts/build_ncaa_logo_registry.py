#!/usr/bin/env python3
"""Index team, field and stadium artwork by the original GS texture colors."""
import argparse
from array import array
from collections import defaultdict
import csv
import gzip
import hashlib
from pathlib import Path
import struct
import sys

from PIL import Image as Raster
from audit_ncaa_assets import Image
from audit_ncaa_ui_sources import rgba_image
from build_ncaa_brand_pack import mark_payload
from build_ncaa_event_marks import INVENTORIES as MENU_BADGE_INVENTORIES
from build_ncaa_family_controller import family_texture
from build_ncaa_field_color import FIELD_COLOR_NAMES, detail_pattern, field_color_planes, upscale_field_color
from build_ncaa_stadium_art import (
    BANNERS, DECALS, SHARED_RIBBED_SURFACE, decal_art, gs_palette, planes,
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


def unpack(packed):
    return bytes(i for b in packed for i in (b&15,b>>4))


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


def build(iso,library,output,report,conflict_report=None,family_font=None,compact=False):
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
    def add(w,h,src,dst,scale,group,archive_name,slot,name,plane=0):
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
        alpha_range = (min(colors[3]), max(colors[3]))
        registrations.setdefault(ident, set()).add(
            (archive_name, slot, name, plane, *alpha_range))
        previous = matches.get(ident)
        if previous and (previous[1], previous[2]) != (replacement, scale):
            conflicts.add(ident)
        # 128 is opaque on the GS. These placeholder planes are blank or
        # have at most 1.6% opacity and must not gain visible school artwork.
        if group == 2 and alpha_range[1] <= 2:
            invisible.add(ident)
        groups = group if previous is None else previous[3] | group
        matches[ident] = (key(w,h,src), replacement, scale, groups, intern(src))
    disc=Image(iso)
    with disc.file, report.open('w') as audit:
        log=csv.writer(audit)
        log.writerow(['archive','slot','asset','planes'])
        _,span,records=archive(disc,'DATA/UIS_TMLO.DAT')
        for slot,art in sorted(menu.items()):
            r=records[slot]
            data=decode_method5(span.read(r['offset'],r['bytes']),r['decoded_bytes'])
            w,h,_,packed,palette=decode_one_4bit(data)
            if slot in badge_colors:
                # The badge already uses the full logo allocation.
                # Keep a consistent headline size across the menu list.
                with Raster.open(art) as badge:
                    paint = badge.convert('RGBA')
                if paint.size != (512, 512):
                    raise ValueError(f'Unexpected menu badge dimensions for slot {slot}')
            else:
                _,_,paint=mark_payload(data,art)
            add(w,h,source4(packed,palette),artwork_pixels(paint,badge_colors.get(slot,256)),4,1,'UIS_TMLO',slot,art.name)
            log.writerow(['UIS_TMLO',slot,art.name,1])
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
            if name in FIELD_COLOR_NAMES:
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
            tex=planes(data,44)
            palettes=planes(data,48)
            if len(tex)!=3 or len(palettes)!=1:continue
            p=palettes[0]
            if struct.unpack_from('<4I',data,p)!=(0,3,64,0):continue
            pal=data[p+16:p+80]
            for plane, off in enumerate(tex):
                w,h,mode,n=struct.unpack_from('<4I',data,off)
                if mode or n!=w*h//2:raise ValueError('Unexpected mesh texture')
                dstkey=(code,w,h)
                if dstkey not in seen:
                    with Raster.open(arts[code]) as f: im=f.convert('RGBA')
                    im=im.crop(im.getchannel('A').getbbox())
                    im.thumbnail((504,504),Raster.Resampling.LANCZOS)
                    box=Raster.new('RGBA',(512,512))
                    box.paste(im,((512-im.width)//2,(512-im.height)//2))
                    seen[dstkey]=artwork_pixels(box.resize((2*w,2*h),Raster.Resampling.LANCZOS),16)
                add(w,h,source4(data[off+16:off+16+n],pal),seen[dstkey],2,2,'FLDDATA',r['index'],name,plane)
            log.writerow(['FLDDATA',r['index'],name,len(tex)])
        _,span,records=archive(disc,'DATA/STADIUMS.DAT')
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
        if ident in conflicts or ident in invisible:continue
        w,h,_=ident
        buckets[digest%BUCKETS].append((digest,w|(h<<16),src,dst,scale,group))
    count=sum(map(len,buckets.values()))
    # Drop texture data that has no live descriptor. This also removes
    # replaced encodings left by palette-order aliases.
    referenced = {offset for bucket in buckets.values()
                  for _, _, src, dst, _, _ in bucket for offset in (src, dst)}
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
            words.extend((digest,dim,pool_base+offsets[src],pool_base+offsets[dst],scale,group))
    if sys.byteorder!='little':words.byteswap()
    with gzip.GzipFile(str(output),'wb',compresslevel=6,mtime=0) as out:
        version = b'N11MARK2' if compact else b'N11MARK1'
        out.write(version+struct.pack('<I',7 if family_font else 3));out.write(words.tobytes());out.write(pool)
    print(f'{count} verified texture keys, {len(conflicts - invisible)} ambiguous and '
          f'{len(invisible)} invisible source keys omitted, {(len(pool)+len(words)*4)/1048576:.1f} MiB of GPU tables')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('iso','library','output','report'):parser.add_argument(name,type=Path)
    parser.add_argument('--conflict-report', type=Path)
    parser.add_argument('--family-font', type=Path, help='Open-licensed TTF for the Xbox Family Play diagram')
    parser.add_argument('--compact', action='store_true', help='Use the experimental tiled replacement layout')
    build(**vars(parser.parse_args()))
