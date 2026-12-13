#!/usr/bin/env python3
"""Draw original NCAA 11 menu badges from the event and team group inventories."""

import argparse
import csv
from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
INVENTORIES = (ROOT / 'docs/hd/menu-event-logos.csv', ROOT / 'docs/hd/menu-team-group-logos.csv')
OUTPUT = ROOT / 'assets/hd/event-marks'

# Original pictograms that distinguish the bowls at small menu sizes.
BOWL_ICONS = {
    'ALAMO': 'arch', 'EMERALD': 'gem', 'CAPITAL ONE': 'column', 'COTTON': 'cotton',
    'FIESTA': 'sun', 'TEXAS': 'star', 'GATOR': 'gator', 'HAWAII': 'wave',
    'HOLIDAY': 'palm', 'HUMANITARIAN': 'summit', 'INDEPENDENCE': 'star',
    'INSIGHT': 'spark', 'LAS VEGAS': 'spark', 'LIBERTY': 'bell',
    'CHAMPS SPORTS': 'trophy', 'GMAC': 'bridge', 'MOTOR CITY': 'wheel',
    'MUSIC CITY': 'music', 'NEW ORLEANS': 'music', 'ARMED FORCES': 'star',
    'ORANGE': 'orange', 'OUTBACK': 'summit', 'CHICK-FIL-A': 'flag',
    'ROSE': 'rose', 'POINSETTIA': 'rose', 'SUGAR': 'gem', 'SUN': 'sun',
    'MEINEKE CAR CARE': 'wheel', 'BCS': 'trophy', 'PAPAJOHNS.COM': 'flag',
    'NEW MEXICO': 'sun', 'INTERNATIONAL': 'globe',
    'ST. PETERSBURG': 'bridge', 'EAGLEBANK': 'wing',
}


def centered(draw, label, y, maximum, size, font, color):
    face = ImageFont.truetype(str(font), size)
    while draw.textlength(label, font=face) > maximum:
        size -= 1
        face = ImageFont.truetype(str(font), size)
    draw.text((256, y), label, font=face, fill=color, anchor='mm')


def radial(draw, count, outer, inner, fill):
    points = []
    for i in range(count * 2):
        angle = i * pi / count - pi / 2
        radius = outer if i % 2 == 0 else inner
        points.append((256 + cos(angle) * radius, 192 + sin(angle) * radius))
    draw.polygon(points, fill=fill)


def bowl_icon(draw, name, color, navy):
    if name == 'shield':
        draw.polygon([(229, 172), (256, 164), (283, 172), (278, 201), (256, 221), (234, 201)], fill=color)
        draw.line((242, 190, 253, 201, 271, 180), fill=navy, width=6)
    elif name == 'cactus':
        draw.line((256, 165, 256, 216), fill=color, width=10)
        draw.line((235, 178, 235, 193, 256, 193), fill=color, width=8)
        draw.line((277, 171, 277, 185, 256, 185), fill=color, width=8)
    elif name == 'peach':
        draw.ellipse((228, 179, 265, 216), fill=color)
        draw.ellipse((247, 179, 284, 216), fill=color)
        draw.polygon([(256, 179), (261, 163), (280, 161), (273, 173)], fill=color)
        draw.arc((237, 179, 264, 214), -75, 64, fill=navy, width=3)
    elif name in ('star', 'sun', 'spark'):
        radial(draw, {'star': 5, 'sun': 12, 'spark': 4}[name], 28, 13, color)
        if name == 'sun':
            draw.ellipse((245, 181, 267, 203), outline=navy, width=2)
    elif name in ('cotton', 'rose'):
        for x, y in ((240, 191), (256, 178), (272, 191), (256, 204)):
            draw.ellipse((x - 11, y - 11, x + 11, y + 11), fill=color, outline=navy, width=2)
        draw.ellipse((247, 183, 265, 201), fill=color, outline=navy, width=2)
    elif name == 'orange':
        draw.ellipse((234, 178, 278, 219), fill=color)
        draw.polygon(((258, 179), (269, 163), (286, 165), (276, 179)), fill=color)
    elif name in ('wheel', 'globe'):
        draw.ellipse((230, 166, 282, 218), outline=color, width=5)
        draw.line((232, 192, 280, 192), fill=color, width=3)
        if name == 'globe':
            draw.ellipse((244, 168, 268, 216), outline=color, width=3)
        else:
            draw.line((239, 175, 273, 209), fill=color, width=3)
            draw.line((239, 209, 273, 175), fill=color, width=3)
    elif name in ('gem', 'summit', 'wing', 'gator', 'flag'):
        silhouettes = {
            'gem': ((229, 183), (240, 169), (272, 169), (283, 183), (256, 216)),
            'summit': ((226, 212), (249, 171), (259, 192), (271, 174), (289, 212)),
            'wing': ((224, 174), (256, 185), (288, 174), (276, 191), (256, 214), (236, 191)),
            'gator': ((224, 207), (240, 181), (254, 176), (263, 185), (289, 191), (284, 200), (256, 198), (244, 207)),
            'flag': ((231, 168), (283, 168), (273, 182), (283, 198), (237, 198), (237, 218), (231, 218)),
        }
        draw.polygon(silhouettes[name], fill=color)
        if name == 'gem':
            draw.line((240, 171, 256, 212, 272, 171), fill=navy, width=3)
        if name == 'gator':
            draw.ellipse((246, 181, 251, 186), fill=navy)
    elif name in ('arch', 'column', 'bridge'):
        draw.rectangle((228, 209, 284, 214), fill=color)
        draw.rectangle((233, 177, 238, 209), fill=color)
        draw.rectangle((274, 177, 279, 209), fill=color)
        if name == 'arch':
            draw.arc((232, 164, 280, 203), 180, 360, fill=color, width=6)
        elif name == 'column':
            draw.polygon(((228, 176), (256, 163), (284, 176)), fill=color)
            draw.rectangle((253, 177, 259, 209), fill=color)
        else:
            draw.line((236, 179, 256, 204, 276, 179), fill=color, width=4)
    elif name in ('bell', 'trophy'):
        draw.rounded_rectangle((238, 168, 274, 205), radius=12, fill=color)
        if name == 'bell':
            draw.rectangle((231, 198, 281, 207), fill=color)
            draw.ellipse((251, 204, 261, 215), fill=color)
        else:
            draw.arc((226, 167, 245, 193), 80, 285, fill=color, width=4)
            draw.arc((267, 167, 286, 193), -105, 100, fill=color, width=4)
            draw.rectangle((252, 198, 260, 214), fill=color)
            draw.rectangle((239, 213, 273, 217), fill=color)
    elif name == 'music':
        draw.line((246, 207, 246, 171, 274, 164, 274, 201), fill=color, width=6)
        draw.ellipse((232, 201, 248, 215), fill=color)
        draw.ellipse((260, 195, 276, 209), fill=color)
    elif name == 'wave':
        draw.arc((226, 175, 270, 215), 180, 330, fill=color, width=7)
        draw.arc((255, 164, 288, 204), 135, 300, fill=color, width=6)
    elif name == 'palm':
        draw.line((255, 178, 250, 215), fill=color, width=6)
        for end in ((224, 183), (236, 165), (274, 165), (287, 183)):
            draw.line((255, 177, *end), fill=color, width=5)


def filter_badge(label, font, gold):
    """Draw the two roster filters within the footprint of their original marks."""
    art = Image.new('RGBA', (512, 512))
    ink, edge = '#101f34', '#f1f1de'
    draw = ImageDraw.Draw(art)
    if label == 'ALL TEAMS':
        for angle in (-34, 34):
            orbit = Image.new('RGBA', art.size)
            ring = ImageDraw.Draw(orbit)
            ring.ellipse((4, 160, 508, 352), outline=ink, width=24)
            ring.ellipse((8, 164, 504, 348), outline='#90aeb8', width=13)
            art.alpha_composite(orbit.rotate(angle, Image.Resampling.BICUBIC))
        for word, y, size in [('ALL', 188, 204), ('TEAMS', 334, 132)]:
            face = ImageFont.truetype(str(font), size)
            for stroke, color in [(12, ink), (5, edge)]:
                draw.text((256, y), word, font=face, anchor='mm', fill=gold,
                          stroke_width=stroke, stroke_fill=color)
    elif label == '1A':
        flag = [(9, 90), (150, 107), (247, 104), (350, 133), (500, 150),
                (385, 203), (295, 285), (202, 332), (113, 349), (69, 417),
                (32, 421), (45, 297), (28, 214), (40, 167)]
        draw.polygon(flag, fill=ink)
        draw.line(flag + flag[:1], fill=edge, width=9, joint='curve')
        draw.polygon([(58, 108), (80, 155), (79, 318), (51, 391), (57, 298),
                      (43, 206), (57, 164)], fill=gold)
        draw.ellipse((53, 155, 346, 313), fill=gold, outline=edge, width=4)
        draw.arc((68, 167, 333, 306), 207, 317, fill=ink, width=8)
        face = ImageFont.truetype(str(font), 96)
        draw.text((198, 241), label, font=face, anchor='mm', fill=ink)
    else:
        raise ValueError(f'Unknown roster filter {label}')
    return art


def badge(row, font):
    if row['kind'] == 'team_filter':
        return filter_badge(row['headline'], font, '#' + row['accent'])
    art = Image.new('RGBA', (512, 512))
    draw = ImageDraw.Draw(art)
    accent = '#' + row['accent']
    trim = '#f7f6ef'
    navy = '#111e31'
    kind = row['kind']
    if kind == 'bowl':
        icon = BOWL_ICONS[row['headline']]
        if icon in ('cotton', 'rose', 'orange', 'wave', 'palm', 'globe'):
            outline = [(14, 202), (70, 147), (194, 147), (256, 126), (318, 147),
                       (442, 147), (498, 202), (481, 328), (402, 372), (110, 372), (31, 328)]
        elif icon in ('bridge', 'column', 'bell', 'star', 'flag', 'wing', 'trophy'):
            outline = [(14, 167), (56, 140), (201, 140), (256, 122), (311, 140),
                       (456, 140), (498, 167), (476, 342), (256, 389), (36, 342)]
        else:
            outline = [(14, 163), (52, 132), (460, 132), (498, 163),
                       (484, 343), (438, 380), (74, 380), (28, 343)]
    elif kind == 'championship':
        outline = [(12, 176), (53, 137), (459, 137), (500, 176),
                   (478, 333), (256, 405), (34, 333)]
    else:
        outline = [(17, 154), (470, 154), (500, 188), (474, 359),
                   (44, 359), (12, 322)]
    draw.polygon(outline, fill=navy)
    draw.line(outline + outline[:1], fill=accent, width=8, joint='curve')
    draw.line((92, 198, 208, 198), fill=accent, width=5)
    draw.line((304, 198, 420, 198), fill=accent, width=5)
    if kind == 'bowl':
        bowl_icon(draw, icon, accent, navy)
    else:
        draw.ellipse((225, 181, 287, 215), fill=accent)
        draw.line((240, 198, 272, 198), fill=navy, width=3)
        for x in (248, 256, 264):
            draw.line((x, 192, x, 204), fill=navy, width=3)
    centered(draw, row['headline'], 254, 426, 88, font, trim)
    centered(draw, row['subhead'], 322, 370, 49, font, accent)
    return art



# 2026 schedule order (BIDX) mapped to the independent UIS_TMLO index.
# Use the retired International slot for the four campus games.
SEASON_EVENTS = (
    (367, '68 VENTURES', 'BOWL', 'bridge', '77e1db'),
    (364, 'LAS VEGAS', 'BOWL', 'spark', 'ffcb5b'),
    (371, 'ARMED FORCES', 'BOWL', 'star', 'ffbb62'),
    (353, 'ARIZONA', 'BOWL', 'sun', 'ff9e68'),
    (368, 'PINSTRIPE', 'BOWL', 'column', 'a4cdf9'),
    (357, 'TEXAS', 'BOWL', 'star', 'ff9975'),
    (361, 'FAMOUS IDAHO', 'POTATO BOWL', 'summit', '9ddaff'),
    (363, 'CACTUS', 'BOWL', 'cactus', '72e1ad'),
    (366, 'POP-TARTS', 'BOWL', 'spark', 'ff9cda'),
    (369, 'MUSIC CITY', 'BOWL', 'music', '80d8fb'),
    (365, 'LIBERTY', 'BOWL', 'bell', '93beff'),
    (379, 'SUN', 'BOWL', 'sun', 'ffcc42'),
    (374, 'PEACH', 'BOWL', 'peach', 'ff9668'),
    (360, 'HOLIDAY', 'BOWL', 'palm', '78e5dc'),
    (352, 'ALAMO', 'BOWL', 'arch', 'ffd780'),
    (377, 'POINSETTIA', 'BOWL', 'rose', 'ff828c'),
    (362, 'INDEPENDENCE', 'BOWL', 'star', 'ff9383'),
    (355, 'COTTON', 'BOWL', 'cotton', '86d4ff'),
    (373, 'RELIAQUEST', 'BOWL', 'shield', '5ce2e7'),
    (358, 'GATOR', 'BOWL', 'gator', '7ee5b4'),
    (354, 'CITRUS', 'BOWL', 'orange', 'ffd447'),
    (383, 'BIRMINGHAM', 'BOWL', 'arch', 'ff905f'),
    (384, 'NEW MEXICO', 'BOWL', 'sun', 'ffac62'),
    (386, 'GASPARILLA', 'BOWL', 'flag', '62dce9'),
    (387, 'MILITARY', 'BOWL', 'wing', 'ffd478'),
    (376, 'ROSE', 'BOWL', 'rose', 'ff7684'),
    (356, 'FIESTA', 'BOWL', 'sun', 'ffb35e'),
    (378, 'SUGAR', 'BOWL', 'gem', '8ac8ff'),
    (372, 'ORANGE', 'BOWL', 'orange', 'ffa648'),
    (370, 'NEW ORLEANS', 'BOWL', 'music', 'c3a1ff'),
    (359, "HAWAI'I", 'BOWL', 'wave', '65e0df'),
    (380, "DUKE'S MAYO", 'BOWL', 'column', 'ffd76f'),
    (382, 'NATIONAL', 'CHAMPIONSHIP', 'trophy', 'efc36d'),
)
SEASON_BADGES = {slot: fields for slot, *fields in SEASON_EVENTS}
SEASON_BADGES[385] = ('PLAYOFF', 'FIRST ROUND', 'trophy', 'efc36d')
SEASON_BADGES[329] = ('AMERICAN', 'FOOTBALL', 'star', '86c5ff')


def season_badge(slot):
    """Draw an original two-line crest that stays legible in the invitation strip."""
    title, subtitle, icon, color = SEASON_BADGES[slot]
    font = ROOT / 'assets/hd/fonts/barlowcondensed/BarlowCondensed-BoldItalic.ttf'
    art = Image.new('RGBA', (512, 512))
    draw = ImageDraw.Draw(art)
    ink, edge, white = '#0b1a30', '#' + color, '#fffdf6'
    outer = [(16, 160), (193, 133), (256, 91), (319, 133), (496, 160),
             (482, 324), (416, 374), (256, 420), (96, 374), (30, 324)]
    draw.polygon(outer, fill=ink)
    draw.line(outer + outer[:1], fill=edge, width=11, joint='curve')
    if subtitle == 'BOWL':
        draw.line((65, 333, 131, 333), fill=edge, width=12)
        draw.line((381, 333, 447, 333), fill=edge, width=12)
    draw.line((55, 181, 201, 160), fill=edge, width=7)
    draw.line((311, 160, 457, 181), fill=edge, width=7)
    # Draw the emblem in the same coordinate system as the historic badges.
    symbol = Image.new('RGBA', (320, 240))
    bowl_icon(ImageDraw.Draw(symbol), icon, edge, ink)
    emblem = symbol.crop((206, 150, 306, 234)).resize((122, 102), Image.Resampling.LANCZOS)
    art.alpha_composite(emblem, (195, 106))
    centered(draw, title, 230, 413, 122, font, white)
    centered(draw, subtitle, 327, 351, 102, font, edge)
    return art


def build(font, output):
    output.mkdir(parents=True, exist_ok=True)
    for path in INVENTORIES:
        with path.open(newline='') as inventory:
            for row in csv.DictReader(inventory):
                if not row['library']:
                    badge(row, font).save(output / (row['slot'] + '.png'), optimize=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('font', type=Path, help='Path to Barlow Condensed Bold Italic')
    parser.add_argument('output', type=Path, nargs='?', default=OUTPUT)
    build(**vars(parser.parse_args()))
