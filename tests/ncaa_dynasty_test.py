"""Offline checks of the Dynasty edition. No image or career required."""
from collections import Counter
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from ncaa_dynasty import dynasty_plan, DIVISIONS, LEAGUES
from ncaa_conferences import season_guide
from ncaa_players import display_name


class DynastyTest(unittest.TestCase):
    def test_full_roster_teams(self):
        teams = dynasty_plan()['membership']
        self.assertEqual(len(teams), 120)
        self.assertEqual(teams[34], [5, 15])  # Legacy Idaho
        for row in season_guide():
            if row['division'] != 'FBS':
                self.assertNotIn(row['id'], teams)
            elif row['id'] != 34:
                self.assertEqual(teams[row['id']][0], LEAGUES[row['league']])
        for c, d in DIVISIONS.items():
            self.assertEqual({division for code, division in teams.values() if code == c}, {d, d+1})

    def test_opening_schedule(self):
        plan = dynasty_plan()
        teams = plan['membership']
        leagues, status = Counter(), Counter()
        for week, games in enumerate(plan['openingWeeks'], 1):
            for away, home, published, neutral in games:
                status['substitute' if not published else 'scheduled' if week == published else 'moved'] += 1
                status['neutral'] += neutral
                league = teams[home][0]
                if away in teams and teams[away][0] == league != LEAGUES['Independent']:
                    self.assertEqual(published, week)
                    leagues[league] += 1
        self.assertEqual(status, dict(substitute=83, scheduled=613, moved=67, neutral=11))
        self.assertEqual(sum(leagues.values()), 451)
        self.assertEqual([leagues[LEAGUES[k]] for k in ('ACC','Big Ten','Big 12','SEC')], [74,81,72,72])

    def test_player_names(self):
        plan = dynasty_plan()
        players = plan['players']
        self.assertEqual(set(players), set(plan['membership']))
        self.assertEqual(sum(map(len, players.values())), 8156)
        self.assertIn('Michael Van Buren Jr.', plan['fullNames'][144].values())
        self.assertEqual(players[144][0], [0, 3, 'Michael', 'Van Buren'])
        self.assertIn([4, 7, "Trey'Dez", 'Green'], players[45])
        self.assertEqual(players[45][0], [0, 10, 'Sam', 'Leavitt'])
        self.assertEqual({k:len(v) for k,v in players.items() if len(v)<68},
                         {230:67, 29:67, 44:67, 59:67})

    def test_saved_roster_spellings(self):
        plan = dynasty_plan()
        previous = plan['legacyNames']
        self.assertEqual(sum(map(len, previous.values())), 50)
        for team, players in plan['players'].items():
            labels = [(f, l) for _, _, f, l in players]
            self.assertEqual(len(labels), len(set(labels)), team)
            current = plan['fullNames'].get(team, {})
            for key, full in previous.get(team, {}).items():
                pos, number, short = key.split('|')
                last = short.split(' ', 1)[1]
                self.assertNotIn(key, current)
                self.assertEqual(current[f'{pos}|{number}|{short[0]}. {last}'], full)

    def test_display_names(self):
        self.assertEqual(display_name("André", 9), "Andre")
        self.assertEqual(display_name("Van Buren Jr.", 12), "Van Buren")
        self.assertEqual(display_name("Stevens Jr.", 12), "Stevens Jr.")
        self.assertEqual(display_name("Gideon ESPN", 9), "Gideon")
        self.assertEqual(display_name("Williams-Mitchel", 12), "W-Mitchel")
        self.assertEqual(display_name("Rashad Turner", 12), "R. Turner")
        self.assertEqual(display_name("Christopher", 9), "C.")
        self.assertEqual(display_name("Trae'shawn", 9), "T.")
        self.assertEqual(display_name("Alexander", 9), "Alexander")
        self.assertEqual(display_name("O'Rourke", 12), "O'Rourke")
        with self.assertRaises(ValueError):
            display_name("Bad\0name", 9)

    def test_opening_staff(self):
        plan = dynasty_plan()
        self.assertEqual(set(plan['coaches']), set(plan['membership']))
        self.assertEqual(plan['coaches'][45], ['Lane', 'Kiffin'])
        self.assertEqual(plan['coaches'][144], ['Brian', 'Hartline'])
        self.assertEqual(plan['coaches'][76], ['Matt', 'Campbell'])
        self.assertEqual(plan['coaches'][34], ['Thomas', 'Ford Jr.'])

    def test_rounds(self):
        plan = dynasty_plan()
        self.assertEqual(plan, dynasty_plan())
        teams = set(plan['membership'])
        self.assertEqual([len(w) for w in plan['rounds']], [60]*12)
        fixtures = set()
        played, home = Counter(), Counter()
        for week in plan['rounds']:
            busy = set()
            for a, h in week:
                self.assertNotEqual(a, h)
                self.assertIn(h, teams)
                self.assertTrue(busy.isdisjoint((a, h)))
                busy.update((a, h))
                played.update((a, h))
                home[h] += 1
                pair = tuple(sorted((a, h)))
                self.assertNotIn(pair, fixtures)
                fixtures.add(pair)
        self.assertEqual(len(fixtures), 720)
        for t in teams:
            self.assertEqual(played[t], 12)
            self.assertEqual(home[t], 6)


if __name__ == '__main__':
    unittest.main()
