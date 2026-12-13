"""2026 football affiliations keyed by the original NCAA 11 school IDs."""
from collections import Counter
import csv
from pathlib import Path

# A name identifies a 2026 FBS school without a playable slot in this release.
# Keep the missing names alongside the in-game IDs for roster accounting.
MEMBERS = {
    'ACC': (13, 17, 21, 24, 28, 31, 44, 49, 62, 63, 77, 83, 87, 88, 107, 108, 109),
    'American': (8, 25, 229, 48, 57, 64, 79, 144, 90, 96, 97, 98, 'Charlotte', 'UTSA'),
    'Big 12': (4, 5, 11, 16, 18, 20, 22, 33, 38, 39, 40, 72, 89, 94, 103, 112),
    'Big Ten': (35, 36, 37, 47, 51, 52, 54, 58, 67, 70, 74, 76, 78, 80, 99, 102, 110, 114),
    'CUSA': (177, 230, 223, 'Kennesaw State', 'Liberty', 53, 209, 61, 217, 211),
    'Independent': (68, 100),
    'MAC': (2, 10, 14, 15, 19, 26, 41, 50, 69, 203, 95, 181, 113),
    'Mountain West': (1, 32, 59, 60, 66, 'North Dakota State', 82, 101, 105, 115),
    'Pac-12': (12, 23, 29, 75, 81, 218, 104, 111),
    'SEC': (3, 6, 9, 27, 30, 42, 45, 55, 56, 71, 73, 84, 91, 92, 93, 106),
    'Sun Belt': (188, 7, 'Coastal Carolina', 193, 'Georgia State', 179, 86, 43, 46,
                 'Old Dominion', 'South Alabama', 85, 143, 65),
}

# 2026 football leagues for schools represented on the disc. The two
# discontinued programs still have menu artwork but no TUNI choices.
FCS = {
    'Big Sky': (34, 197, 198, 199, 200, 201, 202, 204),
    'Big South–OVC': (210, 219, 222, 225, 227),
    'CAA': (128, 135, 180, 182, 184, 191, 228),
    'Ivy League': (121, 122, 123, 124, 129, 136, 138, 142),
    'MEAC': (125, 130, 133, 134, 139),
    'Missouri Valley': (205, 206, 207, 208, 212, 220),
    'Patriot League': (185, 186, 187),
    'Southern': (189, 192, 194, 195, 196, 224, 226),
    'Southland': (213, 214, 215, 216, 231),
    'SWAC': (116, 117, 118, 119, 120, 126, 127, 131, 132, 137, 140, 141),
    'UAC': (221,),
}
INACTIVE = (178, 183)
MEMBERS.update(FCS)

# Game mesh, primary fabric color and contrast trim. Preserve the game's
# shading and let its separate number, name and helmet passes draw as usual.
SECOND_TIER = {
    'GATECH': ('b3a369', '003057'), 'NCAROL': ('7bafd4', 'ffffff'),
    'WASHIN': ('4b2e83', 'b7a57a'), 'USFXXX': ('006747', 'cfc493'),
}
SCHOOLS = {
    **SECOND_TIER,
    'GEORGA': ('ba0c2f', 'ffffff'), 'OREGON': ('154733', 'fee123'),
    'PENNST': ('041e42', 'ffffff'), 'LSUXXX': ('461d7c', 'fdd023'),
    'TENNES': ('ff8200', 'ffffff'),
    'FLORST': ('782f40', 'ceb888'), 'CLEMSO': ('f56600', 'ffffff'),
    'MIAMFL': ('005030', 'ffffff'), 'OLEMIS': ('14213d', 'ce1126'),
    'ALBAMA': ('9e1b32', 'ffffff'), 'MICHIG': ('00274c', 'ffcb05'),
    'NEBRAS': ('e41c38', 'ffffff'), 'NOTDAM': ('0c2340', 'c99700'),
    'OHIOST': ('bb0000', 'c6c6c6'), 'OKLAHO': ('841617', 'fdf9d8'),
    'TEXASX': ('bf5700', 'ffffff'), 'USCXXX': ('990000', 'ffc72c'),
}

# These are artwork slots, never EA conference IDs.
MARKS = {'ACC': 325, 'Big Ten': 326, 'Big 12': 327, 'CUSA': 331, 'MAC': 334,
         'Mountain West': 336, 'Pac-12': 337, 'SEC': 338, 'Sun Belt': 339,
         'Big Sky': 343, 'Ivy League': 333, 'MEAC': 335, 'SWAC': 340, 'CAA': 342,
         'Missouri Valley': 344, 'Southern': 345, 'Southland': 346,
         'Big South–OVC': 'Big South–OVC', 'Patriot League': 'Patriot League', 'UAC': 'UAC', 'American': 'American', 'Independent': 'Independent'}


def field_affiliations(roster):
    teams = {int(row['team']): row for row in roster}
    counts = Counter(team for members in MEMBERS.values() for team in members)
    unknown = [team for team in counts if isinstance(team, int) and team not in teams]
    missing = [team for team, row in teams.items() if team not in INACTIVE and team not in counts]
    duplicates = [team for team, count in counts.items() if count > 1]
    if unknown or missing or duplicates:
        raise ValueError(f'Invalid 2026 affiliations (unknown={unknown}, missing={missing}, duplicates={duplicates})')
    return {teams[team]['mesh_code']: MARKS[league] for league, members in MEMBERS.items()
            for team in members if isinstance(team, int)}


def field_region(region, affiliations):
    """Only change identified conference cells, preserving blank and school cells."""
    code = region['mesh'][2:-4]
    if code not in affiliations or region['source'] in ('', 'school'):
        return region
    return dict(region, source=str(affiliations[code]))


def season_guide():
    """The launcher uses the disc names so a school is easy to find in Play Now."""
    from ncaa_sideline import (sideline_colors, uniform_blocks, KITS, TROUSERS,
                               FEATURED_LEGS, featured_leg_style)
    with (Path(__file__).resolve().parents[1] / 'docs/hd/team-logo-roster.csv').open(newline='') as stream:
        roster = list(csv.DictReader(stream))
    field_affiliations(roster)
    teams = {int(row['team']): row for row in roster}
    result = []
    for league, members in [*MEMBERS.items(), ('Discontinued', INACTIVE)]:
        for member in members:
            row = teams.get(member)
            level = 'FCS' if league in FCS else 'Inactive' if member in INACTIVE else 'FBS'
            code = row['mesh_code'] if row else None
            tier = 2 if code in SECOND_TIER else 1 if code in SCHOOLS else None
            result.append(dict(slot=int(row['menu_slot']) if row else None,
                               colors=(sideline_colors(code) or [])[:2], kit=uniform_blocks(code),
                               tier=tier, level=level, league=league, name=row['school'] if row else member,
                               division=row['division'] if row else None,
                               id=member if row else None))
            if code in FEATURED_LEGS:
                result[-1]['legBands'] = [featured_leg_style(code, home)[1] for home in (True, False)]
            if code in KITS:
                # Same pattern keys as ncaa_power.shirt, helmet and pants.
                result[-1]['trim'] = [*KITS[code][3:], TROUSERS.get(code, ('w', ''))[1]]
    return sorted(result, key=lambda row: row['name'].casefold())


# The original guide order also seeds schedule generation. Change only
# presentation labels, retaining aliases for existing school selections.
SCHOOL_NAMES = {
    50: ('Miami University', 'Miami (OH)', 'Miami Ohio'),
    53: ('Mid Tenn State', 'Middle Tennessee', 'MTSU', 'Middle Tennessee State'),
    65: ('UL Monroe', 'ULM', 'Louisiana Monroe'),
    86: ('UL Lafayette', 'Louisiana', 'ULL', 'Louisiana Lafayette'),
    100: ('Connecticut', 'UConn'),
    213: ('McNeese State', 'McNeese'),
    215: ('Nicholls State', 'Nicholls'),
    217: ('Sam Houston St', 'Sam Houston', 'Sam Houston State'),
    227: ('Tennessee-Martin', 'UT Martin', 'Tennessee Martin'),
}


def display_guide():
    rows = season_guide()
    for row in rows:
        if row['id'] in SCHOOL_NAMES:
            original, name, *aliases = SCHOOL_NAMES[row['id']]
            if row['name'] not in (original, name):
                raise ValueError(f"Unexpected school for slot {row['id']}")
            row.update(name=name, aliases=[original, *aliases])
    return rows
