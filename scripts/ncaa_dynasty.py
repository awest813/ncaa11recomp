"""Build a 120-slot Dynasty schedule for the US game, without any game data."""
from random import Random
from csv import DictReader
from collections import Counter
from pathlib import Path
from ncaa_conferences import SCHOOL_NAMES, season_guide
from ncaa_players import opening_players

# Native CONF IDs, distinct from artwork slots. Keep the original five
# split conferences to support the title games in the game's BOWL table.
LEAGUES = {'ACC': 0, 'Big Ten': 1, 'Big 12': 2, 'American': 3, 'CUSA': 4,
           'Independent': 5, 'MAC': 7, 'Mountain West': 9, 'Pac-12': 10,
           'SEC': 11, 'Sun Belt': 13}
DIVISIONS = {2: 0, 7: 2, 11: 4, 0: 6, 4: 8}
# Compatibility divisions only. The real leagues do not use these divisions.
FIRST = {2: {11, 16, 18, 20, 38, 39, 40, 103}, 7: {2, 10, 14, 15, 41, 69},
         11: {27, 30, 42, 71, 84, 91, 106, 56}, 0: {13, 21, 28, 44, 62, 77, 88, 109},
         4: {230, 53}}


def opening_coaches(rows):
    """2026 preseason staff. Keep coach identity independent of schedule rotation."""
    schools = {row['id']: row['name'] for row in rows if row['division'] == 'FBS'}
    result = {}
    with Path(__file__).with_name('ncaa_coaches_2026.csv').open(encoding='utf-8', newline='') as source:
        for row in DictReader(source):
            team = int(row['id'])
            first, last = row['first'], row['last']
            if (schools.get(team) != row['school'] or team in result or
                    not 0 < len(first) <= 9 or not 0 < len(last) <= 12 or
                    not (first + last).isascii() or not (first + last).isprintable()):
                raise ValueError(f'Invalid opening coach for school {team}')
            result[team] = [first, last]
    if result.keys() != schools.keys():
        raise ValueError('Missing opening coaches')
    return result


OPENING_COUNTS = (76, 70, 57, 58, 52, 54, 55, 51, 55, 54, 56, 55, 53, 16, 1)


def opening_schedule(membership, visitors):
    """Validate the fitted Year 1 matchups before embedding them in the player."""
    weeks = [[] for _ in OPENING_COUNTS]
    busy = [set() for _ in weeks]
    pairs, events = set(), set()
    played, home = Counter(), Counter()
    with Path(__file__).with_name('ncaa_schedule_2026.csv').open(encoding='utf-8', newline='') as source:
        for row in DictReader(source):
            week, a, h = (int(row[k]) for k in ('week', 'away', 'home'))
            published = int(row['published_week'] or 0)
            neutral = int(row['neutral'])
            event = row['event_id']
            pair = tuple(sorted((a, h)))
            if (not 1 <= week <= len(weeks) or h not in membership or
                    (a not in membership and a not in visitors) or a == h or pair in pairs or
                    not busy[week-1].isdisjoint(pair) or neutral not in (0, 1) or
                    not 0 <= published <= 15 or (not published and (event or neutral)) or
                    (published and (not event.isdecimal() or event in events))):
                raise ValueError(f'Invalid Year 1 game in week {week}: {a} at {h}')
            league = membership[h][0]
            if a in membership and membership[a][0] == league and league != LEAGUES['Independent']:
                if week != published:
                    raise ValueError(f'Invalid conference matchup: {a} at {h}')
            pairs.add(pair)
            if event:
                events.add(event)
            busy[week-1].update(pair)
            played.update(pair)
            home[h] += 1
            weeks[week-1].append([a, h, published, neutral])
    if (tuple(map(len, weeks)) != OPENING_COUNTS or len(events) != 680 or
            any(played[t] != 12 or not 6 <= home[t] <= (8 if t == 51 else 7) for t in membership)):
        raise ValueError('Incomplete Year 1 schedule')
    return weeks


def dynasty_plan():
    rows = season_guide()
    # 8,160 full roster slots (120 x 68). Idaho occupies a legacy berth.
    groups = {code: [] for code in LEAGUES.values()}
    for t in rows:
        if t['division'] == 'FBS':
            groups[5 if t['id'] == 34 else LEAGUES[t['league']]].append(t['id'])
    membership = {team: [code, DIVISIONS[code] + int(team not in FIRST[code])
                         if code in DIVISIONS else 15]
                  for code, group in groups.items() for team in group}
    if len(membership) != 120:
        raise ValueError('Unexpected number of Dynasty teams')
    rng = Random(2026)
    # Arrange each league as a round robin. Larger conferences play nine
    # rounds. Give odd leagues a rotating open date for crossover games.
    rounds = [[] for _ in range(12)]
    for code, members in groups.items():
        if code == 5:
            continue
        ring = members[:]
        rng.shuffle(ring)
        if len(ring) % 2:
            ring.append(None)
        for week in range(min(len(ring)-1, 9 if len(members) >= 16 else 8)):
            for a, b in zip(ring[:len(ring)//2], reversed(ring)):
                if a and b:
                    rounds[11-week].append((a, b))
            ring = [ring[0], ring[-1], *ring[1:-1]]
    used = {tuple(sorted(pair)) for pairs in rounds for pair in pairs}
    for pairs in reversed(rounds):
        free = sorted(set(membership) - {t for pair in pairs for t in pair})
        for _ in range(500):
            pool = free[:]
            rng.shuffle(pool)
            games = []
            while pool:
                a = pool.pop()
                b = next((b for b in pool if (membership[a][0] != membership[b][0] or membership[a][0] == 5)
                          and tuple(sorted((a, b))) not in used), None)
                if b is None:
                    break
                pool.remove(b)
                games.append((a, b))
            if len(games)*2 == len(free):
                pairs.extend(games)
                used.update(tuple(sorted(g)) for g in games)
                break
        else:
            raise ValueError('No crossover matching')
    # Each FBS vertex has even degree. Orient Euler circuits for six home dates.
    edges = {t: [] for t in membership}
    for pairs in rounds:
        for a,b in pairs:
            edges[a].append(b)
            edges[b].append(a)
    directed = set()
    for t in edges:
        a = t
        while edges[a]:
            b = edges[a].pop()
            edges[b].remove(a)
            directed.add((a,b))
            a = b
    visitors = [t['id'] for t in rows if t['division'] == 'FCS' and t['level'] != 'Inactive']
    rng.shuffle(visitors)
    oriented = [[(a, b) if (a, b) in directed else (b, a) for a, b in pairs] for pairs in rounds]
    # Walk the alternating cycles of the two opening rounds. Splitting
    # opposite ends of this ordering avoids assigning two FCS visits to
    # the same host, even in seasons with more than 100 FCS games.
    lookup = [{t: pair for pair in games for t in pair} for games in oriented[:2]]
    path = [[], []]
    for start in sorted(membership):
        vertex = start
        while vertex in lookup[0]:
            for side in (0, 1):
                pair = lookup[side][vertex]
                path[side].append(pair)
                for team in pair:
                    del lookup[side][team]
                vertex = pair[0] if pair[1] == vertex else pair[1]
    # Each later season can take prefixes from opposite sides of the cycle.
    order = [[oriented[i].index(pair) for pair in games] for i, games in enumerate(path)]
    # Read-only labels for the stock slots without a verified 2026 player.
    # Keep these outside players so the game retains their original records.
    reserves = {29: [[15, 32]], 44: [[1, 4]], 59: [[0, 11]], 230: [[14, 34]]}
    full_names, legacy_names = {}, {}
    players = opening_players(membership, full_names, legacy_names)
    for team, lineup in players.items():
        if len(lineup) + len(reserves.get(team, [])) != 68:
            raise ValueError(f'Check reserve slots for team {team}')
    return {'schoolNames': [[team, *labels[:2]] for team, labels in SCHOOL_NAMES.items()],
            'players': players, 'reserves': reserves,
            'legacyNames': legacy_names, 'fullNames': full_names, 'coaches': opening_coaches(rows), 'membership': membership, 'rounds': oriented, 'visitors': visitors,
            'openingOrder': order, 'openingWeeks': opening_schedule(membership, set(visitors))}
