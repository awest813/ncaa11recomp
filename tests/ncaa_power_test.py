"""Check school coverage, material channels and UV details without a disc."""
import csv
from pathlib import Path
import sys
import unittest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from ncaa_power import KITS, helmet, pants, shirt, validate_coverage
from ncaa_uniform_sets import WHITE


class PowerTest(unittest.TestCase):
    def setUp(self):
        self.mark = Image.new('RGBA',(36,24),'#ffa400')
        self.source = Image.new('RGBA',(256,256),(50,60,70,64))
        self.fabric = Image.new('L',(256,256),213)

    def test_inventory(self):
        with (ROOT/'docs/hd/team-logo-roster.csv').open() as stream:
            roster = list(csv.DictReader(stream))
        validate_coverage(roster)
        with self.assertRaises(ValueError):
            validate_coverage([r for r in roster if r['mesh_code']!='BOSTON'])

    def test_home_and_road(self):
        cloth = self.fabric.resize((512,512))
        for code, (primary,*_) in KITS.items():
            for home in (True,False):
                with self.subTest(code=code,home=home):
                    art = shirt(cloth,self.source,code,home,self.mark,self.mark)
                    self.assertEqual(art.getchannel('A').getextrema(),(128,128))
                    self.assertEqual(art.getpixel((288,400)),
                                     tuple(bytes.fromhex(primary if home else WHITE))+(128,))
                    self.assertEqual(art.getpixel((288,250)),(50,60,70,128))
            for art in (pants(self.fabric,self.source,code,self.mark),
                        helmet(self.source.crop((0,0,256,128)),code,self.mark)):
                self.assertEqual(art.getchannel('A').getextrema(),(128,128))

    def test_details(self):
        shell = helmet(self.source,'BOSTON',self.mark)
        self.assertEqual(shell.getpixel((256,40)),(132,22,23,128))
        self.assertEqual(shell.getpixel((238,40)),(206,184,136,128))
        legs = pants(self.fabric,self.source,'DUKEXX',self.mark)
        self.assertNotEqual(legs.getpixel((152,54)),legs.getpixel((152,43)))


if __name__ == '__main__':
    unittest.main()
