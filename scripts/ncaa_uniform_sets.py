"""Photo-based sets for the US disc. Each option changes only its own UV planes."""
import csv
import hashlib
from PIL import Image, ImageDraw, ImageFont, ImageOps
from ncaa_blue_bloods import FONT, ROOT, applique, outlined, resize_material, three_bars
from export_ncaa_uniform_hd import CSM1, decode_indices, read_uniform_record
from match_ncaa_asset_captures import archive

REGIONAL = {'KENTUC': ('1756b4', 'KENTUCKY', 'SEC'),
            'LOUISV': ('c60027', 'LOUISVILLE', 'ACC'),
            'MISSST': ('501c31', 'MISSISSIPPI', 'SEC'),
            'JMADIS': ('450084', '', 'SBC')}
# James Madison is on the original FCS list, outside fbs-uniform-index.csv.
JMU = [(211, 'Home', '26d273949d5269aa9dcdb9ca7c4153c99700b1a72facd6197293ce33bda894f2'),
       (210, 'Away', 'aa790d971a0ab023144740db8542a05f79d58ec9a7966564ec64f02816d66fcd')]
CODES = {*REGIONAL, 'LSUXXX', 'OLEMIS', 'GEORGA', 'GATECH', 'UCFXXX', 'TCUXXX'}
WHITE, BLACK, GOLD = 'f8f9fb', '101013', 'd7b36b'
NAVY, RED, BLUE = '132442', 'cf142b', '1686bd'
PURPLE, COAL, TECH = '502989', '393b40', 'dac077'

# The first entry is the default. A control only affects its named surfaces.
OPTIONS = {
    'wildcats': ['Kentucky helmet', 'White', 'Blue'],
    'cardinals': ['Louisville helmet', 'White', 'Black'],
    'lsu': ['LSU helmet and pants', 'Gold', 'White'],
    'rebel-shirt': ['Ole Miss jersey accents', 'Navy / red on white', 'Red', 'Navy', 'Powder blue'],
    'rebel-shell': ['Ole Miss helmet', 'Navy', 'Powder blue', 'White / red', 'White / navy', 'White / powder blue'],
    'rebel-pants': ['Ole Miss pants', 'Gray stripes', 'White'],
    'knights': ['UCF helmet and pants', 'Black', 'Gold helmet / white pants'],
    'frogs': ['TCU home uniform', 'Purple / black', 'Black / purple'],
    'jackets': ['Georgia Tech primary uniform', 'Charcoal', 'Gold', 'White'],
}


def dye(plane, color):
    base = bytes.fromhex(color)
    low = tuple(round(v*.21) for v in base)
    high = tuple(min(255, round(v*1.13 + 15)) for v in base)
    return ImageOps.colorize(plane, low, high, tuple(base), midpoint=213).convert('RGBA')


def finish(art, source):
    alpha = source.getchannel('A').point(lambda a: min(255, a*2))
    art.putalpha(alpha.resize(art.size, Image.Resampling.BILINEAR))
    return art


def chest(plain, source, code, home, mark, option=0):
    # The same underlying plain cut is used for both colors so creases and
    # the mirrored sleeve line up with the separate number draw.
    color = {'UCFXXX': BLACK, 'TCUXXX': BLACK if option else PURPLE,
             'GATECH': TECH if option else COAL, 'GEORGA': 'c41125',
             'OLEMIS': (NAVY, RED, NAVY, BLUE)[option]}[code]
    art = dye(plain, color if home else WHITE)
    ink = WHITE if home else BLACK
    collar = color if home else WHITE
    if code == 'GEORGA':
        collar = BLACK if home else color
    if code == 'TCUXXX':
        collar = BLACK
    draw = ImageDraw.Draw(art)
    if code == 'OLEMIS':
        ink = WHITE if home else (RED, RED, NAVY, BLUE)[option]
        for sign in (-1, 1):
            for distance in (111, 146):
                x = 288 + sign*distance
                draw.line([(x,157),(x+sign*3,213),(x,265),(x-sign*10,319)], '#'+ink, 21)
        # Recover the script from the disc instead of approximating its type.
        script = source.convert('RGB').crop((118,166,171,181)).resize((106,30), Image.Resampling.LANCZOS)
        mask = script.getchannel('G') if home else ImageOps.invert(script.getchannel('G'))
        art.paste('#'+ink, (235,330,341,360), mask.point(lambda a: min(255,max(0,(a-50)*2))))
    elif code == 'GATECH':
        for x in (4, 31):
            stripe = 'b7a15f' if not home else WHITE if option else TECH
            draw.rectangle((x,194,x+14,322), '#'+stripe)
    elif code == 'GEORGA':
        draw.rectangle((2,194,10,322), '#'+collar)
    elif code == 'TCUXXX':
        draw.ellipse((-45,188,76,327), '#'+(PURPLE if home and option else BLACK if home else WHITE))
    draw.polygon([(210,240),(225,216),(288,205),(351,216),(366,240),
                  (356,281),(288,338),(220,281)], '#'+collar)
    opening = Image.new('L', art.size)
    ImageDraw.Draw(opening).polygon([(224,244),(235,225),(288,215),(339,225),
                                    (352,249),(342,278),(288,311),(234,278)], 255)
    art.paste(source.convert('RGB').resize(art.size, Image.Resampling.LANCZOS), mask=opening)
    if code != 'OLEMIS':
        applique(art, mark, (288,320), (25,19), 'ffffff' if home else '171923')
    x = 213 if code == 'OLEMIS' else 199
    if code in ('GEORGA','OLEMIS'):
        draw.ellipse((x-14,326,x+14,354), '#'+ink)
        draw.text((x,339), 'SEC', anchor='mm', font=ImageFont.truetype(str(FONT),15),
                  fill='#'+(color if home else WHITE))
    else:
        draw.text((x,334), 'ACC' if code == 'GATECH' else 'XII', anchor='mm',
                  font=ImageFont.truetype(str(FONT), 21), fill='#'+ink)
    if code == 'GATECH':
        three_bars(draw, 356, 341, '#'+(TECH if home and not option else BLACK))
    else:
        draw.polygon([(351,334),(351,342),(358,345),(387,331),(357,339)], '#'+ink)
    return finish(art, source)


def legs(plain, source, code, home, mark, option=0):
    color = {'UCFXXX': WHITE if option else BLACK,
             'TCUXXX': (PURPLE if option else BLACK) if home else WHITE,
             'OLEMIS': WHITE if option else 'c1c4c7', 'GEORGA': 'e2e3e4',
             'GATECH': (TECH if option else COAL) if home else WHITE}[code]
    art = dye(plain, color)
    draw = ImageDraw.Draw(art)
    if code == 'GEORGA' or (code == 'OLEMIS' and not option):
        colors = (WHITE, 'cb1426', WHITE) if code == 'GEORGA' else (NAVY, RED, NAVY)
        for i,c in enumerate(colors):
            draw.rectangle((147+i*8,42,154+i*8,251), '#'+c)
    if code == 'UCFXXX':
        for y in (65,99,133):
            draw.polygon([(157,y),(150,y+17),(164,y+17)], '#'+GOLD)
    if code in ('GEORGA','GATECH'):
        applique(art, mark, (110,55), (29,21), 'ffffff')
    ink = '#15151a' if color in (WHITE, TECH, 'e2e3e4','c1c4c7') else '#fafafa'
    if code == 'GATECH':
        three_bars(draw, 20, 53, ink)
    else:
        draw.polygon([(20,51),(19,57),(24,59),(46,49),(24,55)], ink)
    return finish(art, source)


def shell(source, code, mark, option=0):
    if code == 'UCFXXX':
        # The original white shell has striping and an obsolete small mark.
        color = GOLD if option else BLACK
        art = Image.new('RGBA', (512,256), '#'+color)
        decal = outlined(mark, (108,91), 2, '151515' if option else 'e2c182')
        for x, angle in ((126,-90),(386,90)):
            side = decal.rotate(angle, expand=True)
            art.alpha_composite(side, (x-side.width//2,128-side.height//2))
    else:
        art = source.convert('RGB').resize((512,256), Image.Resampling.LANCZOS).convert('RGBA')
        if code == 'OLEMIS':
            base = (NAVY, BLUE, WHITE, WHITE, WHITE)[option]
            stripe = (RED, RED, RED, NAVY, BLUE)[option]
            # Preserve both individually oriented script marks.
            mask = art.getchannel('B').point(lambda b: min(255,max(0,(113-b)*7)))
            art.paste('#'+base, (0,0,512,256), mask)
            draw = ImageDraw.Draw(art)
            draw.rectangle((244,0,267,255), '#'+stripe)
            if option >= 3:
                for x in (244,264):
                    draw.rectangle((x,0,x+3,255), '#'+RED)
        elif code == 'TCUXXX':
            mask = art.getchannel('R').point(lambda v: min(255,max(0,(118-v)*4)))
            art.paste('#20132d', (0,0,512,256), mask)
        elif code == 'GATECH':
            # Keep the original mirrored GT placement on a warmer gold shell.
            mask = art.getchannel('R').point(lambda v: 255 if 96<v<218 else 0)
            art.paste('#d0b573', (0,0,512,256), mask)
    return finish(art, source)


def numerals(source, slot, option):
    # Keep the game's digit masks. Recolor the face and contrasting keyline
    # separately, including color texels beneath zero alpha.
    image = source.convert('RGB')
    if slot == 348:
        face = (RED, RED, NAVY, BLUE)[option]
        image = Image.new('RGB', image.size, '#'+face)
    else:
        if slot == 156:
            face, edge = [(TECH, WHITE), (WHITE, BLACK), ('c3a351', BLACK)][option]
        elif slot == 155:
            face, edge = 'c3a351', BLACK
        elif slot == 460:
            face, edge = BLACK, GOLD
        else:
            face, edge = WHITE, GOLD
        high, low = (edge, face) if slot == 156 else (face, edge)
        image = ImageOps.colorize(image.convert('L'), '#'+low, '#'+high, whitepoint=176)
    return finish(image.convert('RGBA'), source)


def regional_kit(name, cloth, fabric, source, code, home, mark, black_alt=False, option=0):
    primary, title, league = REGIONAL[code]
    color = BLACK if black_alt else primary
    ink = WHITE if home else primary
    gold = 'cbb677'
    if name == 'HELMET':
        base = {'KENTUC': primary if option else WHITE, 'LOUISV': BLACK if option else WHITE,
                'MISSST': primary, 'JMADIS': gold}[code]
        art = Image.new('RGBA', (512,256), '#'+base)
        draw = ImageDraw.Draw(art)
        if code in ('KENTUC','MISSST'):
            stripe = WHITE if code == 'MISSST' or option else '50bcf0'
            draw.rectangle((244,0,267,255), '#'+stripe)
        if code == 'JMADIS':
            for x in (241,267):
                draw.rectangle((x,0,x+4,255), '#'+primary)
        decal = outlined(mark, (114,94), 2, WHITE if base != WHITE else primary)
        if code == 'KENTUC' and option:
            # Reverse the UK lettering against the royal shell.
            alpha = decal.getchannel('A')
            decal = ImageOps.colorize(decal.getchannel('R'), '#ffffff', '#1756b4',
                                      blackpoint=35, whitepoint=215)
            decal.putalpha(alpha)
        for x, angle in ((125,-90),(387,90)):
            side = decal.rotate(angle, expand=True)
            art.alpha_composite(side, (x-side.width//2,128-side.height//2))
        # Retain the molded fastening plates at the front of each panel.
        shell_uv = source.convert('RGB').resize(art.size, Image.Resampling.LANCZOS)
        for x in (86,388):
            box = (x,0,x+38,35)
            art.paste(shell_uv.crop(box),box)
    elif name == 'HIPTHIGH':
        base = {'KENTUC':primary, 'MISSST':WHITE, 'JMADIS':gold,
                'LOUISV':BLACK if black_alt else WHITE if home else primary}[code]
        art = dye(fabric, base)
        if code in ('MISSST','JMADIS'):
            for left in (146,161):
                box = (left,40,left+10,252)
                art.paste(dye(fabric.crop(box),primary),box)
        if code == 'LOUISV':
            draw = ImageDraw.Draw(art)
            draw.text((132,64), 'L', font=ImageFont.truetype(str(FONT),44), anchor='mm',
                      fill='#'+(primary if home and not black_alt else WHITE),
                      stroke_width=1, stroke_fill='#'+(primary if black_alt else BLACK))
        else:
            applique(art, mark, (123,62), (32,25), WHITE)
    else:
        art = dye(cloth, color if home else WHITE)
        draw = ImageDraw.Draw(art)
        if code == 'MISSST':
            for x in (9,36):
                draw.rectangle((x,194,x+18,322), '#'+ink)
            draw.rectangle((28,194,35,322), '#b7b5bb')
        elif code == 'LOUISV':
            edge = '#56565a' if black_alt else '#ed6476' if home else '#aaaab0'
            for sign in (-1,1):
                for y in range(174,268,17):
                    draw.line([(288+sign*dx,y+dy) for dx,dy in ((83,0),(146,-13),(135,1))],edge,2)
            draw.rectangle((3,194,12,322), '#'+(BLACK if home else primary))
        else:
            draw.rectangle((3,194,10,322), '#'+(gold if code == 'JMADIS' else ink))
        draw.polygon([(211,239),(232,217),(288,207),(344,217),(365,239),
                      (356,280),(288,333),(220,280)], '#'+(primary if code=='KENTUC' else color if home else WHITE))
        opening = Image.new('L', art.size)
        ImageDraw.Draw(opening).polygon([(224,244),(235,225),(288,215),(339,225),
                                        (352,249),(342,278),(288,308),(234,278)], 255)
        art.paste(source.convert('RGB').resize(art.size,Image.Resampling.LANCZOS),mask=opening)
        if code == 'KENTUC':
            applique(art,mark,(288,317),(27,22),WHITE)
        if code in ('MISSST', 'KENTUC'):
            font = ImageFont.truetype(str(ROOT/'assets/hd/fonts/ibmplexsanscondensed/IBMPlexSansCondensed-Medium.ttf'),54)
            lines = [(title,134,25,334)] if code == 'KENTUC' else [(title,122,15,325),('STATE',72,16,343)]
            for text, width, height, top in lines:
                label = Image.new('RGBA',(420,80))
                ImageDraw.Draw(label).text((4,0),' '.join(text),font=font,fill='#'+ink,
                                          stroke_width=2,stroke_fill='#'+ink)
                label = label.crop(label.getbbox()).resize((width,height),Image.Resampling.LANCZOS)
                art.alpha_composite(label,(288-width//2,top))
            if code == 'MISSST':
                for y in (322,341):
                    draw.line((225,y,351,y),'#'+ink,1)
        elif title:
            font = ImageFont.truetype(str(FONT), 44)
            label = Image.new('RGBA',(320,70))
            ImageDraw.Draw(label).text((5,0),title,font=font,fill='#'+ink,
                                      stroke_width=2,stroke_fill='#'+(BLACK if home else WHITE))
            label = label.crop(label.getbbox())
            art.alpha_composite(label.resize((134,26),Image.Resampling.LANCZOS),(221,334))
        if league == 'SEC':
            draw.ellipse((182,308,211,337), '#'+ink)
        draw.text((197,322),league,font=ImageFont.truetype(str(FONT),16),anchor='mm',
                  fill='#'+((primary if home else WHITE) if league=='SEC' else ink))
        if code in ('LOUISV','MISSST'):
            three_bars(draw,365,318,'#'+ink)
        else:
            draw.polygon([(358,319),(358,327),(365,329),(394,315),(364,323)], '#'+ink)
    return finish(art,source)


def lsu_equipment(source, fabric, helmet, white):
    # Both LSU jerseys use byte-identical equipment. Keep the tiger, arch,
    # center stripe and hardware when replacing the shell enamel.
    purple, gold = '461d7c', 'fdd023'
    color = WHITE if white else gold
    if helmet:
        art = source.convert('RGB')
        palette = {}
        for rgb in set(art.getdata()):
            r, g, b = rgb
            if r > 180 and r > g > b + 70:
                palette[rgb] = tuple(round(v*r/255) for v in bytes.fromhex(color))
            elif b > r + 18 and b > g + 18:
                palette[rgb] = tuple(bytes.fromhex(purple))
            else:
                palette[rgb] = rgb
        art.putdata([palette[p] for p in art.getdata()])
        art = art.resize((512,256), Image.Resampling.LANCZOS).convert('RGBA')
    else:
        art = dye(fabric, color)
        for left, right, ink in [(148,153,WHITE),(153,165,purple),(165,170,WHITE)]:
            box = left,40,right,252
            art.paste(dye(fabric.crop(box), ink), box)
    return finish(art, source)


def uniform_sources(disc, roster):
    teams = {row['team']: row['mesh_code'] for row in roster}
    _, span, records = archive(disc, 'DATA/UNIFORM.DAT')
    with (ROOT / 'docs/hd/fbs-uniform-index.csv').open() as stream:
        rows = list(csv.DictReader(stream))

    rows.extend(dict(team='179', school='James Madison', slot=slot, variant=variant, sha256=digest)
                for slot, variant, digest in JMU)

    def load(row):
        entry = records[int(row['slot'])]
        raw = span.read(entry['offset'],entry['bytes'])
        if hashlib.sha256(raw).hexdigest() != row['sha256']:
            raise ValueError('Unexpected uniform slot ' + str(row['slot']))
        return read_uniform_record(entry,raw)

    def plane(record, name, level):
        data,names,descs,palettes,ranges = record
        _,levels,first,pal = ranges[names.index(name)]
        desc = descs[first+level]
        if levels != 4 or desc[2] != 1:
            raise ValueError('Unexpected uniform layout')
        image = Image.frombytes('P', desc[:2], decode_indices(data,desc).translate(CSM1))
        image.putpalette(palettes[pal],'RGBA')
        return image.convert('RGBA')

    def template(code, name):
        row = next(r for r in rows if teams[r['team']] == code and r['variant']=='Away')
        return plane(load(row), name, 0).convert('L')

    cloth = template('TENNES','TORSOSLEEVE').resize((512,512),Image.Resampling.LANCZOS)
    return teams, rows, load, plane, cloth, template('PENNST','HIPTHIGH')


def photo_sets(disc, roster, arts):
    teams, rows, load, plane, cloth, fabric = uniform_sources(disc, roster)
    fabric.paste(fabric.crop((20,63,59,81)), (20,37))
    for row in rows:
        code = teams[row['team']]
        red_alt = code == 'OLEMIS' and row['variant'] == 'Alternate H1'
        black_alt = code == 'LOUISV' and row['variant'] == 'Alternate H1'
        if code not in CODES or (not red_alt and not black_alt and row['variant'] not in ('Home','Away')):
            continue
        home = row['variant']=='Home' or red_alt or black_alt
        record = load(row)
        slot = int(row['slot'])
        if slot in (155,156,348,460,461):
            data,names,descs,palettes,ranges = record
            control = {348:'rebel-shirt',156:'jackets'}.get(slot)
            for part in ('NUM0','NUM2'):
                _,levels,first,pal = ranges[names.index(part)]
                for level in range(levels):
                    desc = descs[first+level]
                    indexed = Image.frombytes('P',desc[:2],decode_indices(data,desc))
                    indexed.putpalette(palettes[pal],'RGBA')
                    image = indexed.convert('RGBA')
                    paints = [numerals(image, slot, i)
                              for i in range(len(OPTIONS[control])-1 if control else 1)]
                    yield slot, row['school']+' '+row['variant']+' '+part, level, image, paints, control
        for name in ('TORSOSLEEVE','HELMET','HIPTHIGH'):
            if code == 'LSUXXX' and name == 'TORSOSLEEVE':
                continue  # Preserve the separate white home and purple away cuts.
            source = plane(record,name,0)
            control = None
            if code == 'LSUXXX':
                control = 'lsu'
            if name == 'HELMET' and code in REGIONAL:
                control = {'KENTUC':'wildcats', 'LOUISV':'cardinals'}.get(code)
            if red_alt and name == 'HELMET':
                continue
            if code == 'OLEMIS' and not red_alt:
                control = {'HELMET':'rebel-shell','HIPTHIGH':'rebel-pants','TORSOSLEEVE':'rebel-shirt'}[name]
            elif code == 'UCFXXX' and name != 'TORSOSLEEVE':
                control = 'knights'
            elif home and name != 'HELMET' and code in ('TCUXXX', 'GATECH'):
                control = {'TCUXXX':'frogs','GATECH':'jackets'}.get(code)
            def paint(option):
                # Georgia Tech often wears its primary in both stadiums.
                # Allow the white look without changing the game pairing.
                dark = home and not (code == 'GATECH' and option == 2)
                if code in REGIONAL:
                    return regional_kit(name, cloth, fabric, source, code, home, arts[code], black_alt, option)
                if code == 'LSUXXX':
                    return lsu_equipment(source, fabric, name == 'HELMET', option)
                if name == 'HELMET':
                    return shell(source,code,arts[code],option)
                if name == 'HIPTHIGH':
                    return legs(fabric,source,code,dark,arts[code],option)
                return chest(cloth,source,code,dark,arts[code],option)
            designs = [paint(1 if red_alt else i) for i in range(len(OPTIONS[control])-1 if control else 1)]
            for level in range(4):
                image = plane(record,name,level)
                levels = designs if not level else [resize_material(p, image.size) for p in designs]
                yield int(row['slot']), row['school']+' '+row['variant']+' '+name, level, image, levels, control
