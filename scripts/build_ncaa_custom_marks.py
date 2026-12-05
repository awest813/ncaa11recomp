#!/usr/bin/env python3
"""Draw the custom FCS varsity monograms in each disc logo's colors."""
import argparse
from collections import Counter
import csv
from pathlib import Path

from PIL import Image as Raster, ImageDraw, ImageFont
from audit_ncaa_assets import Image
from ea_madden import decode_method5
from extract_ncaa_menu_background import decode_one_4bit
from match_ncaa_asset_captures import archive

ROOT = Path(__file__).resolve().parents[1]


def draw_mark(letters, colors, font):
    # Cut corners and the double outline remain distinct on a small scoreboard.
    glyph = Raster.new('L',(1200,480))
    ImageDraw.Draw(glyph).text((26,12),letters,font=font,fill=255,stroke_width=3)
    glyph = glyph.crop(glyph.getbbox())
    glyph.thumbnail((425,319),Raster.Resampling.LANCZOS)
    w,h=glyph.size
    mask=Raster.new('L',(512,512))
    mask.paste(glyph,((512-w)//2,(512-h)//2))
    from PIL import ImageFilter
    art=Raster.new('RGBA',mask.size)
    for expanded, color in ((33,(245,242,228)),(25,colors[1]),(7,(24,24,27)),(1,colors[0])):
        stroke=mask if expanded==1 else mask.filter(ImageFilter.MaxFilter(expanded))
        art.paste(color+(255,), (0,0), stroke)
    return art


def build(iso,font_path):
    disc=Image(iso)
    font=ImageFont.truetype(str(font_path),290)
    with disc.file, (ROOT/'docs/hd/team-logo-roster.csv').open() as source:
        _,span,records=archive(disc,'DATA/UIS_TMLO.DAT')
        for row in csv.DictReader(source):
            if row['division']!='FCS' or not row['source'].startswith('custom/'):continue
            rec=records[int(row['menu_slot'])]
            data=decode_method5(span.read(rec['offset'],rec['bytes']),rec['decoded_bytes'])
            _,_,rgba,_,_=decode_one_4bit(data)
            colors=Counter(tuple(rgba[i:i+3]) for i in range(0,len(rgba),4) if rgba[i+3]>=210)
            chromatic=[c for c,_ in colors.most_common() if max(c)-min(c)>40 and max(c)>66]
            primary=next(iter(chromatic),colors.most_common(1)[0][0])
            secondary=next((c for c in chromatic if sum(abs(a-b) for a,b in zip(c,primary))>175),(31,32,40))
            draw_mark(row['letters'],(primary,secondary),font).save(ROOT/'assets/hd/custom-marks'/Path(row['source']).name)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso',type=Path)
    parser.add_argument('font_path',type=Path)
    build(**vars(parser.parse_args()))
