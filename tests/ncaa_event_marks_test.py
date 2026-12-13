import csv
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_ncaa_event_marks import SEASON_EVENTS, SEASON_BADGES, season_badge


class EventMarksTest(unittest.TestCase):
    def test_postseason_identities(self):
        source = (ROOT / 'web/dynasty.js').read_text()
        script = source + '\nconsole.log(JSON.stringify([dynastyBowlNames, dynastyBowlLogos, dynastyFirstRoundLogo]))'
        names, logos, first = json.loads(subprocess.check_output(['node'], input=script.encode()))
        titles = [title + ' ' + subtitle for _, title, subtitle, *_ in SEASON_EVENTS]
        self.assertEqual(titles, [name.upper() for name in names if name])
        with (ROOT / 'docs/hd/menu-event-logos.csv').open(newline='') as stream:
            slots = {int(row['slot']) for row in csv.DictReader(stream) if row['kind'] == 'bowl'}
        self.assertEqual(set(SEASON_BADGES), slots | {329})
        self.assertEqual([348 + logo for logo in logos], [event[0] for event in SEASON_EVENTS[:-1]])
        self.assertEqual(SEASON_BADGES[348 + first][:2], ('PLAYOFF', 'FIRST ROUND'))
        self.assertEqual(SEASON_BADGES[329][0], 'AMERICAN')

    def test_rendered_badges(self):
        for slot in SEASON_BADGES:
            with self.subTest(slot=slot):
                art = season_badge(slot)
                self.assertEqual(art.size, (512, 512))
                left, top, right, bottom = art.getbbox()
                self.assertTrue(0 < left < right < 512 and 0 < top < bottom < 512)


if __name__ == '__main__':
    unittest.main()
