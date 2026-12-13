"""2026 jersey and field treatments for featured schools in the US roster."""
import csv
import hashlib
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

from export_ncaa_uniform_hd import CSM1, decode_indices, read_uniform_record
from match_ncaa_asset_captures import archive
from ncaa_conferences import SCHOOLS
from ncaa_sideline import FEATURED_LEGS, featured_leg_style

ROOT = Path(__file__).resolve().parents[1]


def outlined(path, size, border, trim):
    if isinstance(path, Image.Image):
        mark = path.convert('RGBA')
    else:
        with Image.open(path) as source:
            mark = source.convert('RGBA')
    mark = mark.crop(mark.getchannel('A').getbbox())
    mark = ImageOps.contain(mark, (size[0]-2*border, size[1]-2*border), Image.Resampling.LANCZOS)
    mark = ImageOps.expand(mark, border, (0, 0, 0, 0))
    paint = Image.new('RGBA', mark.size, '#' + trim)
    paint.putalpha(mark.getchannel('A').filter(ImageFilter.MaxFilter(2*border+1)))
    paint.alpha_composite(mark)
    return paint


def midfield(path, code):
    # Fit the entire mark, including a painted edge, to the existing quad.
    mark = outlined(path, (488, 488), 7, SCHOOLS[code][1])
    canvas = Image.new('RGBA', (512, 512))
    canvas.paste(mark, ((512-mark.width)//2, (512-mark.height)//2))
    return canvas


def resize_material(image, size):
    # GS alpha is an independent material channel. A transparent texel
    # still contributes its RGB when the game disables texture alpha.
    color = image.convert('RGB').resize(size, Image.Resampling.LANCZOS)
    color.putalpha(image.getchannel('A').resize(size, Image.Resampling.BILINEAR))
    return color


PANTS = FEATURED_LEGS | {'PENNST', 'MIAMFL', 'FLORST', 'GATECH', 'NCAROL', 'TENNES',
         'CLEMSO', 'GEORGA', 'LSUXXX', 'OLEMIS', 'OREGON', 'USFXXX'}
FONT = ROOT / 'assets/hd/fonts/barlowcondensed/BarlowCondensed-BoldItalic.ttf'


def applique(image, mark, center, size, trim):
    badge = outlined(mark, size, 1, trim)
    image.alpha_composite(badge, (center[0]-badge.width//2, center[1]-badge.height//2))


def wordmark(image, text, color, width):
    font = ImageFont.truetype(str(FONT), 44)
    ink = Image.new('RGBA', (360, 64))
    ImageDraw.Draw(ink).text((4, 0), text, font=font, fill='#'+color)
    ink = ink.crop(ink.getbbox()).resize((width, 19), Image.Resampling.LANCZOS)
    image.alpha_composite(ink, (288-width//2, 334))


def diamonds(draw, x, top, bottom, width):
    draw.rectangle((x, top, x+width, bottom), '#13294b')
    draw.rectangle((x+2, top, x+width-2, bottom), '#7bafd4')
    for y in range(top, bottom-width+1, width):
        mid = x+width//2
        draw.polygon([(mid,y),(x+3,y+width//2),(mid,y+width),(x+width-3,y+width//2)], '#f6f8fc')


def bulls_helmet(source):
    # Both jerseys reference this same gold shell. Retain its UV distortion
    # and opposite decal orientations while replacing the old charcoal ink.
    color = source.convert('RGB')
    # Reduce the yellow cast on the metallic shell without filling the
    # white hardware, highlights or charcoal decal masks.
    r, _, b = color.split()
    warmth = ImageChops.subtract(r, b).point(lambda v: min(255, max(0, (v-15)*4)))
    champagne = ImageOps.colorize(color.convert('L'), '#3b3424', '#fffbed', '#d8c99e', midpoint=193)
    color.paste(champagne, mask=warmth)
    for x in (43, 165):
        box = (x, 40, x+51, 97)
        decal = color.crop(box)
        mask = decal.getchannel('R').point(lambda r: min(255, max(0, (154-r)*4)))
        color.paste('#006747', box, mask)
    color.putalpha(source.getchannel('A').point(lambda a: min(255, 2*a)))
    return resize_material(color, (512, 256))


def bulls_jersey(blank, original, home, mark):
    # The plain cut has no supplier ink, chest script or black side panel.
    # Tint the folds before laying the small embroidery over the material.
    shirt = blank.resize((512, 512), Image.Resampling.LANCZOS)
    if home:
        cloth = shirt.getchannel('R')
        shirt = ImageOps.colorize(cloth, '#061b12', '#387757', '#075039', midpoint=205)
        gold = ImageOps.colorize(cloth, '#5f5338', '#f1e4c2', '#cfc493', midpoint=205)
        # A gold V around the neck opening, with uninterrupted green shoulders.
        collar = Image.new('L', shirt.size)
        ImageDraw.Draw(collar).polygon([(207,244), (225,218), (288,207), (351,218),
                                       (369,244), (359,287), (288,338), (217,287)], 255)
        shirt.paste(gold, mask=collar.filter(ImageFilter.GaussianBlur(1)))
    neckline = Image.new('L', shirt.size)
    ImageDraw.Draw(neckline).polygon([(222,244), (235,225), (288,215), (339,225),
                                    (353,249), (344,278), (288,315), (232,278)], 255)
    shirt.paste(original.convert("RGB").resize(shirt.size, Image.Resampling.LANCZOS), mask=neckline)
    shirt = shirt.convert('RGBA')
    draw = ImageDraw.Draw(shirt)
    if home:
        draw.rectangle((5, 194, 11, 322), '#cfc493')
    # The number layer occupies the center of the chest. Keep both
    # marks above it and leave the road sleeves plain white.
    applique(shirt, mark, (288, 321), (18, 14), 'cfc493' if home else 'ffffff')
    font = ImageFont.truetype(str(FONT), 26)
    draw.text((204, 337), 'A', anchor='mm', font=font, fill='#f5f2db' if home else '#192723')
    for i in range(3):
        x, y = 364 + 7*i, 342 - 5*i
        draw.polygon([(x,y), (x+4,y-2), (x+9,346), (x+4,346)], '#cfc493' if home else '#101614')
    return shirt


def seminoles_helmet(source):
    # Keep the two original spear orientations, ear holes and rear padding.
    rgb = source.convert('RGB')
    r, g, b = rgb.split()
    metal = ImageChops.subtract(g, b).point(lambda x: min(255, max(0, (x-6)*9)))
    gold = ImageOps.colorize(rgb.convert('L'), '#332719', '#fff6d9', '#cfb670', midpoint=169)
    rgb.paste(gold, mask=metal)
    paint = rgb.resize((512, 256), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(paint)
    for x, sign in ((128, 1), (385, -1)):
        # Split the point into a bright face and a garnet edge on each side.
        def path(points):
            return [(x+sign*dx, y) for dx, y in points]
        draw.polygon(path([(0,46),(-15,108),(-7,105),(0,115),(7,105),(15,108)]), '#681a32')
        draw.polygon(path([(0,53),(-11,101),(-5,98),(0,108),(5,98),(11,101)]), '#fff6e6')
        draw.polygon(path([(0,60),(0,104),(7,95)]), '#92213e')
        for y in (112, 117, 122):
            draw.line(path([(-6,y),(6,y+1)]), '#faf0d3', 2)
    paint.putalpha(source.getchannel('A').point(lambda a: min(255, a*2)).resize(
        paint.size, Image.Resampling.BILINEAR))
    return paint


def seminoles_jersey(blank, original, home, mark):
    # The old side insert lives on a separate seam. Use the unstriped
    # disc cut for both shirts, preserving the school's neck opening.
    cloth = blank.resize((512, 512), Image.Resampling.LANCZOS)
    if home:
        cloth = ImageOps.colorize(cloth.getchannel('R'), '#230912', '#b24762',
                                  '#801e3c', midpoint=205)
    garnet, ivory, gold = '#501528', '#fffaf0', '#dcc596'
    draw = ImageDraw.Draw(cloth)
    draw.polygon([(206,239),(225,211),(288,201),(351,211),(370,239),
                  (362,282),(288,344),(214,282)], garnet)
    for direction in (-1, 1):
        x = 288 + direction*70
        draw.line([(x,222),(x+direction*5,260),(x-direction*3,282),(288,337)], gold, 2)
        for y in range(226, 281, 6):
            draw.line([(x-3,y),(x+5,y+2)], ivory, 2)
    neck = Image.new('L', cloth.size)
    ImageDraw.Draw(neck).polygon([(224,244),(235,225),(288,215),(339,225),
                                (352,249),(342,278),(288,314),(234,278)], 255)
    cloth.paste(original.convert('RGB').resize(cloth.size, Image.Resampling.LANCZOS), mask=neck)
    shirt = cloth.convert('RGBA')
    draw = ImageDraw.Draw(shirt)
    draw.rectangle((1,194,14,322), garnet)
    for y in range(194, 318, 6):
        draw.line([(3,y),(11,y+3)], gold, 2)
    applique(shirt, mark, (288,325), (24,23), 'ffffff')
    # The camera mirrors the single sleeve. Keep the two shoulder patches
    # on the unmirrored upper chest, above the separate number layer.
    draw.polygon([(164,275),(184,270),(205,275),(203,305),(184,318),(165,305)],
                 garnet, outline=ivory, width=2)
    draw.text((184,288), 'SEMINOLE', fill=ivory, anchor='mm', font=ImageFont.truetype(str(FONT), 9))
    for x in (180,184,188):
        draw.line([(x,296),(x,307)], gold, 2)
    draw.ellipse((180,326,226,349), ivory, outline=garnet, width=2)
    draw.text((203,336), 'ACC', anchor='mm', fill=garnet, font=ImageFont.truetype(str(FONT), 19))
    draw.polygon([(355,331),(354,340),(360,344),(394,329),(361,337)], gold if home else garnet)
    if home:
        draw.text((396,287), 'kin.', anchor='mm', fill=ivory, font=ImageFont.truetype(str(FONT), 25))
        draw.text((396,301), 'insurance', anchor='mm', fill=ivory, font=ImageFont.truetype(str(FONT), 10))
    return shirt


def three_bars(draw, x, y, color):
    for i in range(3):
        left, top = x + 7*i, y - 5*i
        draw.polygon([(left,top), (left+4,top-2), (left+9,y+4), (left+4,y+4)], color)


def plain_shoulder_jersey(blank, original, code, home, mark):
    # Miami and Penn State both use a plain shoulder cap on the updated cut.
    miami = code == 'MIAMFL'
    navy, green, orange = '#041e42', '#005030', '#ed4923'
    shirt = blank.resize((512,512), Image.Resampling.LANCZOS)
    if home:
        middle, high = (orange, '#ff9876') if miami else (navy, '#254775')
        shirt = ImageOps.colorize(shirt.getchannel('R'), '#080d16', high, middle, midpoint=205)
    draw = ImageDraw.Draw(shirt)
    # A continuous collar instead of the old double shoulder hoops.
    draw.polygon([(211,237),(230,217),(288,207),(346,217),(365,237),
                  (356,281),(288,337),(220,281)], green if miami else navy if home else '#f4f5f7')
    mask = Image.new('L', shirt.size)
    ImageDraw.Draw(mask).polygon([(224,244),(235,225),(288,215),(339,225),
                                (352,249),(342,278),(288,310),(234,278)], 255)
    shirt.paste(original.convert('RGB').resize(shirt.size, Image.Resampling.LANCZOS), mask=mask)
    if miami:
        for side in (-1, 1):
            seam = [(288+side*x,y) for x,y in [(0,338),(75,321),(127,296),(139,225),(151,188)]]
            draw.line(seam, '#782b17', 5, joint='curve')
            draw.line(seam, '#fff5dc' if home else orange, 2, joint='curve')
        # Mirrored sleeve and underarm strip use separate UV islands.
        outer, center = (green, orange) if home else (orange, green)
        for dx, width, color in [(0,12,outer),(12,3,'white'),(15,7,center),(22,3,'white'),(25,12,outer)]:
            draw.rectangle((411+dx,0,410+dx+width,511), color)
        draw.rectangle((6,195,20,322), green)
        draw.rectangle((21,195,24,322), '#ffffff' if home else orange)
        draw.ellipse((180,326,224,348), '#fffafa', outline=green, width=1)
        draw.text((202,336), 'ACC', anchor='mm', font=ImageFont.truetype(str(FONT),18), fill=green)
        three_bars(draw, 356, 341, '#ffffff' if home else orange)
        if home:
            draw.text((390,316), '20', anchor='mm', font=ImageFont.truetype(str(FONT),17), fill='white')
    else:
        ink = '#ffffff' if home else navy
        three_bars(draw, 356, 339, ink)
        draw.text((202,337), 'B1G', anchor='mm', font=ImageFont.truetype(str(FONT),23), fill=ink)
    result = shirt.convert('RGBA')
    applique(result, mark, (288,321), (32,21) if miami else (32,25), 'ffffff' if home else '041e42')
    return result


def penn_state_alternate(image, pants_panel):
    # Apply the stripe or cuff before generating the three smaller levels.
    alt = image.copy()
    draw = ImageDraw.Draw(alt)
    if pants_panel:
        draw.rectangle((150,43,166,251), '#041e42')
    else:
        draw.rectangle((2,194,9,322), '#fafafa')
    alt.putalpha(image.getchannel('A'))
    return alt


def texas_letters(result, ink):
    # Five block letters with slab serifs, fitted between the badge and numbers.
    draw = ImageDraw.Draw(result)
    strokes = [
        [(0,8,0,0,16,0,16,8), (8,0,8,24), (2,24,14,24)],
        [(16,7,16,0,0,0), (4,0,4,24), (4,12,13,12), (0,24,16,24,16,17)],
        [(0,0,7,0), (9,0,16,0), (2,0,14,24), (14,0,2,24), (0,24,7,24), (9,24,16,24)],
        [(3,0,12,0,16,24), (6,0,1,24), (3,15,14,15), (-2,24,5,24), (12,24,19,24)],
        [(16,7,16,0,2,0,0,2,0,10,2,12,14,12,16,14,16,22,14,24,0,24,0,17)],
    ]
    for i, letter in enumerate(strokes):
        for path in letter:
            points = [(230+25*i+x,333+y) for x,y in zip(path[::2],path[1::2])]
            draw.line(points, '#'+ink, 5, joint='curve')


def trim_jersey(result, code, home, mark):
    # Coordinates are in the doubled atlas. The game mirrors a single
    # sleeve (x=0..78) and lays the chest out around x=288.
    draw = ImageDraw.Draw(result)
    primary, trim = SCHOOLS[code]
    if code == 'TEXASX':
        ink = trim if home else primary
        for x in (5, 19):
            draw.rectangle((x,195,x+8,321), '#'+ink)
        texas_letters(result, ink)
    elif code == 'LSUXXX':
        # The disc pairs the white jersey with the home number palette.
        draw.rectangle((3,195,13,321), '#'+(primary if home else trim))
        if not home:
            box = (257,327,321,351)
            logo = result.crop(box).getchannel('R').point(lambda r: min(255,max(0,(r-90)*3)))
            result.paste('#'+trim, box, logo)
    elif code == 'GATECH':
        colors = ('003057' if home else 'ffffff', 'b3a369', '003057' if home else 'ffffff')
        wordmark(result, 'GEORGIA TECH', '003057' if home else 'ffffff', 111)
        for direction in (-1, 1):
            for i, color in enumerate(colors):
                offset = 109 + i*12
                path = [(288+direction*(offset+dx),y) for dx,y in
                        [(0,158),(5,183),(6,216),(3,250),(-5,284),(-17,315),(-25,327)]]
                draw.line(path, '#'+color, 14 if i == 1 else 8, joint='curve')
    elif code == 'NCAROL':
        diamonds(draw, 1, 198, 318, 24)
        wordmark(result, 'CAROLINA', 'ffffff' if home else primary, 90)
    elif code == 'OREGON' and home:
        # Retain the disc's mirrored feather silhouettes.
        wing = result.crop((90,184,194,323))
        mask = wing.getchannel('R').point(lambda v: max(0, min(255, (v-43)*8)))
        result.paste('#'+trim, (90,184,194,323), mask)
    elif code == 'TENNES':
        draw.ellipse((274,298,302,326), '#ff8200' if home else '#ffffff',
                     outline='#ffffff' if home else '#ff8200', width=2)
        ink = '#ffffff' if home else '#ff8200'
        draw.rectangle((280,305,296,309), ink)
        draw.rectangle((286,309,290,319), ink)
    if code in ('CLEMSO', 'GEORGA', 'WASHIN', 'MICHIG', 'NEBRAS'):
        applique(result, mark, (288,310), (25,21), trim if home else primary)


def featured_legs(source, blank, code, mark, home):
    fabric, stripes, widths = featured_leg_style(code, home)
    # Reuse the neutral cut for consistent pockets, seams and pad shading.
    # Remove the old supplier stamp and retain the source's belt hardware.
    cloth = blank.convert('L')
    cloth.paste(cloth.crop((20, 63, 59, 81)), (20, 37))
    def tint(color):
        rgb = bytes.fromhex(color)
        # Keep cool shadows in the white fabric and enough headroom for
        # highlights on dark cloth. Map the lit midpoint to the team dye.
        shadow = tuple(int(c*.12) for c in rgb)
        light = tuple(round(c+(255-c)*.31) for c in rgb)
        return ImageOps.colorize(cloth, shadow, light, tuple(rgb), midpoint=218)
    result = tint(fabric)
    # Keep the original buckle and dye the fabric loops with the pants.
    result.paste(source.convert('RGB').crop((62, 6, 87, 27)), (62, 6))
    x = 159 - sum(widths)//2
    for color, width in zip(stripes, widths):
        if color:
            box = (x, 41, x+width, 211 if code == 'NEBRAS' else 251)
            result.paste(tint(color).crop(box), box)
        x += width
    result = result.convert('RGBA')
    if code in ('MICHIG', 'NOTDAM', 'WASHIN', 'NEBRAS', 'OKLAHO'):
        # The menu's maize M disappears on maize cloth. Reverse it for
        # both uniforms, and use light marks on scarlet and purple.
        ink = {'MICHIG': '00274c'}
        if not home:
            ink.update(WASHIN='b7a57a', NEBRAS='ffffff')
        if code in ink:
            if isinstance(mark, Image.Image):
                alpha = mark.convert('RGBA').getchannel('A')
            else:
                with Image.open(mark) as original:
                    alpha = original.convert('RGBA').getchannel('A')
            mark = Image.new('RGBA', alpha.size, '#'+ink[code])
            mark.putalpha(alpha)
        edge = 'ac1024' if not home and code == 'NEBRAS' else 'ffffff'
        applique(result, mark, (110, 55), (29, 23), edge)
    result.putalpha(source.getchannel('A').point(lambda a: min(255, 2*a)))
    return result


def pants(source, blank, code, mark, home):
    if code in FEATURED_LEGS:
        return featured_legs(source, blank, code, mark, home)
    # The original hip/thigh UVs already contain the seams and kneepads.
    # Use the plain white cut underneath obsolete curved piping.
    base = source.convert('RGB')
    if code in ('GATECH', 'NCAROL'):
        base = blank.convert('RGB')
        if code == 'GATECH':
            base = ImageOps.colorize(base.convert('L'), '#241e13', '#cebd80', '#8b794b')
            base.paste(base.crop((20, 63, 57, 80)), (20, 38))
    if code == 'TENNES':
        # Replace the two mustard stripes without flattening their shadows.
        base.paste(blank.convert('RGB').crop((144,38,174,254)), (144,38))
    result = base.convert('RGBA')
    draw = ImageDraw.Draw(result)
    if code in ('MIAMFL', 'PENNST'):
        folds = blank.convert('L')
        folds.paste(folds.crop((20,63,59,81)), (20,37))
        if code == 'MIAMFL' and not home:
            result = ImageOps.colorize(folds, '#011e14', '#12664b', '#005030', midpoint=216).convert('RGBA')
        else:
            result = ImageOps.colorize(folds, '#161c26', '#ffffff').convert('RGBA')
        draw = ImageDraw.Draw(result)
        if code == 'MIAMFL':
            outer = '#005030' if home else '#ed4923'
            draw.rectangle((144,43,173,251), outer)
            draw.rectangle((153,43,164,251), 'white')
            draw.rectangle((156,43,161,251), '#ed4923' if home else '#005030')
            three_bars(draw, 22, 52, '#ed4923' if home else '#ffffff')
        else:
            three_bars(draw, 22, 52, '#041e42')
    elif code == 'USFXXX':
        if home:
            # Dye the original USF fabric so its pads and folds survive.
            result = ImageOps.colorize(source.convert('L'), '#03170f', '#568064', '#075039',
                                       midpoint=35).convert('RGBA')
        else:
            # Use a clean white thigh panel as a luminance map. Remove
            # its old supplier ink before dyeing the cloth dark green.
            folds = blank.convert('L')
            folds.paste(folds.crop((20, 63, 59, 81)), (20, 37))
            result = ImageOps.colorize(folds, '#03170f', '#126047', '#075039',
                                       midpoint=216).convert('RGBA')
            draw = ImageDraw.Draw(result)
            for i in range(3):
                x, y = 22 + 7*i, 53 - 4*i
                draw.polygon([(x,y), (x+4,y-2), (x+8,57), (x+3,57)], '#f2f2e7')
            badge = outlined(mark, (28, 23), 1, 'cfc493')
            thread = Image.new('RGBA', badge.size, '#f5f4e7')
            thread.putalpha(badge.getchannel('A'))
            result.alpha_composite(thread, (111-thread.width//2, 53-thread.height//2))
    elif code == 'NCAROL':
        diamonds(draw, 147, 48, 248, 20)
        applique(result, mark, (108,55), (32,30), '13294b')
    elif code == 'GATECH':
        draw.polygon([(144,48),(175,48),(161,249),(151,249)], '#003057')
        draw.polygon([(148,48),(171,48),(158,249),(154,249)], '#fafafa')
        applique(result, mark, (106,55), (34,28), 'ffffff')
    elif code == 'FLORST':
        # Both FSU slots share the same HIPTHIGH source at every level.
        result = ImageOps.colorize(source.convert('L'), '#230912', '#ad4663', '#721933',
                                   midpoint=165).convert('RGBA')
        applique(result, mark, (152,85), (34,34), 'ffffff')
        ImageDraw.Draw(result).polygon([(20,51),(19,57),(24,59),(46,49),(24,55)], '#fffaf0')
    elif code == 'OREGON':
        # Repeated angular wing bars on the outer thigh. The leg mesh
        # mirrors the texture, so each side sweeps toward the same seam.
        for i in range(8):
            y = 78 + i*16
            end = 193 - i*4
            draw.polygon([(143,y), (end,y-22+i*2), (end-4,y-12+i*2), (143,y+9)],
                         '#fee123' if i < 2 else '#b9ca43')
    else:
        stripes = {
            'TENNES': ('ff8200', None, 'ff8200'),
            'GEORGA': ('ba0c2f', 'ffffff', '101213'),
            'CLEMSO': ('522d80', 'ffffff', '522d80') if home
                      else ('f56600', 'ffffff', 'f56600'),
            'LSUXXX': ('461d7c', 'ffffff', '461d7c'),
            'OLEMIS': ('14213d', 'ce1126', '14213d'),
        }
        if code == 'GEORGA':
            applique(result, mark, (111,61), (31,22), 'ffffff')
        if code == 'CLEMSO':
            paw = outlined(mark, (29,29), 1, 'ffffff')
            if home:
                white = Image.new('RGBA', paw.size, 'white')
                white.putalpha(paw.getchannel('A'))
                paw = white
            result.alpha_composite(paw, (110-paw.width//2,61-paw.height//2))
        colors = stripes[code]
        for i, color in enumerate(colors):
            if not color:
                continue
            x = 147 + i*8
            box = (x, 40, x+8, 252)
            shadow = blank.crop(box).convert('L').point(lambda v: min(255, 45+v))
            stripe = ImageChops.multiply(Image.new('RGB', shadow.size, '#'+color), shadow.convert('RGB'))
            result.paste(stripe, box)
    result.putalpha(source.getchannel('A').point(lambda a: min(255, 2*a)))
    return result


def jersey(rgba, code, home, patch, mark, blanks):
    primary, trim = SCHOOLS[code]
    image = Image.frombytes('RGBA', (256, 256), rgba)
    coverage = image.getchannel('A').point(lambda a: min(255, 2*a))
    if code in ('MIAMFL', 'PENNST'):
        result = plain_shoulder_jersey(blanks[not home], image, code, home, mark)
        result.putalpha(coverage.resize(result.size, Image.Resampling.BILINEAR))
        return result
    if code in ('USFXXX', 'FLORST'):
        render = bulls_jersey if code == 'USFXXX' else seminoles_jersey
        result = render(blanks[not home], image, home, mark)
        result.putalpha(coverage.resize(result.size, Image.Resampling.BILINEAR))
        return result
    fabric = image.convert('RGB')
    if code == 'TEXASX':
        # Sample adjacent cloth to remove the narrow lettering and old cuffs.
        fabric.paste(fabric.crop((117,181,173,199)), (117,164))
        fabric.paste(fabric.crop((12,96,26,162)), (0,96))
    if code == 'LSUXXX':
        def louisiana(rgb):
            r,g,b = rgb
            if b > r+12 and b > g+12 and (not home or b > g+34):
                return tuple(min(255,round(c*b/83)) for c in bytes.fromhex(primary))
            if r > b+50 and g > b+30:
                return tuple(min(255,round(c*r/213)) for c in bytes.fromhex(trim))
            return rgb
        palette = {rgb:louisiana(rgb) for rgb in set(fabric.getdata())}
        fabric.putdata([palette[p] for p in fabric.getdata()])
    if home and code not in ('LSUXXX', 'GATECH'):
        # Keep the original weave, creases, white stripes and collar hardware.
        # Recolor only pixels in the primary hue, at their existing value.
        color = bytes.fromhex(primary)
        base = max(color)
        lut = {}
        for rgb in set(fabric.getdata()):
            r, g, b = rgb
            blue = code in ('MICHIG', 'NOTDAM', 'OLEMIS', 'WASHIN', 'NCAROL')
            strength = b - max(r, g) if blue else r - max(g, b)
            if code == 'OREGON':
                strength = g - max(r, b)
            weight = min(0.65, max(0, strength-4)/30)
            target = [min(255, c*max(rgb)/base) for c in color]
            if code == 'TENNES' and r > b+40:
                weight = 1
                target = [min(255, r*1.16), r*.59, b*.55]
            lut[rgb] = tuple(round(v + (t-v)*weight) for v,t in zip(rgb,target))
        fabric.putdata([lut[p] for p in fabric.getdata()])
    # The plain cut shares the same seams and number UVs. Keep the
    # school's neck opening and the original per-pixel material channel.
    if code == 'GATECH' or (not home and code in ('MICHIG','WASHIN')):
        white = (home if code == 'GATECH' else not home)
        clean = blanks[white].copy()
        if not white:
            clean = ImageOps.colorize(clean.getchannel('R'), '#090a0b', '#406589',
                                      '#003057', midpoint=205)
        # Clip to the neckline. A rectangular transfer brings back the
        # old shoulder piping on the old road cut.
        mask = Image.new('L', fabric.size)
        ImageDraw.Draw(mask).polygon([(112,123), (116,114), (130,110), (144,109),
                                     (161,111), (173,117), (176,128), (172,138),
                                     (159,150), (144,156), (131,151), (116,138)], 255)
        clean.paste(fabric, mask=mask.filter(ImageFilter.GaussianBlur(.7)))
        fabric = clean
    if code in ('MICHIG', 'NEBRAS'):
        fabric.paste(fabric.crop((120, 162, 135, 175)), (137, 162))
    if code == 'NEBRAS':
        fabric.paste(fabric.crop((120, 174, 135, 184)), (137, 174))
    if code == 'CLEMSO':
        fabric.paste(fabric.crop((116, 175, 134, 188)), (116, 160))
    result = fabric.resize((512, 512), Image.Resampling.LANCZOS).convert('RGBA')
    trim_jersey(result, code, home, mark)
    chest = 219 if code == 'OLEMIS' else 202
    if code == 'OREGON':
        chest = 191
    if code == 'LSUXXX':
        applique(result, patch, (288,312), (25,24), primary if home else trim)
    else:
        applique(result, patch, (chest, 346), (34, 26), trim if home else primary)
    result.putalpha(coverage.resize(result.size, Image.Resampling.BILINEAR))
    return result


def torso_levels(entry, raw):
    data, names, descriptors, palettes, ranges = read_uniform_record(entry, raw)
    count, levels, first, palette = ranges[names.index('TORSOSLEEVE')]
    if not count or levels != 4 or len(palettes[palette]) != 1024:
        raise ValueError('Unsupported jersey palette or mip chain')
    for level in range(levels):
        descriptor = descriptors[first + level]
        side = 256 >> level
        if descriptor[:3] != (side, side, 1):
            raise ValueError('Unexpected torso dimensions')
        indices = decode_indices(data, descriptor).translate(CSM1)
        plane = Image.frombytes('P', (side, side), indices)
        plane.putpalette(palettes[palette], 'RGBA')
        yield plane.convert('RGBA').tobytes()


def jerseys(disc, roster, affiliations, menu, arts):
    teams = {row['team']: row['mesh_code'] for row in roster}
    _, span, records = archive(disc, 'DATA/UNIFORM.DAT')
    covered = set()
    with (ROOT / 'docs/hd/fbs-uniform-index.csv').open(newline='') as stream:
        rows = list(csv.DictReader(stream))
        blanks = {}
        for row in rows:
            if teams[row['team']] == 'TENNES' and row['variant'] in ('Home', 'Away'):
                entry = records[int(row['slot'])]
                raw = span.read(entry['offset'], entry['bytes'])
                plane = next(torso_levels(entry, raw))
                blanks[row['variant'] == 'Away'] = Image.frombytes('RGBA', (256,256), plane).convert('RGB')
        for row in rows:
            code, variant = teams[row['team']], row['variant']
            if code not in SCHOOLS or variant not in ('Home', 'Away'):
                continue
            slot = int(row['slot'])
            entry = records[slot]
            raw = span.read(entry['offset'], entry['bytes'])
            if hashlib.sha256(raw).hexdigest() != row['sha256']:
                raise ValueError(f'Uniform slot {slot} differs from the audited disc')
            planes = list(torso_levels(entry, raw))
            if (code, variant) in covered:
                raise ValueError(f'Duplicate jersey for {code} {variant}')
            covered.add((code, variant))
            league = affiliations[code]
            # USF uses stitched patches drawn directly on its chest.
            patch = arts[code] if league in ('Independent', 'American') else menu[league]
            paint = jersey(planes[0], code, variant == 'Home', patch, arts[code], blanks)
            for level, rgba in enumerate(planes):
                side = 256 >> level
                # Retain the smaller levels at their native sizes. Matching
                # each source independently keeps unrelated uniforms intact.
                result = paint if not level else resize_material(paint, (side, side))
                yield slot, row['school'] + ' ' + variant, level, rgba, result
    if len(covered) != 2 * len(SCHOOLS):
        raise ValueError('Missing home or away jersey')
