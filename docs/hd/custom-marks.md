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
on the 198-team roster. It also found wide marks for 89 FBS and 38 FCS
schools. These are counts of source records by school. A stadium can use
different art, and shared source textures can prevent a replacement from
being assigned to a specific school. The optional field exclusions CSV lists
each omitted record, mip level, original GS alpha range and reason. The
builder compares decoded colors so a rearranged palette cannot hide a
conflict. It excludes 33 visible source keys with conflicting replacements
and 47 blank or nearly transparent source keys that could otherwise gain
visible artwork. The 720p browser checks include custom
Eastern Kentucky artwork in Play Now team selection.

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
