"""Prepare the 2026 Dynasty name and number overlay for the original 68-slot teams."""
from csv import DictReader
from pathlib import Path
import re
import unicodedata


def display_name(name, limit, *, legacy=False):
    """Fit terminated roster fields without leaving a fragment of a second name."""
    # The web roster keeps the complete spelling. Fold accents for
    # the six-bit game alphabet and preserve the surname before a suffix.
    name = ''.join(c for c in unicodedata.normalize('NFD', name) if not unicodedata.combining(c))
    if not re.fullmatch("[A-Za-z. '-]+", name) or not name[0].isalpha():
        raise ValueError(f'Invalid roster name {name!r}')
    if len(name) <= limit:
        return name
    if limit == 12:
        name = re.sub(r' (?:Jr\.?|Sr\.?|II|III|IV|V)$', '', name, flags=re.I)
        if len(name) <= limit:
            return name
    if limit == 9:
        # First names can include a middle name or a second given name.
        name = re.split("[- ]", name)[0]
        if len(name) > limit and not legacy:
            return name[0] + '.'
    else:
        parts = re.split("[- ]", name)
        if len(parts) > 1:
            prefix = ''.join(part[0] + '.' for part in parts[:-1] if part)
            separator = '-' if '-' in name else ' '
            for lead in (prefix.rstrip('.') + '-' if separator == '-' else prefix + ' ', prefix):
                if len(lead + parts[-1]) <= limit:
                    return lead + parts[-1]
            return parts[-1][:limit]
    if len(name) <= limit:
        return name
    return name[:limit - 1].rstrip(" '-") + '.'


def opening_players(membership, full_names=None, legacy_names=None):
    result = {team: [] for team in membership}
    seen = set()
    numbers = set()
    with Path(__file__).with_name('ncaa_players_2026.csv').open(encoding='utf8', newline='') as source:
        for row in DictReader(source):
            team, pos, number = (int(row[key]) for key in ('team', 'position', 'number'))
            first, last = display_name(row['first'], 9), display_name(row['last'], 12)
            identity = int(row['espn'])
            jersey = (team, pos <= 9, number)
            if (team not in result or not 0 <= pos <= 20 or not 0 <= number <= 99 or
                    identity in seen or (pos <= 18 and jersey in numbers) or
                    not re.fullmatch("[A-Za-z. '-]{1,9}", first) or
                    not re.fullmatch("[A-Za-z. '-]{1,12}", last)):
                raise ValueError(f'Invalid opening player for {team}: {identity}')
            result[team].append([pos, number, first, last])
            if full_names is not None and (first, last) != (row['first'], row['last']):
                key = f'{pos}|{number}|{first} {last}'
                full_names.setdefault(team, {})[key] = row['first'] + ' ' + row['last']
            # Old saves retain the previous field spelling. Recognize it only
            # for the exact same school, position, number and family name.
            if legacy_names is not None:
                previous = display_name(row['first'], 9, legacy=True)
                if previous != first:
                    key = f'{pos}|{number}|{previous} {last}'
                    legacy_names.setdefault(team, {})[key] = row['first'] + ' ' + row['last']
            seen.add(identity)
            if pos <= 18:
                numbers.add(jersey)
    if any(not 60 <= len(rows) <= 68 or rows[0][0] != 0 for rows in result.values()):
        raise ValueError('Incomplete 2026 player coverage')
    return result
