"""Compare the shipped browser roster and printable key with the opening CSV."""
import csv
import json
from pathlib import Path
import sys

from ncaa_conferences import display_guide
from ncaa_players import display_name


def check(base):
    launch = (base / 'public/index.html').read_bytes()
    if launch != (base / 'public/ps2web.html').read_bytes():
        raise ValueError('Launcher copies differ')
    marker = b'\ninstallDynasty({'
    if launch.count(marker) != 1:
        raise ValueError('Expected one embedded Dynasty roster')
    plan = json.loads(b'{' + launch.split(marker)[1].split(b',roster);', 1)[0])
    schools = {str(row['id']): row['name'] for row in display_guide()}
    expected = {}
    with Path(__file__).with_name('ncaa_players_2026.csv').open(encoding='utf8', newline='') as f:
        for row in csv.DictReader(f):
            key = row['team'], int(row['position']), int(row['number'])
            if key in expected:
                raise ValueError(f'Duplicate roster slot {key}')
            expected[key] = row['first'], row['last']
    total = len(expected)
    printable = []
    teams = {key[0] for key in expected}
    if (len(teams) != 120 or set(plan['players']) != teams or
            not set(plan['fullNames']).issubset(teams) or not set(plan['reserves']).issubset(teams)):
        raise ValueError('Opening teams do not match the 120-school roster')
    for team, players in plan['players'].items():
        reserves = plan['reserves'].get(team, [])
        slots = {(pos, number) for pos, number, *_ in players + reserves}
        if len(slots) != 68 or len(players) + len(reserves) != 68:
            raise ValueError(f'Incomplete or duplicate slots for {schools[team]}')
        labels = set()
        expansions = plan['fullNames'].get(team, {}).copy()
        for pos, number, first, last in players:
            slot = team, pos, number
            source = expected.pop(slot)
            short = f'{first} {last}'
            full = ' '.join(source)
            label = expansions.pop(f'{pos}|{number}|{short}', short)
            if (label != full or short in labels or
                    (first, last) != (display_name(source[0], 9), display_name(source[1], 12))):
                raise ValueError(f'{schools[team]} #{number} {short} does not uniquely identify {full}')
            labels.add(short)
            if full != short:
                printable.append([schools[team], str(number), full, short])
        if expansions:
            raise ValueError(f'Unused spellings for {schools[team]}')
    if expected:
        raise ValueError(f'{len(expected)} missing players')
    with (base / 'shortened-names.csv').open(encoding='utf8', newline='') as f:
        rows = csv.reader(f)
        if next(rows) != ['School', 'Jersey', 'Roster name', 'In-game name'] or list(rows) != sorted(
                printable, key=lambda row: (row[0], int(row[1]), row[2], row[3])):
            raise ValueError('Printed name key differs from launcher')
    return f'{total} players verified across {len(teams)} teams, {len(printable)} alternate spellings'


if __name__ == '__main__':
    print(check(Path(sys.argv[1])))
