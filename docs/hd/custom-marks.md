# Custom team marks

The 2010-season roster contains 120 FBS and 78 FCS schools. The supplied PNG library covers 119 FBS and seven FCS schools. The remaining 72 schools have custom alternate marks in `assets/hd/custom-marks/`. The division column in `team-logo-roster.csv` follows the game season.

Six additional menu badges cover FCS East, West, Northwest, Midwest and
Southeast, plus the shared All-Americans mark. Their team records identify
`UIS_TMLO.DAT` slots 198–203. The separate team group inventory preserves the
school roster count. The event badge generator also builds these six PNGs.

The shipped pack was checked against all 198 school slots, including the
source palette and the expected 512 × 512 artwork. A full native WebGPU
Play Now carousel loop covered 297 positions, including 196 current-team
positions and 101 historical-team positions. In paired stock and HD
captures, every logo region changed and every team-name region matched
pixel for pixel. The current-team list skipped Hofstra and Northeastern
in their expected alphabetical positions. Both still have verified pack
entries. Chromium also showed the Oregon State and custom Penn marks
against LSU at 1280 × 720 with Xbox prompts. These captures are local
under `build/hd-menu-logo-verification/`.

A repeat with the updated matcher reported 296 crops identical to the
earlier HD sweep. At the remaining position the earlier capture had
repeated Clemson, while the repeat showed Colorado. A fresh stock
Colorado capture matched all label pixels and differed from the HD
capture in 12,793 logo pixels. The HD mark matches the artwork mapped
to school slot 21. The roster comparison is in `build/gs-compact-hash/`.

The ISO-only original-uniforms launcher was then exercised in Chromium at
1280 × 720 using the same Play Now selection sequence. Each of the 196
current-school emblems independently matched its source PNG and its native
capture's identity. The comparison used the artwork alone. The quick
opening browser capture landed on Penn, so Oregon State was repeated
with execution stopped at field 3960. The school order and disc slots
are recorded in `play-now-school-logos.csv`. This covers team selection.
Stadium paint, banners, scoreboards and uniforms have separate mappings.

The 101 historical Play Now entries reuse 35 of those school marks.
At 720p, the packaged launcher displayed the expected modern mark in all
101 positions. Each browser crop was classified against all 198 source
images. The expected slots came from a separate native run in which each
historical emblem matched the corresponding current-school crop pixel for
pixel. The 126 supplied school images in the repository also matched the
512 × 512 originals in the supplied library. Historical coverage is indexed
by selection frame in the same CSV.

The All Teams and Division 1A roster filters use 512 × 512 redraws of
the original crossed rings and pennant in slots 391 and 392. Both
replacements matched the ISO source and expected palette in the shipped
registry. A fresh Chrome ISO boot matched the previous 720p menu and
audio. That boot did not exercise the two filter selections.

The two unused school slots are consistent with their programs closing
in 2009. Both marks remain in the pack for game screens that reference
those slots. [Hofstra Athletics](https://gohofstra.com/news/2009/12/3/HOFSTRA_TO_END_INTERCOLLEGIATE_FOOTBALL_PROGRAM_TO_INVEST_IN_ACADEMIC_INITIATIVES.aspx)
and [Northeastern University](https://news.northeastern.edu/2009/11/23/football-3/).

To verify a built launcher's menu artwork, give the checker the US ISO,
the supplied PNG directory and the exact pack served by the launcher.

```sh
python3 scripts/check_ncaa_menu_registry.py games/ncaa11/disc.iso \
  "/path/to/fbs_logos_512" /path/to/public/team-art.n11gz
```

The checker reconstructs each original disc texture, follows the menu
group's hash bucket and compares the full source colors. It then checks
the selected scale, palette and replacement indices against the expected
artwork. The gameplay preview passed all 267 slot checks, including both
unused school slots, all 34 bowls, six team groups and both roster filters. Swapping the
Air Force source PNG with Akron's in a temporary library failed at slot 0.
The 720p tile-list preview also passed a fresh Chromium Play Now sweep.
All 196 selectable current schools and all 101 historical selections
matched their expected artwork. The screenshots and per-frame
classification results are under `build/hd-tile-lists/roster/`.

To compare the captured browser emblems against all 198 source PNGs and
check the school at each position, run the following from the project root.

```sh
python3 scripts/audit_ncaa_carousel_logos.py docs/hd/play-now-school-logos.csv \
  build/roster-visual-audit/browser build/roster-visual-audit/browser.csv \
  --box 10 42 372 270

python3 scripts/audit_ncaa_carousel_logos.py docs/hd/play-now-school-logos.csv \
  build/hd-historic-marks/browser build/hd-historic-marks/browser.csv \
  --box 10 42 372 270 --period Historical \
  --backdrop-captures build/roster-visual-audit/browser
```

The FCS marks use school initials in Barlow Condensed Bold Italic. The generator samples the school's original menu palette for the lettering and outlines. The Idaho mark was generated with the built-in image generator using the following prompt.

> Logo-brand. Generate an original fan-made Idaho Vandals alternate athletics mark for a classic football game. One strong slab-serif capital I in warm athletic gold, with a V-shaped notch in the base, thick near-black outline and a thin ivory outside keyline. Straight-on, flat two-dimensional team emblem, confident collegiate proportions. No other lettering, shadows or gradients. Center the entire isolated mark on transparent background. Designed to read at 32 pixels.

The private renderer pack can be rebuilt from the US game disc and the source
artwork in `assets/hd/`. The `logo-library/` directory contains the supplied
school and conference marks used by the inventories. The four bundled fonts
each have their own SIL Open Font License in `assets/hd/fonts/`. The custom
Gators start-screen image is in the repository root.

```sh
python3 scripts/build_ncaa_logo_registry.py games/ncaa11/disc.iso assets/hd/logo-library \
  team-art.n11gz renderer-coverage.csv --conflict-report field-exclusions.csv \
  --family-font assets/hd/fonts/ibmplexmono/IBMPlexMono-Medium.ttf
```

The `--family-font` option builds the original-uniform edition's Xbox Family
Play controller illustration. The
illustration is matched against `UIS_COMN.DAT` slot 63. It is enabled when
the Xbox prompt pack loads, independently of the school and field logo
settings.

The conference and bowl menu pack maps 22 conference marks, five
conference championship marks and 34 bowl marks in `UIS_TMLO.DAT`.
Nine conference marks use the supplied PNGs. The other 52 are original
badges drawn in Barlow Condensed Bold Italic with the game's event names.
The bowl badges also use pictograms tied to their events, such as an
orange, a cotton boll, and an Alamo arch. The Gator Bowl invitation and
the 2010 Dynasty Bowl Games menu provide 1280 × 720 in-game checks.
The 2010 postseason fixture lists 33 of the 34 mapped bowls. The
International Bowl replacement was verified against the packed texture.
Rebuild those PNGs with `python3 scripts/build_ncaa_event_marks.py
assets/hd/fonts/barlowcondensed/BarlowCondensed-BoldItalic.ttf` before building
the registry.
For the 2026 edition, the registry builder renders 32 original bowl badges,
a national championship badge and the American conference badge from
`SEASON_EVENTS` and `SEASON_BADGES`. These replace the matching historical
menu marks only for `--blue-bloods`. The International Bowl is outside the
Dynasty schedule and retains its existing badge. Verify the campus edition
with `check_ncaa_menu_registry.py` using both `--blue-bloods` and `--campus`.
The custom badges use 16-color display textures to keep the full pack
within the WebGPU storage budget. The EA Sports Classic badge and the
unidentified near-blank slot 332 retain their original art.

Package the result with `scripts/package_web.py --team-art team-art.n11gz` alongside the edition's branding, fonts, title art and controller prompts. The renderer hashes 16 texels to find candidates and compares all original RGBA texels against the current GS palette before drawing the replacement. Each menu mark has a 512 × 512 display texture. The pack also matches field-paint mip levels and the identified LSU and Oregon cloth banners. Identical source keys assigned conflicting artwork are omitted.

The field source audit found midfield paint and team flags for every school
on the 198-team roster. It also found wide textures for 90 FBS and 38 FCS
schools. The [wide field atlas inventory](field-wide-marks.csv) covers all
128 wide field records. Each row
with a source identifies a painted region. A numeric source selects the
conference menu slot, and `school` selects the team's mark. Coordinates are
in base texture pixels with exclusive right and bottom edges. The rotation
is counterclockwise in texture space.

An inspection of the base textures showed that the 30 previously ambiguous
keys belonged to shared conference marks and goal-line letters. The same
ACC field paint appears in NC State and Maryland. Cincinnati, Louisville,
UConn, West Virginia and Syracuse share a Big East mark. The game also
packs multiple independent images into one texture. Vanderbilt combines a
sideways SEC badge with a numbered star. Houston combines a school mark, a
goal-line glyph and a rotated Conference USA badge.

The builder replaces 95 regions in 91 wide textures, places each mark
inside its original cell, and generates all three mips from the revised
base image. Mixed textures use 256-color replacement palettes and retain
the neighboring graphics. The other 37 records retain the original game
art, including stadium lettering, field symbols and nearly blank planes.
The protected source keys are excluded from texture matching. Conference
art follows the conference painted in the game. Where the supplied library
lacks that mark, the field uses its matching custom menu badge.

The resulting pack has 2,173 texture keys. All 273 edited wide slot/mip
bindings resolve, all 111 original slot/mip bindings bypass replacement,
and the other 1,942 entries match the previous pack's original pixels,
replacement pixels, scale and group. No source color key has competing
replacements. The builder also excludes 30 blank or sparse keys from
the other assets. The Columbia and North Texas midfield placeholders each
have just 18 nontransparent pixels in a 256 × 256 texture. Their full
midfield marks at slots 453 and 395 retain all three replacement mips.

Run `scripts/match_ncaa_asset_captures.py <iso> --field-state <quick-save>`
to identify field mesh names that survive in EE memory. The audit checks
five relocated directory pointers against each disc record. It reports
every matching archive slot when the headers are identical. The kickoff
return and late-defense saves both contained LSU's midfield mesh at
`0x018eb5b0`. An older field save contained it at `0x018fab10`. Both
slots 146 and 376 matched, and the Game Modes save contained no matching
field mesh.

Use `--field-draw-capture <directory>` with a draw log and its
`PS2_CAPTURE_RGBA` textures to match all RGBA pixels and dimensions
against disc mips. The LSU replay's draw 22 uniquely matched slot 146.
Road to Glory draws 61 and 62 matched Vanderbilt's midfield and wide
marks, slots 221 and 781. Both stadiums used GS texture base `0x3aa2`
for the midfield mark, so that address alone cannot identify the school.
The wide inventory resolves shared marks by the artwork actually present in the texture.

A 1280 × 720 Chromium replay disabled only the three mip descriptors for
one mark at a time. At field 86342 the LSU midfield toggle changed 29,866
screen pixels. At field 53842 the Vanderbilt midfield and wide toggles
changed 359 and 1,825 screen pixels respectively. At Maryland, disabling
the ACC field mark changed 12,091 pixels in the pregame broadcast at
field 5190. The updated navy mark has a white outline for contrast on turf.
The same mark changed 1,003 pixels from the kickoff camera at field
6875. Repeat captures matched pixel for pixel in all four views. Captures
are in `build/gs-sample-mask/field-release/{field-tests,active-acc}/`.

The stadium audit found identical banner textures and palettes in the LSU
day and night meshes and in all three primary Oregon meshes. The registry
also replaces the Gators and SEC decals in both Florida lighting meshes
with 256 × 128 textures from the supplied logo library. Florida's audited
texture and palette pairs are 77/81 and 78/82 in `STADIUMS.DAT` slots 432
and 436.

The optional `--compact` build produces an `N11MARK2` pack that stores repeated 8 × 8 replacement tiles once
per image when the tile directory reduces memory use. The renderer reads
the same original palette indices and keeps the original comparison
textures in the linear layout. Both registry versions are supported.
The compact Xbox pilot used 46.0 MiB of registry data after decompression.
Two matching Apple M1 browser replays rendered identical 720p captures.
The compact path ran about 26% slower over the measured replay segment.
The release uses the linear layout and removes original or replacement
pixels with no live match, bringing the registry from 117.7 MiB to 113.5 MiB.

The standalone indexed team-art pack now enables the school logo setting
when packaged without the legacy 30-logo file. In three 720p Chrome
sweeps, the combined package and the indexed-only package each displayed
the expected 196 current and 101 historical selections. A third sweep
with school logos switched off supplied a stock image for each position.
Each indexed-only emblem matched its expected school and was closer to
the combined HD capture than to the stock capture on the pixels that
distinguished the controls. Chrome made no request for the legacy file
in the indexed-only run. Hofstra and Northeastern were verified in the
pack and were absent from the current-team carousel.

## Original presentation with 2026 field marks

Use the existing ISO-only web build with the updated shell. The first command
leaves the grass, turf and shared stadium surface alone. The second defaults
to original uniforms, chalkboard, menu text and PlayStation prompts. The two
art settings have separate preferences from the full HD edition. The default
field season remains 2010 if you omit the season option.

```sh
mkdir -p build/logos-2026
python3 scripts/build_ncaa_logo_registry.py games/ncaa11/disc.iso assets/hd/logo-library \
  build/logos-2026/team-art.n11gz build/logos-2026/coverage.csv \
  --conflict-report build/logos-2026/exclusions.csv --field-season 2026 --logos-only
python3 scripts/package_web.py --build build/web-ncaa11 --out build/launcher-2026 \
  --team-art build/logos-2026/team-art.n11gz --logos-only
python3 scripts/check_ncaa_field_registry.py games/ncaa11/disc.iso assets/hd/logo-library \
  build/logos-2026/team-art.n11gz build/logos-2026/exclusions.csv \
  build/logos-2026/fields.csv --field-season 2026
```

The [2026 football directory](https://fbschedules.com/college-football-team-schedules/)
and the [Pac-12](https://pac-12.com/news/2026/2/9/general-the-new-pac-12-announces-its-2026-football-schedule.aspx)
and [Mountain West](https://themw.com/news/2026/6/4/mw-announces-2026-football-schedule.aspx)
schedules inform the assignments in `scripts/ncaa_conferences.py`. Original
school IDs cover 129 of 138 FBS teams, including ten schools listed as FCS
in the game. Idaho moves to the Big Sky in the map. Nine names have no game
slot. The [football realignment summary](https://fbschedules.com/college-football-realignment-conference-changes-for-2026-take-effect-today/)
and [FCS changes](https://theanalyst.com/articles/fcs-conference-realignment-changes-2026-football-season)
inform the 67 FCS entries with disc slots. Two discontinued programs are
listed separately.

Of 42 changed conference cells, 33 have unique replacements. Bethune-Cookman, Cincinnati,
Connecticut, Louisville, Maryland, Northern Illinois, Syracuse, Texas State
and West Virginia share source textures with schools needing different
marks. Those textures keep their original pixels across all affected
schools. The menu conference categories, dynasty membership, schedules,
standings and save data remain on the original rules.

For the private Oregon at LSU replay, serve the two motion checkpoints
(`motion-possession.state` and `motion-return-card.ps2`) beside a test copy
of the player. Run the browser probe with an isolated Chromium profile.

```sh
PLAYABILITY_PCM_DIGEST=1 node scripts/probe_web_chalkboard.mjs \
  http://127.0.0.1:8799/ games/ncaa11/disc.iso build/logo-check 9398 stock-drive logos-drive
python3 scripts/check_ncaa_display_probe.py build/logo-check --logo-drive
```

The comparison checks the final emulated CPU cycle count, generated stereo
audio and pixel changes outside the midfield and banner areas at field
10740. The cadence report separately records playback gaps. A passing replay
comparison cannot certify console accuracy or gap-free live playback.

### 2026 featured jerseys and fields

Use the supplied disc and local logo library to build this optional edition.
The jersey toggle uses artwork group 4, so this edition excludes alternate
controller prompt packs. Keep checkpoints and memory cards outside public/.

```sh
d=build/season26
mkdir -p "$d"
python3 scripts/build_ncaa_logo_registry.py games/ncaa11/disc.iso assets/hd/logo-library \
  "$d/team-art.n11gz" "$d/coverage.csv" --field-season 2026 --logos-only --blue-bloods --campus \
  --conflict-report "$d/conflicts.csv"
python3 scripts/check_ncaa_field_registry.py games/ncaa11/disc.iso assets/hd/logo-library \
  "$d/team-art.n11gz" "$d/conflicts.csv" "$d/fields.csv" --field-season 2026 --blue-bloods --campus
python3 scripts/check_ncaa_menu_registry.py games/ncaa11/disc.iso assets/hd/logo-library \
  "$d/team-art.n11gz" --blue-bloods --campus
python3 scripts/package_web.py --build build/web-ncaa11 --out "$d/release" \
  --blue-bloods --team-art "$d/team-art.n11gz"
```

The campus edition enables 2026 uniforms by default. The first tier covers
17 programs and the second covers Georgia Tech, North Carolina, USF and
Washington. All 21 have 512×512 torso artwork and refreshed end-zone paint.
The 76 playable schools on the original FCS list have 256×256 home and
away torso textures. All 97 programs have 512×256 helmet textures.
The two jersey colors usually share the same helmet. Keep the fan
face-paint masks that the game colorizes separate from the 12 updated
face and clothing materials. Nine selected cloth banners and three
scoreboard ad atlases use the existing stadium material bindings.

The 71 original FCS marks missing from the supplied school PNG library
are restored from the local disc in school-marks/. Keep this directory
beside the pack for the checkers. It is unnecessary for deployment.
The campus pack reserves 512×512 menu textures and double-resolution
field marks for the two featured tiers. Other menu marks use 256×256
and other field marks use the original plane dimensions to stay within
the 128 MiB GPU table budget. The separate logos edition retains its
higher-resolution menu settings across all teams.

The material encoder preserves RGB when the GS alpha channel is zero.
This matters for shoulder panels and the jersey's separate number passes.
Three smaller versions per jersey keep colors consistent at a distance.
Alternates that reuse identical fabric can inherit the change. Notre Dame
keeps its unpainted midfield. The guide locates schools in the original lists.
It does not move teams in a career.

Add `season-drive` to the two drive arguments above to check that enabling
featured uniforms preserves the CPU endpoint and PCM. For two uniform views,
add `season-miami season-ole-miss` with a private Miami home entrance
checkpoint at field 6599 in miami.state and its card in miami.ps2.
The Clemson and Florida State scenes use acc.state at field 8539 and
acc.ps2. Harvard and Florida A&M use fcs.state at field 8099 and fcs.ps2.
All of these files are private replay fixtures.

[OpenTES3](https://github.com/Virtastic/OpenTES3) informed the split between
parallel CPU work and a single GPU submission path. The
[Halo browser port](https://github.com/GACWR/halo-ce-web-multiplayer/blob/main/docs/wasm-spike.md)
suggested rotating upload buffers. Compare PS2_UPLOAD_RING=1 and 3 on the
same replay. Three reduced write time without improving overall cadence,
so one remains the default. The [GTA III port](https://github.com/Antriksh1984/GTA3-WASM/blob/main/manual.md)
inspired the pending-save indicator and manual sync option. Sync only flushes
existing writes. Save in the game's own menu first.

#### Earlier 12-school browser checks

Chrome on Apple Metal, 1280×720, Oregon at LSU, fields 9840–10740.
The first three trials shared a browser process after loading two entrance
scenes. Each repeat started a new process with the same profile.

| Configuration | Mean fields/s | Audio underruns | Missing audio (ms) |
| --- | ---: | ---: | ---: |
| Original artwork | 59.99 | 0 | 0 |
| Custom logos | 60.00 | 0 | 0 |
| 2026 | 60.00 | 0 | 0 |
| 2026 repeat | 59.14 | 4 | 265.33 |
| 2026 repeat with 160 ms buffering | 59.66 | 3 | 126.67 |

All three initial configurations ended at 52,874,315,370 CPU cycles
and generated identical audio across 750,336 stereo frames. Only the
expected midfield and banner regions changed. With 80 ms buffering the
repeat fell to 49.09 fields/s across fields 9884–9944. Investigate first-use
stalls during that transition before changing the default audio latency.
Field submissions are not a count of distinct game animation frames.

#### Campus edition verification

The 124.7 MiB registry has 3,391 exact texture keys. The menu audit matched
267 entries. The field checker found artwork for all 198 roster schools,
102 end-zone planes, 12 fan materials, nine new banners and three ad atlases.
The uniform audit checked 42 featured jerseys and 152 original-list FCS
jerseys at four distances, with 97 helmet designs shared between the two
uniform choices. These checks establish source mapping and coverage. They
cannot certify that every patch, logo or uniform matches a 2026 photograph.

In the first expanded build Oregon at LSU ran at 47.67 fields/s. The
optimized shader checks all four live texels against the four reference
indices packed into one word. It retains the complete RGBA comparison.
The six entrance captures and the final drive image were pixel-identical
before and after this change.

The rebuilt release replayed fields 9840–10740 on Chrome with Apple Metal
after the entrance scenes. Original artwork averaged 59.86 fields/s,
logos and fields averaged 59.99, and the campus edition averaged 59.87
with a slowest 60-field window of 57.91. No missing PCM was reported in
those three runs. Each generated 750,336 stereo frames with the same SHA-256
and ended at 52,874,315,370 cycles. These are replay measurements with
a warmed browser process, not an all-game frame-rate guarantee.

A restart with the same profile and 80 ms buffering averaged 58.34
fields/s, with five underruns and 395.33 ms missing during playback.
The final frame still matched. First-use performance remains open.

The 2026 conference guide uses a separate 16 × 13 sheet of 96 px marks
indexed by the original menu slot. Its 198 marks stay outside the game
texture budget. The nine unavailable schools have no sprite. Set
`PLAYABILITY_GUIDE_PREVIEW=1` on a `season-drive` probe to capture the
second tier before launching the game.

For a longer trial, run the `season-minute` scenario in a fresh browser
process and check it with `--gameplay-cadence`. On the same M1, fields
9,840 through 13,440 averaged 58.52 fields/s at 720p. The slowest 60-field
window ran at 47.12 fields/s. Audio playback missed 1,472 ms (2.37%),
including 1,339 ms spent waiting for the buffer to refill. A trial that
compiled 293 functions ahead of play added roughly half a second to
startup without consistently improving audio, so it was removed.

### Featured uniform detail pass

The campus pack now includes HIPTHIGH material for Clemson, Florida State,
Georgia, Georgia Tech, LSU, Miami, Ole Miss, North Carolina, Oregon and
Tennessee. The 20 home and away entries use 15 distinct source planes.
The field audit checks all 80 lookups across the four levels. The artwork
directory has 3,451 keys and uses 127.1 MiB. Keep the original 256 × 256
pants resolution to fit the WebGPU buffer limit. The uniform switch controls
these textures together with the helmets and shirts.

Miami's orange home treatment draws on the [2001 tribute appearance](https://miamihurricanes.com/news/2026/10/24/no-1-miami-rolls-in-52-23-win-over-pitt).
The [Georgia Tech reveal](https://ramblinwreck.com/news/2026/06/30/georgia-tech-reveals-2026-27-under-armour-uniforms)
informed the wordmark, tapered shoulder bands and gold pants. The round
collar detail follows [Tennessee's white uniform reveal](https://utsports.com/news/2026/7/7/general-adidas-white-uniform-reveal).
Oregon's side panel takes inspiration from the
[track-themed design](https://goducks.com/news/2026/9/29/new-football-uniform-honors-origin-of-speed).
These treatments adapt the supplied texture layouts. Existing number
layers, player geometry and some equipment and supplier marks remain.

### USF home and road uniforms

Slots 479 and 478 share a light gold helmet with green decals.
The [USF vs. Tulane photo](https://ngscsports.com/wp-content/uploads/2026/11/resize-7.webp)
informs the home default. Green shoulders and pants match the body of the
shirt. A gold V-neck frames a small Bull U and narrow gold piping wraps the
sleeves. The road default follows the supplied photo of USF in white.
It pairs a white jersey and sleeves with dark green pants, a small collar
mark, dark chest details and light hip embroidery. The helmet is shared.
Alternate slots 480
and 481 keep their original uniforms wherever textures are distinct.

USF brings the pants total to 11 schools, 17 unique base textures and 88
lookups across the four levels. The campus registry now uses 127.4 MiB.
For the 720p preview run season-usf-home with the Oregon at USF checkpoint
at field 8139 and season-usf-road with USF at Miami at field 7039.

### Florida State home and road uniforms

The supplied home and road photos inform the two default jerseys. Slot 146
uses garnet with a light Kin mark. Slot 145 uses white with garnet trim.
The patterned V-neck, cuff stitching, shield and oval ACC patch are
simplified to fit the original chest and sleeve layout. Jersey numbers
still use the game's separate number layer.

The two slots use identical helmet and pants textures at every distance.
Both therefore receive the same gold shell, sharper two-tone spearheads
and garnet pants with a light hip emblem. For the 720p check, use
`season-fsu-home` with Oregon at Florida State (fsuhome.state at 6889,
fsuhome.ps2) and `season-fsu` with Florida State at Clemson (acc.state,
acc.ps2). The two captures stop at fields 7060 and 9000.

### Miami and Penn State

The Miami defaults use the supplied orange and white references, with
plain shoulder panels, narrow piping, sleeve and side stripes, white
home pants and green road pants. Penn State keeps the white center-striped
helmet, navy and white jerseys, and plain white pants as defaults.
The alternate adds white cuff trim to the navy shirt and a navy stripe to
the shared pants. Helmet numbers, facemask changes and sock overrides
are outside these texture replacements.

For a campus build, keep the generated penn-state.json beside team-art.n11gz
until packaging. The packager checks the artwork hash and embeds eight
texture redirects into the launcher. The setting switches the four jersey
and four pants levels in memory before the GPU upload. The alternate pants
use a 16-color palette. This pack has 3,463 keys and 18,472 bytes left
under the 128 MiB limit. The field check covers 96 pants lookups.

Use season-psu-home and season-psu-alt with psuhome.state at 7099 to
compare the same entrance frame. The road trials use season-psu-road
with psuroad.state at 6589 and season-miami-road with miamiroad.state
at 7709. Each uses its matching .ps2 card. These captures are private
test fixtures and do not ship with the player.

### School uniform colors

The five-school edition uses the existing tiled lookup path. Build the
registry with `--field-season 2026 --logos-only --blue-bloods --campus --compact`.
Keep penn-state.json and school-guide.png beside the generated registry
until packaging. The JSON binds each set of descriptor offsets to the
SHA-256 of its compressed pack. The launcher applies the chosen offsets
in memory before each upload. Settings persist in the browser.

* Ole Miss has independent jersey, helmet and pants selectors. The road
  number sheets follow the chosen accents. Alternate H1 uses red and white.
* UCF shares a helmet and pants between the black and white shirts. Select
  Black or Gold helmet / white pants before choosing the shirt in Play Now.
* TCU has a purple home jersey with black pants or a black jersey with
  purple pants. The white uniform is unchanged by that selection.
* Georgia uses red and white shirts with contrasting collars, light gray
  pants and a red stripe.
* Georgia Tech can use its primary slot even as the visiting team. Its
  primary selector offers charcoal, gold and white. Its secondary is white.

The supplied photos and diagrams guide the material designs. Numbers
still come from the roster. The build changes colors on five sets of
digit textures without replacing their shapes. The 96.7 MiB directory
contains 3,537 keys. The field audit compares the default planes and 134
alternate lookups against independently retrieved entries in that table.
Run tests/ncaa_uniform_sets_test.py for checks without the disc.
