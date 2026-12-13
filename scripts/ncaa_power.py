"""Home and road materials for Power Four schools outside the featured sets."""
from PIL import Image, ImageDraw
from ncaa_blue_bloods import applique, outlined, resize_material, wordmark
from ncaa_conferences import MEMBERS, SCHOOLS
from ncaa_uniform_sets import CODES, WHITE, BLACK, dye, finish, uniform_sources

from ncaa_sideline import KITS, TROUSERS


def validate_coverage(roster):
    ids = set().union(*(MEMBERS[l] for l in ('ACC','Big Ten','Big 12','SEC')))
    schools = {r['mesh_code'] for r in roster if int(r['team']) in ids}
    if len(schools) != len(ids) or schools - SCHOOLS.keys() - CODES != KITS.keys():
        raise ValueError('Power Four uniform inventory does not match conference membership')


def bands(pattern, center, width, gap):
    start = center - (len(pattern)*width + (len(pattern)-1)*gap)//2
    for i, key in enumerate(pattern):
        yield start+i*(width+gap), key


def shirt(cloth, source, code, home, mark, patch):
    primary, accent, _, _, pattern, title = KITS[code]
    base, ink = (primary, WHITE) if home else (WHITE, primary)
    colors = dict(p=base, w=ink, a=accent, k=BLACK)
    art = dye(cloth, base)
    draw = ImageDraw.Draw(art)
    if pattern.startswith('^'):
        for distance, key in bands(pattern[1:], 128, 15, 5):
            for sign in (-1, 1):
                x = 288 + sign*distance
                draw.line([(x,157),(x+sign*3,213),(x,265),(x-sign*10,319)],
                          '#'+colors[key], 15)
    else:
        for x, key in bands(pattern, 33, 12, 8 if len(pattern)==2 else 4):
            box = x,194,x+12,322
            art.paste(dye(cloth.crop(box), colors[key]), box)
    collar = primary if not home and code in ('DUKEXX','MARYLA','VATECH','KANSAS','BAYLOR') else base
    draw.polygon([(210,240),(225,216),(288,205),(351,216),(366,240),
                  (356,281),(288,338),(220,281)], '#'+collar)
    opening = Image.new('L', art.size)
    ImageDraw.Draw(opening).polygon([(224,244),(235,225),(288,215),(339,225),
                                    (352,249),(342,278),(288,311),(234,278)],255)
    art.paste(source.convert('RGB').resize(art.size, Image.Resampling.LANCZOS),mask=opening)
    applique(art, mark, (288,320), (26,20), WHITE if collar==primary else primary)
    applique(art, patch, (194,338), (40,26), ink)
    if title:
        wordmark(art, title, ink, min(137, 16*len(title)+14))
    return finish(art, source)


def helmet(source, code, mark):
    primary, accent, shell, pattern, _, _ = KITS[code]
    colors = dict(p=primary, a=accent, w=WHITE, k=BLACK)
    base = colors.get(shell, shell)
    # Retain the disc's script or directional decal when the menu crest
    # would put a different symbol on the helmet.
    if code in ('CALXXX','UCLAXX','FLORID','IOWAXX','MICHST','TEXAAM',
                'ARKANS','KANSST','OKLAST','SMUXXX','SCAROL','BYUXXX'):
        art = source.convert('RGB').resize((512,256),Image.Resampling.LANCZOS).convert('RGBA')
        art.paste('#'+base, (229,0,283,256))
    else:
        art = Image.new('RGBA',(512,256),'#'+base)
        if code != 'BOSTON':
            edge = primary if base==WHITE else WHITE
            decal = outlined(mark,(116,94),2,edge)
            for x,angle in ((126,-90),(386,90)):
                side = decal.rotate(angle,expand=True)
                art.alpha_composite(side,(x-side.width//2,128-side.height//2))
    width = 22 if len(pattern)==1 else 10
    for x,key in bands(pattern,256,width,5 if len(pattern)==2 else 0):
        art.paste('#'+colors[key],(x,0,x+width,256))
    return finish(art,source)


def pants(fabric, source, code, mark):
    primary, accent = KITS[code][:2]
    colors = dict(p=primary, a=accent, w=WHITE, k=BLACK)
    key,pattern = TROUSERS.get(code,('w',''))
    base = colors.get(key,key)
    art = dye(fabric,base)
    for x,c in bands(pattern,159,8 if len(pattern)>1 else 13,0):
        box = x,40,x+(8 if len(pattern)>1 else 13),252
        art.paste(dye(fabric.crop(box),colors[c]),box)
    if code=='DUKEXX':
        draw = ImageDraw.Draw(art)
        for y in range(43,230,23):
            draw.polygon([(159,y),(169,y+11),(159,y+22),(149,y+11)],'#'+primary)
    applique(art,mark,(110,55),(28,22),WHITE)
    return finish(art,source)


def power_sets(disc, roster, affiliations, menu, arts):
    validate_coverage(roster)
    teams,rows,load,plane,cloth,fabric = uniform_sources(disc,roster)
    fabric.paste(fabric.crop((20,63,59,81)),(20,37))
    covered = set()
    for row in rows:
        code,variant = teams[row['team']],row['variant']
        if code not in KITS or variant not in ('Home','Away'):
            continue
        slot = int(row['slot'])
        mark = arts[code]
        record = load(row)
        covered.add((code,variant))
        for part in ('TORSOSLEEVE','HELMET','HIPTHIGH'):
            source = plane(record,part,0)
            if part=='TORSOSLEEVE':
                art = shirt(cloth,source,code,variant=='Home',mark,menu[affiliations[code]])
            elif part=='HELMET':
                art = helmet(source,code,mark)
            else:
                art = pants(fabric,source,code,mark)
            for level in range(4):
                image = plane(record,part,level) if level else source
                label = ' '.join((row['school'],variant,part))
                yield slot,label,level,image,resize_material(art,image.size)
    if len(covered)!=2*len(KITS):
        raise ValueError('Missing Power Four uniform')
