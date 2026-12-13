"""Check season assignments without needing the disc or private captures."""
import csv
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from ncaa_conferences import display_guide, season_guide, FCS, MEMBERS, field_affiliations, field_region


def inventory(name):
    with (ROOT / 'docs/hd' / name).open(newline='') as stream:
        return list(csv.DictReader(stream))


class ConferenceTest(unittest.TestCase):
    def test_members(self):
        roster = inventory('team-logo-roster.csv')
        marks = field_affiliations(roster)
        self.assertEqual(len(marks), 196)
        self.assertEqual(sum(len(group) for key, group in MEMBERS.items() if key not in FCS), 138)
        self.assertEqual(sum(isinstance(team, str) for group in MEMBERS.values() for team in group), 9)
        with self.assertRaises(ValueError):
            field_affiliations(roster[1:])
        for school, slot in [('Oregon', 326), ('Texas', 338), ('Texas State', 337),
                             ('Northern Illinois', 336), ('Louisiana Tech', 339),
                             ('Idaho', 343), ('Sacramento State', 334), ('Army', 'American'),
                             ('Connecticut', 'Independent')]:
            row = next(row for row in roster if row['school'] == school)
            self.assertEqual(marks[row['mesh_code']], slot, school)

    def test_current_names_preserve_scheduling_order_and_search_keys(self):
        original, current = season_guide(), display_guide()
        self.assertEqual(len(current), len(original))
        for old, new in zip(original, current):
            if old['name'] != new['name']:
                self.assertIn(old['name'], new['aliases'])
            self.assertEqual(old, dict({k: v for k, v in new.items() if k != 'aliases'}, name=old['name']))
        teams = {row['id']: row for row in current}
        self.assertEqual(teams[86]['name'], 'Louisiana')
        self.assertEqual(teams[50]['name'], 'Miami (OH)')
        self.assertIn('MTSU', teams[53]['aliases'])
        self.assertEqual(teams[217]['name'], 'Sam Houston')
        self.assertEqual(teams[227]['name'], 'UT Martin')

    def test_guide(self):
        rows = season_guide()
        self.assertEqual(len(rows), 207)
        self.assertEqual({row["slot"] for row in rows if row["id"] is not None}, set(range(198)))
        self.assertEqual([sum(row["tier"] == tier for row in rows) for tier in (1, 2)], [17, 4])
        self.assertEqual(sum(row['id'] is None for row in rows), 9)
        self.assertEqual(sum(row['division'] == 'FCS' for row in rows), 78)
        self.assertEqual(sum(row['level'] == 'FCS' for row in rows), 67)
        self.assertEqual({row['name'] for row in rows if row['level']=='Inactive'}, {'Hofstra','Northeastern'})
        leagues = {r['name']: r['league'] for r in rows}
        for name, league in [('Hampton', 'CAA'), ('Florida A&M', 'SWAC'), ('Villanova', 'Patriot League'),
                             ('Tennessee Tech', 'Southern'), ('Eastern Kentucky', 'UAC')]:
            self.assertEqual(leagues[name], league)
        for row in rows:
            if row['name'] in ('Florida State', 'Clemson', 'Miami'):
                self.assertEqual(row['league'], 'ACC')
            if row['name'] == 'Ole Miss':
                self.assertEqual(row['league'], 'SEC')

    def test_2026_realignment(self):
        rows = [r for r in season_guide() if r['level'] == 'FBS']
        by_name = {r['name']: r['league'] for r in rows}
        self.assertEqual(len(by_name), 138)
        self.assertEqual(sum(r['id'] is not None for r in rows), 129)
        for league, names in {
            'Pac-12': ('Boise State', 'Colorado State', 'Fresno State', 'Oregon State',
                       'San Diego State', 'Texas State', 'Utah State', 'Washington State'),
            'Mountain West': ('Air Force', "Hawai'i", 'Nevada', 'New Mexico', 'North Dakota State',
                              'Northern Illinois', 'San Jose State', 'UNLV', 'UTEP', 'Wyoming'),
            'Independent': ('Notre Dame', 'Connecticut'),
        }.items():
            self.assertEqual({n for n, l in by_name.items() if l == league}, set(names))
        self.assertEqual(by_name['Sacramento State'], 'MAC')
        self.assertEqual(by_name['Louisiana Tech'], 'Sun Belt')

    def test_placements(self):
        marks = field_affiliations(inventory('team-logo-roster.csv'))
        changes = 0
        for row in inventory('field-wide-marks.csv'):
            self.assertEqual(field_region(row, {}), row)
            modern = field_region(row, marks)
            if modern != row:
                changes += 1
                self.assertTrue(row['source'].isdigit())
                self.assertEqual(dict(modern, source=row['source']), row)
        self.assertEqual(changes, 42)


if __name__ == '__main__':
    unittest.main()
