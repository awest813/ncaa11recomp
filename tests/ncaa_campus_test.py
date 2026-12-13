"""Material channel and tier checks independent of private disc files."""
import csv
from pathlib import Path
import sys
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from ncaa_blue_bloods import PANTS, bulls_helmet, jersey, pants, resize_material, seminoles_helmet, penn_state_alternate
from ncaa_conferences import SECOND_TIER, SCHOOLS
from build_ncaa_logo_registry import material_pixels, source_colors


class CampusTest(unittest.TestCase):
    def test_team_sets(self):
        with (ROOT/'docs/hd/team-logo-roster.csv').open(newline='') as stream:
            names = {r['mesh_code']: r['school'] for r in csv.DictReader(stream)}
        self.assertEqual(len(SCHOOLS.keys()-SECOND_TIER.keys()), 17)
        self.assertEqual({names[k] for k in SECOND_TIER}, {'Georgia Tech', 'North Carolina', 'USF', 'Washington'})
        self.assertTrue({'Florida State', 'Clemson', 'Miami', 'Ole Miss', 'LSU', 'Georgia',
                         'Oregon', 'Penn State', 'Tennessee'} <= {names[k] for k in SCHOOLS.keys()-SECOND_TIER.keys()})

    def test_material_rgb_survives_zero_alpha(self):
        # Florida A&M has green and orange shoulder paint at zero GS alpha.
        paint = Image.new('RGBA', (8, 4), (246, 90, 12, 0))
        paint.paste((5, 80, 48, 0), (4, 0, 8, 4))
        for size in [(8, 4), (16, 8), (4, 2)]:
            planes = source_colors(material_pixels(resize_material(paint, size)))
            self.assertEqual(set(planes[3]), {0})
            self.assertGreater(planes[0][0], 220)
            self.assertGreater(planes[1][-1], 65)
            self.assertLess(planes[0][-1], 35)

    def test_featured_pants(self):
        self.assertEqual(PANTS, set(SCHOOLS))
        self.assertLessEqual(PANTS, SCHOOLS.keys())
        blank = Image.new('RGB', (256, 256), 'white')
        mark = Image.new('RGBA', (24, 24), 'red')
        source = Image.new('RGBA', blank.size, (74, 78, 89, 0))
        source.putpixel((95, 11), (95, 123, 151, 128))
        for code in PANTS:
            for home in (False, True):
                with self.subTest(code=code, home=home):
                    art = pants(source, blank, code, mark, home)
                    self.assertEqual(art.size, blank.size)
                    self.assertEqual(art.getpixel((95, 11))[3], 255)
                    self.assertEqual(art.getpixel((153, 85))[3], 0)
                    self.assertNotEqual(art.convert('RGB').tobytes(), source.convert('RGB').tobytes())
        for home, stripe in [(True, '522d80'), (False, 'f56600')]:
            art = pants(source, blank, 'CLEMSO', mark, home)
            self.assertEqual(bytes(art.getpixel((150, 96))[:3]).hex(), stripe)

    def test_classic_legs(self):
        cloth = Image.new('L', (256,256), 218)
        mark = Image.new('RGBA', (32,24), '#ffcb05')
        source = Image.new('RGBA', cloth.size, (80,61,48,64))
        def render(code,home=True):
            return pants(source,cloth,code,mark,home)
        def color(image,x,y):
            return bytes(image.getpixel((x,y))[:3]).hex()
        for code in ('ALBAMA','MICHIG','NOTDAM','OHIOST','TEXASX','USCXXX'):
            self.assertEqual(render(code).tobytes(),render(code,False).tobytes(),code)
        self.assertEqual(color(render('MICHIG'),110,55),'00274c')
        self.assertEqual(color(render('MICHIG'),100,90),'ffcb05')
        self.assertEqual(color(render('NEBRAS',False),110,55),'ffffff')
        self.assertEqual(color(render('NEBRAS'),149,201),'e41c38')
        self.assertEqual(color(render('NEBRAS'),149,225),'f8f9fb')
        self.assertEqual(color(render('WASHIN'),159,80),'f8f9fb')
        self.assertEqual(color(render('WASHIN',False),159,80),'4b2e83')
        self.assertEqual(color(render('OHIOST'),159,80),'bb0000')
        self.assertEqual(color(render('USCXXX'),149,80),'990000')
        self.assertEqual(color(render('USCXXX'),159,80),'ffc72c')
        self.assertEqual(color(render('TEXASX'),149,80),'f8f9fb')

    def test_featured_shirts(self):
        mark = Image.new('RGBA', (24, 24), 'white')
        blanks = {True: Image.new('RGB', (256, 256), 'white'),
                  False: Image.new('RGB', (256, 256), (205, 132, 17))}

        def shirt(code, color, home=True):
            source = Image.new('RGBA', (256, 256), color + (0,))
            art = jersey(source.tobytes(), code, home, mark, mark, blanks)
            self.assertEqual(art.getchannel('A').getextrema(), (0, 0))
            return art.convert('RGB')

        # Protect neutral whites on LSU's home mesh and the orange dye
        # outside Miami's neckline. Both feed the zero-alpha color pass.
        white = (221, 228, 241)
        self.assertEqual(shirt('LSUXXX', white).getpixel((100, 80)), white)
        home = shirt('MIAMFL', (10, 80, 45))
        self.assertEqual(home.getpixel((223, 215)), (237, 73, 35))
        self.assertEqual(home.getpixel((288, 260)), (10, 80, 45))
        away = shirt('MIAMFL', white, False)
        self.assertEqual(away.getpixel((223, 215)), (255, 255, 255))
        orange = shirt('TENNES', (205, 148, 6)).getpixel((200, 100))
        self.assertGreater(orange[0], 230)
        self.assertLess(orange[1], 135)

    def test_miami_and_penn_state(self):
        blank = Image.new('RGB', (256,256), 'white')
        mark = Image.new('RGBA', (24,24), 'white')
        original = Image.new('RGBA', blank.size, (45, 55, 70, 64))
        for home in (True, False):
            miami = pants(original, blank, 'MIAMFL', mark, home)
            self.assertEqual(miami.getpixel((110,170)), (255,255,255,128) if home else (18,102,75,128))
            self.assertEqual(miami.getpixel((146,160))[:3], (0,80,48) if home else (237,73,35))
            plain = pants(original, blank, 'PENNST', mark, home)
            alt = penn_state_alternate(plain, True)
            self.assertEqual(plain.getpixel((156,160)), (255,255,255,128))
            self.assertEqual(alt.getpixel((156,160)), (4,30,66,128))
            decoded = source_colors(material_pixels(alt, 16))
            self.assertLess(decoded[0][160*256+156], 20)
            self.assertGreater(decoded[0][160*256+146], 230)
        shirt = Image.new('RGBA', (512,512), (4,30,66,0))
        cuffs = penn_state_alternate(shirt, False)
        self.assertEqual(cuffs.getpixel((5,245)), (250,250,250,0))
        self.assertEqual(shirt.getpixel((5,245)), (4,30,66,0))

    def test_fsu_shared_materials_and_distinct_shirts(self):
        mark = Image.new('RGBA', (24, 24), '#782f40')
        source = Image.new('RGBA', (256, 256), (165, 165, 165, 64))
        blanks = {True: Image.new('RGB', source.size, 'white'),
                  False: Image.new('RGB', source.size, (205, 132, 17))}
        shirts = [jersey(source.tobytes(), 'FLORST', home, None, mark, blanks)
                  for home in (True, False)]
        for shirt, color in zip(shirts, [(128,30,60), (255,255,255)]):
            self.assertEqual(shirt.getpixel((175, 402)), color + (128,))
            self.assertEqual(shirt.getpixel((288, 251)), (165,165,165,128))
            self.assertEqual(shirt.getpixel((6, 205)), (80,21,40,128))
            self.assertEqual(shirt.getchannel('A').getextrema(), (128,128))
        # Kin lettering is reserved for the garnet jersey.
        sponsor = (378, 271, 416, 305)
        self.assertGreater(len(shirts[0].crop(sponsor).getcolors()), 1)
        self.assertEqual(len(shirts[1].crop(sponsor).getcolors()), 1)
        legs = [pants(source, blanks[True], 'FLORST', mark, home) for home in (True, False)]
        self.assertEqual(legs[0].tobytes(), legs[1].tobytes())
        self.assertEqual(legs[0].getpixel((111, 132)), (114,25,51,128))
        helmet = seminoles_helmet(Image.new('RGBA', (256,128), (180,170,100,0)))
        self.assertEqual(helmet.size, (512,256))
        self.assertEqual(helmet.getchannel('A').getextrema(), (0,0))
        for x in (128, 385):
            self.assertEqual(helmet.getpixel((x, 48)), (104,26,50,0))

    def test_usf_home_and_road(self):
        mark = Image.new('RGBA', (18, 16), '#006747')
        blanks = {True: Image.new('RGB', (256, 256), 'white'),
                  False: Image.new('RGB', (256, 256), (205, 132, 17))}
        source = Image.new('RGBA', (256, 256), (30, 31, 36, 64))
        self.assertIn('USFXXX', PANTS)
        for home in (True, False):
            kit = jersey(source.tobytes(), 'USFXXX', home, None, mark, blanks)
            self.assertEqual(kit.getpixel((288, 257)), (30, 31, 36, 128))
            self.assertEqual(kit.getpixel((298, 406))[:3], (7,80,57) if home else (255,255,255))
            shoulder = kit.getpixel((165, 220))
            self.assertEqual(shoulder, kit.getpixel((298, 406)))
            if home:
                self.assertEqual(kit.getpixel((288, 331))[:3], (207,196,147))
                self.assertEqual(kit.getpixel((8, 275))[:3], (207,196,147))
            else:
                self.assertEqual(kit.getpixel((8, 275)), (255,255,255,128))
                self.assertEqual(kit.getpixel((382, 342)), (16,22,20,128))
            leg = pants(source, blanks[True], 'USFXXX', mark, home)
            self.assertEqual(leg.getpixel((110, 170)), (6,73,52,128) if home else (18,96,71,128))
            if not home:
                self.assertEqual(leg.getpixel((111, 53)), (245,244,231,128))
                self.assertEqual(leg.getpixel((40, 51)), (242,242,231,128))
        helmet = bulls_helmet(source.crop((0, 0, 256, 128)))
        for x in (135, 377):
            self.assertEqual(helmet.getpixel((x, 115)), (0,103,71,128))
        self.assertEqual(helmet.getpixel((40, 20)), (30,31,36,128))
        shell = bulls_helmet(Image.new('RGBA', (256, 128), (217, 195, 112, 64)))
        self.assertGreater(shell.getpixel((40, 20))[2], 145)

    def test_alpha_range(self):
        for alpha in [0, 2, 14, 78, 254, 255]:
            image = Image.new('RGBA', (8, 8), (45, 70, 126, alpha))
            value = source_colors(material_pixels(image))[3][0]
            self.assertLessEqual(abs(2 * value - alpha), 2)


if __name__ == '__main__':
    unittest.main()
