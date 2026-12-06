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
