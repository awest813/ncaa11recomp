# College football playoff mode

## Playing the standalone mode

Open **Playoff** on the launcher or **Menu → Playoff & conference season**
in the player. Select the published bracket, create a custom seeded field,
enter rankings and champions, or start a conference season.

* A conference season lets you schedule individual league games and track
  wins and losses for the represented schools. **Conf** counts league games.
  **Overall** includes every final entered here, including the annual Army–Navy
  game. Existing seasons use this rule automatically. Filter the finals by
  school to check a record before selecting champions. Pick the four champions
  explicitly and enter your own ranking order to create a separate playoff.
  The ranking editor starts from a sample order. Records alone do not determine
  champions, tiebreakers or national rankings. Independents have no league games.
* Save a matchup, return to the player, and select both teams, sides, venue
  and uniforms in Play Now. Confirm any substitute venue yourself. Reopen the
  menu and enter a non-tied final, including overtime. Scores are manual.
  Green highlights the next available matchup. Recorded results are final.
* Pending matchups, records and brackets persist in IndexedDB for this browser,
  origin and game revision. Export JSON before moving browsers or starting an
  alternate path. Import makes a new copy. A matchup save does not resume a
  live snap. Memory cards, quick saves and Dynasty remain separate.
  If a stored season cannot be opened, the player keeps it in storage
  and shows the other seasons. Choose **Import season** to recover a copy
  from a JSON export. If another tab blocks storage, close it and reopen
  Playoff before retrying.
* The guide uses the [2026 football realignment](https://en.wikipedia.org/wiki/2026_NCAA_Division_I_FBS_football_season#Conference_realignment).
  Of 138 FBS programs, 129 are playable. Nine lack a team slot. The FCS list
  is limited to represented programs. The engine uses original disc menus.
  Regular-season games are user scheduled. There is no automatic schedule import.

## 2026 bracket fixture

Use the [published field](https://collegefootballplayoff.com/news/2026/12/6/rankings)
and [CFP bracket](https://collegefootballplayoff.com/sports/2026/8/9/bracket-place-holder).
All 12 schools have slots in this release. The IDs below are school IDs,
independent of the menu texture numbers.

| First round, visitor at host | Quarterfinal opponent and site | Semifinal |
| --- | --- | --- |
| 9 Indiana (36) at 8 BYU (16) | 1 Georgia (30), Peach | Orange |
| 12 Boise State (12) at 5 Texas (92) | 4 Wake Forest (109), Rose | Orange |
| 10 Texas Tech (94) at 7 Miami (49) | 2 Utah (103), Fiesta | Sugar |
| 11 Iowa (37) at 6 Tennessee (91) | 3 Notre Dame (68), Cotton | Sugar |

Play four opening games December 18–19, four quarterfinals December 30
and January 1, and two semifinals January 14–15. The January 25 final
is in Las Vegas. Keep the winner paths fixed through upsets. Verify the venue
ID and geometry for every game. If a modern stadium has no match, present a
named substitute venue for approval before starting.

The [2026 selection rules](https://collegefootballplayoff.com/news/2026/8/6/sc-aug-2627)
reserve places for the ACC, Big Ten, Big 12 and SEC champions. Take one
highest-ranked team across the other six FBS conferences, then seven more
in ranking order. Guarantee Notre Dame a spot if ranked 12th or higher,
counting it once and preserving the five reserved bids. Sort the selected
field by rank, with the first four skipping the opening round. Test the
published case where Boise State takes seed 12 and ranked No. 12 USC misses
the field. Test a synthetic No. 12 Notre Dame and champions outside the top
12. Require a complete ordering for unranked qualifiers. Keep manual seeding
available when the ranking data is incomplete.

## Verification goals and remaining integration work

| Milestone | Ship when |
| --- | --- |
| School and venue adapter | Read both team IDs and venue from two independent exhibitions with swapped sides. Reject a stale ID, changed game revision or unexpected venue before kickoff. |
| Bracket engine | A pure function generates 11 games and 10 advancement links. A chalk bracket and an all-upsets bracket both produce exactly one champion. Invalid seeds, duplicate teams, ties, negative scores and games played out of order are rejected. |
| Local tournament | Keyboard, touch and both controllers can select a matchup, play or resume it, and confirm a result. Explicit manual results are recorded separately from engine-confirmed scores. |
| Persistence | Use a versioned IndexedDB store keyed by tournament ID, season, rules version and disc fingerprint. Store seeds, venue choices, results, launch IDs and isolated save references. Commit the result and next matchup in one transaction. Repeated callbacks for one launch cannot advance twice. Test reload before kickoff, during overtime, immediately after a final and after the trophy. Test damaged imports and storage failure. |
| Automatic handoff | Accept results only from the final game state with the expected launch ID, team IDs and non-tied score. A quit, disconnect or restart leaves the game pending. Validate a full bracket with one overtime, one reload and an exported and restored tournament. |
| Dynasty | Verify conference membership, schedules, tiebreakers, championship outcomes and bowl eligibility over two seasons on a separate career card. Run postseason selection on an immutable snapshot. Reject writes to a legacy career. |

For [2027–28](https://collegefootballplayoff.com/news/2026/11/9/24-team-expansion)
use a separate rules version with 24 entrants, 19 remaining ranking bids,
eight byes, two campus rounds and 23 games. Verify the final selection and
venue policy against that season before enabling it. Never migrate a live
12-team bracket into the larger format.
