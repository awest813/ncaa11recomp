"""Checks for school color options independent of the private disc."""
import sys
from pathlib import Path
import unittest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from ncaa_uniform_sets import chest, legs, shell, numerals, OPTIONS, regional_kit, lsu_equipment


class UniformSetsTest(unittest.TestCase):
    def setUp(self):
        self.mark = Image.new('RGBA', (40,25), '#faba20')
        self.source = Image.new('RGBA', (256,256), (10,20,30,64))
        self.fabric = Image.new('L', (256,256), 213)
        self.cloth = self.fabric.resize((512,512))

    def test_lsu_equipment(self):
        source = Image.new('RGBA',(256,128),(255,173,18,64))
        for option, color in enumerate(['fdd023','f8f9fb']):
            helmet = lsu_equipment(source,self.fabric,True,option)
            pants = lsu_equipment(self.source,self.fabric,False,option)
            self.assertEqual(helmet.size,(512,256))
            self.assertEqual(helmet.getpixel((90,50)),tuple(bytes.fromhex(color))+(128,))
            self.assertEqual(pants.getpixel((99,90)),helmet.getpixel((90,50)))
            self.assertEqual(pants.getpixel((159,90)),(70,29,124,128))

    def test_new_school_sets(self):
        for code, home, alt, color in [('KENTUC',True,False,'1756b4'),
                                        ('LOUISV',True,True,'101013'),
                                        ('LOUISV',False,False,'c60027'),
                                        ('MISSST',True,False,'f8f9fb'),
                                        ('JMADIS',True,False,'cbb677')]:
            pants = regional_kit('HIPTHIGH',self.cloth,self.fabric,self.source,code,home,self.mark,alt)
            self.assertEqual(pants.getpixel((99,90)),tuple(bytes.fromhex(color))+(128,))
            shirt = regional_kit('TORSOSLEEVE',self.cloth,self.fabric,self.source,code,home,self.mark,alt)
            self.assertEqual(shirt.getchannel('A').getextrema(),(128,128))
        for code in ('KENTUC','LOUISV'):
            shells = [regional_kit('HELMET',self.cloth,self.fabric,self.source.crop((0,0,256,128)),
                                   code,True,self.mark,option=i) for i in range(2)]
            self.assertNotEqual(shells[0].getpixel((20,90)),shells[1].getpixel((20,90)))

    def test_rebels(self):
        self.assertEqual(len(OPTIONS['rebel-shell'])-1, 5)
        self.assertEqual(len(OPTIONS['rebel-shirt'])-1, 4)
        for option, color in enumerate(['cf142b', 'cf142b','132442','1686bd']):
            jersey = chest(self.cloth,self.source,'OLEMIS',False,self.mark,option)
            number = numerals(self.source,348,option)
            self.assertEqual(jersey.getpixel((177,170)), number.getpixel((15,15)))
            self.assertEqual(bytes(number.getpixel((15,15))[:3]).hex(),color)
            self.assertEqual(jersey.getchannel('A').getextrema(), (128,128))

    def test_tech(self):
        for option, ink in enumerate(['dac077','f8f9fb']):
            number = numerals(Image.new('RGBA',(32,32),(0,0,0,128)),156,option)
            self.assertEqual(bytes(number.getpixel((0,0))[:3]).hex(),ink)
        road = chest(self.cloth,self.source,'GATECH',False,self.mark)
        self.assertEqual(road.getpixel((8,210)), (183,161,95,128))

    def test_frogs_and_knights(self):
        for i in range(2):
            jersey = chest(self.cloth,self.source,'TCUXXX',True,self.mark,i)
            pants = legs(self.fabric,self.source,'TCUXXX',True,self.mark,i)
            self.assertNotEqual(jersey.getpixel((111,60)),pants.getpixel((111,90)))
            helmet = shell(self.source.crop((0,0,256,128)), 'UCFXXX',self.mark,i)
            self.assertEqual(helmet.getpixel((200,80)), (215,179,107,128) if i else (16,16,19,128))
        self.assertEqual(legs(self.fabric,self.source,'UCFXXX',False,self.mark,1).getpixel((55,90)),
                         (248,249,251,128))

if __name__ == '__main__':
    unittest.main()
