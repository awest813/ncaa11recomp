# NCAA 11 web display pilot

The optional display pack covers the live 128×128 menu and presentation marks in
`DATA/UIS_TMLO.DAT` slots 44 (LSU), 73 (Oregon), and 338 (SEC). LSU uses the
forward-facing Tiger Head in the 2026 football notes. Oregon uses the current
green Athletics O. SEC uses the roundel published on the conference site.
[LSU 2026 football notes](https://storage.googleapis.com/lsusports-net-prod/2026/09/02/ddoDBPVBsqgiYFcoJBFqqoktwPalHxkQcYNnztc3.pdf)
· [Oregon Athletics](https://goducks.com/)
· [SEC manual](https://www.secsports.com/manual)

In the web launcher, choose the ISO and open **Settings → Display → Modern
logos and HD menu pack** before pressing Play. Select the local
`build/hd-brand/display-pack-play-call/modern-logos.n11brand` file for the
three-logo pilot with capture-derived play-call art. The Game Modes version
is in `build/hd-brand/display-pack` and the logo-only pilot is in
`build/hd-brand/pack`.
The launcher checks the version header and file size before launch.
The base launcher remains ISO-only. The private display pack is separate from
public build artifacts and contains source texture fingerprints as complete
decoded RGBA references, plus the replacement pixels.

Supply each replacement logo as a transparent PNG. A 512×512 export is the
recommended size. The builder crops transparent margins, preserves the logo's
proportions, and fits it into the original mark's bounds on a 512×512 texture.
Keep vector masters when available.

### Supplied FBS logo library

The private library pack uses the supplied artwork for 29 schools
and the SEC. The original 19 school slots have game capture evidence,
and ten additional slots were identified from their decoded school marks. Other teams and conferences still use
their original textures.

```sh
python3 scripts/build_ncaa_brand_pack.py games/ncaa11/disc.iso build/fbs-library \
  --logo-library "/path/to/fbs_logos_512"
```

Package a private launcher with the logo library enabled by default.
Select your ISO and press Play. The **Supplied school and conference logos**
checkbox controls the bundled art. The separate display-pack picker
accepts a local override. **HD text, icons, and menu art from ISO** supplies
the menu textures. On desktop, set `PS2_HD_BRAND` to the pack's path.

```sh
python3 scripts/package_web.py --build build/web-ncaa11 --out build/private-ncaa11 \
  --private-logo-pack build/fbs-library/modern-logos.n11brand
```

The private build was checked in Chromium at 1280×720 on team select,
the SEC broadcast, the Oregon–LSU kickoff and return, and the defensive
play-call screen. The team-select checks include a live move from Oregon
to Oregon State. A cold boot of the ISO-only package loaded the library
pack alongside the ISO-derived HD UI with the audio worklet running.
See `build/hd-shared-ui/library-image-checks.json` and
`build/hd-shared-ui/library-release-check.json`.

The menu extension resamples the visible rows of the main and prompt text
atlases at 2×, the Cross, Circle, and Square 32×32 icons at 4×, and the 64×512
whistle at 2×. The source textures and alpha come from the Game Modes draw trace
at field 2200. The main atlas uses 184 verified source rows, and the prompt
atlas uses 96. The remaining rows can contain unrelated GS data. The original
glyph layout, sizes, and UV positions are preserved. The GS compares the live
RGBA values across each mapped source region before using a replacement.

## Generate a private pack

Supply transparent PNG source art. Omit `--ui-capture` for the logo-only format.
For the menu format, capture the Game Modes checkpoint with both the software
GS mirror and the RGBA capture option enabled. To include play-call art, capture
the Oregon–LSU play-call checkpoint in the same way and add
`--play-call-capture build/hd-brand/720-motion/hud-route/draw-9808` to the
builder command. Use a separate output directory for each version.

```sh
mkdir -p build/hd-brand/ui-wide
PS2_GS=both PS2_INTERP=1 PS2_CAPTURE=2200,build/hd-brand/ui-wide,1 \
  PS2_CAPTURE_TEXTURES=1 PS2_CAPTURE_RGBA=1 \
  build/native-ncaa11/ps2run games/ncaa11/disc.iso \
  --load-state build/hd-720p/wide-modes/modes.state \
  --memcard build/hd-720p/wide-modes/card.ps2 --widescreen --run 2

python3 scripts/build_ncaa_brand_pack.py games/ncaa11/disc.iso build/hd-brand/display-pack \
  --lsu build/hd-brand/art/lsu-modern.png \
  --oregon build/hd-brand/art/oregon-modern.png \
  --sec build/hd-brand/art/sec.png --ui-capture build/hd-brand/ui-wide
```

## Runtime coverage

The 1280×720 Chromium/WebGPU probe selects the real ISO and pack through file
inputs, restores private saves, and captures stock and modified frames. It
covers Game Modes, Oregon–LSU team select, the SEC rivalry broadcast, and an
Oregon–LSU kickoff and return with keyboard and right-stick input. Oregon's
yellow Alternate H3 and LSU's white Home set are visible during play. The
mapped 128×128 marks are used by the team selection and broadcast overlays.
The midfield mark and the marks baked into uniform and stadium materials are
separate assets.

The launcher probe accepts the display pack as its fifth argument. The private
test checkpoints are `brand-modes.state`, `brand-teams.state`,
`brand-wide-title.state`, and `brand-gameplay.state`. Each belongs to the
audited ISO. The SEC broadcast uses a card-free checkpoint and the other
states use their matching cards. The test server does not belong in a static
release.

The verified captures are in `build/hd-brand/browser-verified`. Use
`scripts/check_ncaa_display_probe.py` on that directory to check the
framebuffer size and compare the documented stock and modified regions. It
writes `display-validation.json` and `ui-detail.png`.

### Interlaced presentation

**Settings → Display → Interlaced video → Reduce motion ghosting** applies on
the next frame in direct WebGPU mode. It retains field averaging for small RGB
differences and fades out the previous field's contribution across moving
edges. The NCAA ISO launcher defaults to **Reduce motion ghosting**.
A saved interlace preference takes precedence. The filter runs during
presentation, after game rendering and before the optional edge antialiasing
pass.

The matched 1280×720 browser captures are in `build/hd-brand/720-motion/browser`.
The Game Modes captures stop at field 2270. All three Oregon–LSU return
captures restore the same private field-9194 checkpoint and stop at field
9200. `scripts/check_ncaa_display_probe.py --interlace` checks both scenes
against the current-field control and writes `motion-detail.png` and
`interlace-validation.json`. The adaptive filter retained the blend for all
397,075 low-difference pixels tested in the return and matched the current
field within one RGB value for all 115,117 high-difference pixels tested.

The refreshed ISO-only launcher uses this mode for new NCAA settings and
honors explicit interlace choices on reload. In Chromium at 2× internal
resolution and 1280×720 output, the later kickoff capture at field 9350 kept
field averaging within one RGB level for all 355,127 sampled low-difference
pixels. It recovered the latest field within one level for all 131,795
high-difference pixels. The matched Game Modes, play-call, text, and icon
checks also passed. See `build/web-motion-default/comparison.json` and
`build/web-motion-default/720p-motion-comparison.png`.

On Apple M1 with audio enabled, kickoff measured 43.43–43.66 fields/s in
Blend fields and 43.28–43.99 in the motion-aware mode at 1×. At 2× the
corresponding ranges were 28.86–29.10 and 29.12–29.73. The package also
passed the 480p kickoff and live resolution switching checks.

### Scoreboard and play calling

After the kickoff return, NCAA draws the scoreboard and defensive formation
text with the same 256×96 glyph region used by the Game Modes prompts. The
region matches exactly in the field-9804 GS trace. The existing 2× replacement
covers team labels, clock, down and distance, line-of-scrimmage text, and
player numbers in the formation. The Oregon panel draws archive slot 73.

The matched stock and HD captures at field 9808 are in
`build/hd-brand/720-motion/hud-route/browser`. Run
`scripts/check_ncaa_display_probe.py --scoreboard` on that directory. The
expanded pack uses a separate 128×128 glyph atlas for Next/Prev Page, Flip Play,
and other play-call labels. The source atlas and each new icon match across
the field-9804 and field-9808 traces. The player keeps the original texture
coordinates and uses 4× replacements only when the decoded texture matches.

| Asset | Field-9808 texture | Draw evidence |
|---|---|---|
| Play-call lettering | `tex_000454_1DDA_psm14.rgba` | Flip Play 470, Next/Prev Page 472 |
| R2 | `tex_000453_20EE_psm13.rgba` | Footer 462 |
| L2 | `tex_000455_20F6_psm13.rgba` | Footer 464 |
| Triangle | `tex_000458_210F_psm13.rgba` | Footer 467 |
| D-pad up/down | `tex_000464_2117_psm13.rgba` | Footer 473 |
| EA Sports scoreboard badge | `tex_000529_1E1D_psm13.rgba` | Scoreboard left 572 |

The expanded pack passed the 1280×720 WebGPU comparison at field 9808. See
`build/hd-brand/display-pack-play-call/browser/scoreboard-detail.png` and the
per-region checks from `scripts/check_ncaa_display_probe.py --play-call`.
Visible checks cover the footer labels, D-pad and R2, and scoreboard badge.
The lettered-prompt checks below cover L2 and Triangle in additional screens.

### Original UI assets on the ISO

`scripts/audit_ncaa_ui_sources.py` resolves and decodes 41 original textures
without loading the game. It verifies the raw RGBA pixels against both GS
traces and emits record offsets, sizes, and hashes. The regular Game Modes
lettering, scoreboard and menu prompts, and play-call lettering are `FNTS`
records in `DATA/UIS_FONT.DAT` slots 9, 2, and 0. The controller icons and
scoreboard badge are indexed MMAP images in `DATA/UIS_COMN.DAT`. The whistle
is `DATA/UIS_MMBG.DAT` slot 19.

The team-select title, Impact player labels, and stadium ranking text use `UIS_FONT`
slots 6 and 8 at field 4000. They share a 256×128 allocation shape with the
prompt font. The runtime compares each atlas across its own active rows
of 101, 127, or 96 pixels before applying its 2× texture.
The 720p comparison shows changes in those text areas and exact matches
in the logo regions and defensive play-call frame. Native team-select
captures verify the seven newly mapped school logos. See
`build/hd-team-select/team-image-check.json` and
`build/hd-team-select/logo-render-check.json`.

### Open-font heading preview

The pilot rasterizes Barlow Condensed Bold Italic capitals and digits
into the audited team-heading glyph cells at 2×. Glyph placement and
advance still come from the game. The alpha mask leaves the ISO source
fingerprint and other parts of the HD atlas intact. It contains only
newly rasterized glyphs and markers for pixels outside the replaced cells.
[Barlow license](https://github.com/google/fonts/blob/main/ofl/barlowcondensed/OFL.txt)

```sh
python3 scripts/build_ncaa_open_font.py games/ncaa11/disc.iso \
  /path/to/BarlowCondensed-BoldItalic.ttf build/team-heading.n11font
python3 scripts/package_web.py --build build/web-ncaa11 --out build/heading-preview \
  --heading-font build/team-heading.n11font
```

Enable **Display → Open-font team headings** in the preview launcher.
The 720p team-select comparison verifies changes to the header and
stadium ranking and exact matches in both logo areas and the controller
prompts. See `build/hd-open-heading/image-check.json`.

### Open-font scoreboard preview

An independent **Display → Open-font scoreboard numbers** setting uses
IBM Plex Mono Medium for digits and the colon in the audited slot 2
atlas. The scoreboard and numeric labels in the play-call screen share
that atlas and retain their original glyph positions and advances.
[IBM Plex license](https://github.com/IBM/plex/blob/master/LICENSE.txt)

```sh
python3 scripts/build_ncaa_open_font.py games/ncaa11/disc.iso \
  /path/to/IBMPlexMono-Medium.ttf build/score-digits.n11font --target scoreboard
python3 scripts/package_web.py --build build/web-ncaa11 --out build/score-preview \
  --score-font build/score-digits.n11font
```

The 720p comparison verifies changes to the score, clock, formation digits,
and player numbers. The team mark, alphabetical formation labels, and
controller prompts match the ISO HD pass pixel for pixel. See
`build/hd-open-score/image-check.json`.

### Lettered controller prompts

**Display → Xbox button prompts** enables generated 128×128 button icons.
The prompt
mapping follows the existing browser controls. A replaces Cross, B
replaces Circle, X replaces Square, Y replaces Triangle, LT replaces L2,
RT replaces R2, LB replaces L1, and RB replaces R1. The setting is independent
of the open-font choices and defaults on when the launcher includes the pack.
Saved choices take precedence. The icons use IBM Plex Mono Medium for their lettering.

The V3 pack adds redrawn D-pads for play-call and replay, left and right
stick icons, the clickable left stick, the camera arrow and ring, and
the View and Menu glyphs in the replay toolbar. Its title prompt also
works when the bundled custom title art is absent. All of these use the
game’s original icon slots and draw timing. V1 and V2 packs remain supported.
The 720p web comparison verifies View hides the replay toolbar and Menu
returns to Pause. A blocked V3 download matches a run with the prompt
setting disabled pixel for pixel. See `build/hd-button-audit/verification.json`.

Passing plays use separate 64×64 receiver markers. In Mascot Passing,
frame 60150 draws Circle, Triangle, and Square above the receivers in
draws 635–637. A second capture at field 12480 includes L1 and R1.
The V4 prompt builder accepts the five live texture captures and checks
their full RGBA hashes. It pairs them with gold-bordered B, Y, X, LB,
and RB markers. The GPU also checks the live palette before drawing the
replacement. The scoreboard and replay icons share this texture size.
Their existing candidates stay in the group.

```sh
python3 scripts/build_ncaa_controller_prompts.py /path/to/IBMPlexMono-Medium.ttf \
  build/xbox-receivers.n11pad --receiver-capture build/hd-receiver-audit/verified
```

```sh
python3 scripts/build_ncaa_controller_prompts.py \
  /path/to/IBMPlexMono-Medium.ttf build/lettered-prompts.n11pad
python3 scripts/package_web.py --build build/web-ncaa11 --out build/controller-preview \
  --controller-prompts build/lettered-prompts.n11pad
```

The matched 720p Game Modes and defensive play-call captures show A, B, X,
and RT in their expected positions. The sampled menu text, D-pad,
Flip Play label, and team logos are pixel-identical. At 720p the Arkansas–LSU
Pause screen shows Y Back, and Instant Replay shows LT in the replay
toolbar. The measured Back label and rewind artwork are pixel-identical.
See `build/hd-lettered-prompts/image-check.json` and
`build/hd-control-legend/pause-replay-check.json`.

The Controls panel previews the selected labels before Play. During play
the key legend and touch buttons follow the textures actually loaded. A
forced controller-pack download failure in Chromium restored the original
symbols on both surfaces, with the HD menu art still loaded.
See `build/hd-control-legend/legend-check.json`.

The replay trace matches L1 and R1 to `UIS_COMN` slots 9 and 11. At 720p,
the replay toolbar uses the generated LB and RB alongside LT and RT when
the lettered setting is enabled. Older six-icon packs still use the original
L1 and R1 labels. See `build/hd-control-legend/replay-audit/bumper-audit.json`.

**Display → HD text, icons, and menu art from ISO** is on by default.
The launcher reads the 41 audited records. The shared C++ loader
checks their hashes and upscales the mapped textures locally. The option can
be used with a logo-only pack.
A display pack that includes menu textures supplies its own art. The
launcher uses the stock textures if source verification fails.

The desktop WebGPU window uses the same loader for NCAA Football 11 USA.
Use `--no-hd-ui` for stock comparisons or `--hd-ui` for headless captures.
The `PS2_HD_UI` texture-file override is available for development.

### Replay toolbar and UI coverage

The default ISO-derived HD pass upscales ten additional replay records at
4×. These are the play and stop shapes, direction pad, stick labels,
camera arrows, ring, and panel corner. Source matching preserves the
game's draw order, color modulation, and button bindings.

```sh
python3 scripts/discover_ncaa_ui_images.py games/ncaa11/disc.iso \
  --capture menu build/hd-brand/ui-wide \
  --capture team-select build/web-presentation-pacing/team-audit \
  --capture play-call build/hd-brand/720-motion/hud-route/draw-9808 \
  --capture replay build/hd-control-legend/replay-audit \
  --capture dynasty build/hd-shoulder-prompts/modes/dynasty \
  --capture road-to-glory build/hd-shoulder-prompts/modes/road-to-glory \
  > build/ui-coverage.json
```

The inventory covers 3,498 records in 31 UI archives. It decodes 3,002
single-image records and matches 39 of those to these six captures.
The separate source audit verifies the font atlases. The open work includes
nested resources and wider coverage of team select, Dynasty, Road to Glory,
settings, save dialogs, and the gameplay HUD. A
decoded record without a capture match still needs a screen and draw assignment.

The 1280×720 replay comparison uses the same WebGPU frame before and after
the toolbar update. It verifies changes in the transport, stop, and stick
graphics, with an exact match in the sampled field region. See
`build/hd-shoulder-prompts/replay-verification.json`. A separate launcher
check verifies both lettered labels and the fallback to the original labels
when the controller pack fails to download.

### Team select, Dynasty, and Road to Glory

Thirteen further ISO-backed images add team-select rules, the tab outline,
the stadium icon, and title artwork. The same pass covers the Dynasty
confirmation panel background and frame, and the Road to Glory play-by-play
diagram, panel corner, and player marker. The source audit includes
native-alpha 4-bit images and the raw indexed Dynasty background. It
compares only the active source rectangle in textures whose allocated
stride or height is larger.

The six-screen font audit also finds the existing menu, prompt, and
team-rating atlases in the Dynasty confirmation dialog and the existing
play-call and prompt atlases on the Road to Glory summary. Those atlases
already receive HD sampling.

The browser comparisons use the same fields at 1280×720 with direct WebGPU.
The Dynasty confirmation dialog, Road to Glory field diagram, and
team-select dividers changed in their tested regions. The sampled
team logos and the exposed field at the left of the Road to Glory
panel match the previous HD pass pixel for pixel. See
`build/hd-mode-ui/visual-check.json` and `build/hd-mode-ui/mode-ui-comparison.png`.

### Arkansas and LSU uniform pilot

In the web launcher, open **Settings → Display → HD uniform and field pack** and
choose the locally generated pack before pressing Play. The matching
uniforms are Arkansas red and LSU white in the Arkansas–LSU rivalry replay.
The optional pack uses the local ISO and contains the original source
fingerprints and 2× atlases for jerseys, pants, and helmets.

```sh
python3 scripts/build_ncaa_uniform_pack.py games/ncaa11/disc.iso \
  build/arkansas-lsu.n11unif 25 233
python3 scripts/audit_ncaa_uniform_captures.py games/ncaa11/disc.iso \
  build/hd-control-legend/replay-audit 25 233
```

The texture matcher checks every pixel of each live base-level texture,
including its palette alpha. It uses the higher-resolution art when the
game chooses mip level zero. Other mip levels, UVs, and draw settings
follow the game's data, including when the renderer blends adjacent levels.
The desktop GPU path accepts the same file via `PS2_HD_UNIFORMS`.

In the 1280×720 WebGPU replay, the wide shot matches the original frame
pixel for pixel. The close-up changes the uniform detail while the sampled
grass and Xbox prompts match. The optional pack reduced throughput in
the 2× internal-resolution replay runs on the M1 test machine. The
close-up measured about 19 fields per second with the pack and 22 with
the original textures. These are short replay samples with audio disabled.
See `build/hd-uniform-materials/browser-verification.json`.

Uniform lookups can now skip draws whose mip selection stays above level
zero. In the native 60-field wide replay, 16,260 distant setups skipped
the lookup and 60 uniform match jobs remained. The corresponding wide
and zoomed native frames match the previous uniform renderer pixel for
pixel. GPU timestamps over the same 15 wide replay fields put the
texture-matching passes at 192 ms before and 28 ms after. See
`build/hd-uniform-lod/native-verification.json` and
`build/hd-uniform-lod/native-profile.json`.

The rebuilt 1280×720 browser preview also matches both previous replay
frames pixel for pixel. It skips 15,979 distant setups in the wide shot
and 12,294 in the close-up run. See
`build/hd-uniform-lod/browser-verification.json`.

### Uniform accessories in play

Version 3 uniform packs can include face masks, helmet and decal
atlases, socks, and jersey numbers. Each base texture must match the
entire live RGBA atlas and palette before its 2× version is used. The
number atlas exporter enlarges each 64×128 cell separately so the
filter does not pull in the next number. The GPU sampler preserves the
game’s region clamp and uses the original lower mips for accessory draws.
The existing body and field textures retain their previous behavior.

```sh
python3 scripts/build_ncaa_uniform_pack.py games/ncaa11/disc.iso \
  build/arkansas-lsu-accessories.n11unif --field \
  --accessories build/ncaa11-uniform-2x.zip --evidence arkansas-lsu-palettes.json 25 233
python3 scripts/build_ncaa_uniform_pack.py games/ncaa11/disc.iso \
  build/oregon-lsu-accessories.n11unif --field \
  --accessories build/ncaa11-uniform-2x.zip --evidence oregon-lsu-palettes.json 355 233
```

Both packs load through **Settings → Display → HD uniform and field
pack**. The V1 and V2 pack formats are still accepted. The new atlases
are optional per-matchup packs. The archive-wide exports remain the
source for additional team and uniform coverage.

The 720p WebGPU comparisons include Oregon–LSU kickoff, and two
Arkansas–LSU replay views. One uses a saved close-up camera position to
compare the same LSU jersey number. The sampled grass regions are pixel
identical in all three comparisons. See
`build/hd-uniform-accessories/browser-verification.json`.

### Repeating field textures

```sh
python3 scripts/discover_ncaa_ui_images.py games/ncaa11/disc.iso \
  --container DATA/FLDDATA.DAT \
  --capture replay build/hd-control-legend/replay-audit > build/field-audit.json
```

The Arkansas–LSU replay matches the field marking textures in
`FLDDATA.DAT` slots 75–78 and 79–84 across all ten live RGBA mip planes.
The renderer keeps the original mip selection and blend. Each HD level
requires an exact live match, along with the matching base level, and
uses the draw's repeat or clamp settings for every filter tap.

```sh
python3 scripts/build_ncaa_uniform_pack.py games/ncaa11/disc.iso \
  build/arkansas-lsu-field.n11unif --field 25 233
```

Choose the combined pack in **Settings → Display → HD uniform and field
pack**. Omit the two uniform slot numbers to generate a field-only pack.
The older uniform-only packs still work. See
`build/hd-field-pilot/verified-field-mips.json` for the exact draw captures
and live source hashes.

The field archive catalog covers 1,425 slots. Its 31 MMAP records contain
115 texture planes, all exported locally at 2×. The remaining records
include 1,373 SMF records and 21 empty slots. The 720p replay currently
uses ten of the upscaled planes. The export includes the longer field
atlases, which still need GS upload and draw mappings.

```sh
python3 scripts/audit_ncaa_field_records.py games/ncaa11/disc.iso \
  --upscale-dir build/all-field-2x > build/all-field-2x.json
```

See `build/hd-field-pilot/browser-verification.json` for the paired 720p
field checks. The sampled LSU jersey matches the field-only control
pixel for pixel.

### Complete uniform archive export

The 2× uniform exporter reads the material table immediately following
the MMAP names. Each 12-byte entry declares the palette count, mip
count, first image index, and first palette index. The exporter checks
that these ranges cover the record. The complete export includes
33,690 indexed planes across 1,200 nonempty records and 38,430 color
variants, including nameplates and helmet pride decals. Each plane has
its source index fingerprint, original palette references and 2× PNGs.
In-game packs use the material types supported by the renderer.

```sh
python3 scripts/export_ncaa_uniform_hd.py games/ncaa11/disc.iso build/ncaa11-uniform-2x.zip
```

The earlier capture-based companion color archive adds 16,434 material planes across 747
standard-layout uniform records. Its 29,880 palette assignments include
face masks, helmet decals, socks, and jersey numbers. The Arkansas–LSU
and Oregon–LSU captures establish which palette positions that layout
uses. The export requires exact pixel matches from at least two records
for each material and palette pair. It retains each observed number
palette where the captures leave more than one possibility. The 9,164
unique PNGs passed ZIP integrity and RGBA size checks. The companion
archive is an offline asset library for building future in-game packs.

```sh
python3 scripts/expand_ncaa_uniform_palettes.py build/ncaa11-uniform-2x.zip \
  build/ncaa11-uniform-color-expansion.zip arkansas-lsu-palettes.json oregon-lsu-palettes.json
```

To build a matchup pack directly from the ISO, select its uniform slots.
The following command uses the Ole Miss navy and Tulane green records.
The pack uses native GS alpha and filters coverage within each atlas cell.

```sh
python3 scripts/build_ncaa_uniform_pack.py games/ncaa11/disc.iso \
  build/olemiss-tulane.n11unif --iso-accessories --field 349 445
```

### HD main menu lettering

The main menu option text uses `UIS_FONT.DAT` slot 9, confirmed against
the GS texture drawn on the live menu. The 2× mask uses IBM Plex Sans
Condensed Medium and fits the letters to the game’s existing glyph
positions. The menu retains its highlight, logos, and Xbox footer prompts.
The launcher enables **HD menu lettering** when the release bundles the
mask. The ISO-based letters also work when the mask download fails.

```sh
python3 scripts/build_ncaa_open_font.py games/ncaa11/disc.iso \
  /path/to/IBMPlexSansCondensed-Medium.ttf build/menu-lettering.n11font --target menu
python3 scripts/package_web.py --build build/web-ncaa11 --out build/local-menu-preview \
  --menu-font build/menu-lettering.n11font
```

### Supplied HD start menu

The title artwork and Start prompt use `UIS_FE.DAT` slots 36 and 14.
The full-pixel GS comparison identifies both layers at the Press Start
screen. The optional private title pack replaces the art with the
supplied Gators image and adds a generated Xbox Menu button prompt
when Xbox prompts are active. The game supplies the live input,
prompt timing, and copyright line. The 720p prompt uses a larger label
on a light outlined panel for legibility against the textured background.

```sh
python3 scripts/build_ncaa_title_pack.py 'NCAA Football 11 Gators Quarterback.png' \
  /path/to/IBMPlexMono-Medium.ttf build/start-menu.n11title
python3 scripts/package_web.py --build build/web-ncaa11 --out build/local-title-preview \
  --title-pack build/start-menu.n11title --controller-prompts build/lettered-prompts.n11pad
```

The local preview was checked in WebGPU at 1280×720. It shows the
custom art and Xbox prompt, enters the game menu on Enter, and restores
ISO-derived art if the title pack cannot load. See
`build/hd-start-menu/browser-verification.json`.

The original twelve native records produced the same 3,969,024-byte
texture buffer as the browser. Native menu and play-call frames match the staged browser
artwork pixel for pixel at 1× and 2×. With one source byte changed, the
runner uses the stock textures and reproduces the stock menu frame
exactly. The logo-only combination and V3 display pack precedence also
match their previous frames.

The initial Chromium comparison on Apple M1 produced the same 3,969,024 bytes with the shared
C++ loader as with the previous browser implementation. Median preparation
time across six local ISO runs dropped from 52.30 ms to 10.59 ms. This
measures asset preparation at launch. Four stock and HD Game Modes and
play-call captures at 720p matched the previous build pixel for pixel.

The native WebGPU window reported a 1280×720 drawable with 2× rendering
and reached field 10740 in the defensive replay. This single window run
averaged 22.88 fields/s across the reported samples. Keyboard focus and
an OS window screenshot were unavailable during that run. The native
frame captures and logs are in `build/hd-native-iso`.

The play-call atlas has 125 source rows in its 128-row GS allocation.
The renderer verifies the original 125 rows and samples the live texture
for the remaining three, preserving the game's UV layout.

Stock and ISO HD captures at 1280×720 with 1× internal resolution are in
`build/hd-iso-ui/browser`. Run `scripts/check_ncaa_display_probe.py --iso-ui`
on that directory. The checks cover menu and formation text, scoreboard
digits, controller icons, the whistle, and play-call prompts. The sampled
school marks and field pixels match stock exactly. The packaged launcher
also boots a local ISO and prepares the texture payload with audio disabled
for the graphics check.

### 720p rendering cost

Choose **Internal resolution → HD rendering (2×)** and **Output resolution →
720p** to render both axes at twice the game's sample density before scanout.
The tested Game Modes and play-call checkpoints produce a 1280×896 GS image
at that setting, presented on the 1280×720 surface. Original resolution
(1×) is the default.

At 2× and 3×, sprite coverage now tests the actual fractional sample location
while preserving the point-sampling phase where the original pixel is
covered. The 1×, 2× and 3× coverage tests pass. The previous renderer fails
the fractional-edge cases at 2× and 3×. The matched Game Modes and play-call
checkpoints retain their exact prior pixels after the fix.

Draws in a single batch can share an HD texture match when their source
texture and palette state agree. The 2× play-call checkpoint used 1,217
decode dispatches after this change versus 1,247 before, and the image
matched pixel for pixel.

The matched Chromium 2× captures verify the ISO-derived UI at 720p output.
The sampled logos match stock exactly. In the sampled field rectangle,
four pixels differ by one RGB level. The packaged ISO-only launcher also
retained the 2× setting across reload.

A four-field native kickoff profile over fields 9220–9223 recorded 93.58 ms
of raster dispatches at 1× and 162.71 ms at 2×. Texture decode measured
52.06 ms and 70.90 ms respectively. These GPU pass totals come from the
instrumented headless run.

One Chromium/WebGPU run on Apple M1 measured fields 9230–9350 from the same
kickoff return at 1280×720. These are short-route measurements. Each trial
uses the normal field blend and the same direct presentation mode.

| Internal resolution | Display pack | Fields/s | 95th-percentile frame callback gap |
|---|---|---:|---:|
| 1× | Off | 31.80 | 38.09 ms |
| 2× | Off | 21.76 | 56.11 ms |
| 2× | V3 | 18.91 | 66.34 ms |

The probe and `scripts/check_ncaa_display_probe.py --return-timing` write
the source timings and summary under
`build/hd-brand/display-pack-play-call/timing-confirmed`. An earlier mixed
test batch lost its CDP connection in the final trial. A standalone retry
and the dedicated three-trial run both finished. The launcher keeps 1× as its
default while live 2× rendering remains below the NTSC field rate.

A 720p defensive-drive pair at 1× internal resolution with audio running
averaged 43.18 fields/s with stock artwork and 41.64 with the ISO UI option.
The worklet reported 69 and 78 underruns respectively across fields 9840–10740.
The ISO UI option is opt-in. The single paired run is recorded in
`build/hd-iso-ui/gameplay/gameplay-cadence.json`.

A 2× run over the same field interval at 720p output averaged 28.51 fields/s
with stock artwork and 23.72 with ISO UI. The worklet reported 133 and 161
underruns. Both reached field 10740. The timing is a single pair on Apple M1.
See `build/hd-sprite-coverage/gameplay/gameplay-cadence.json`.

The mapping registry records the verified school logo and uniform associations
with source slots and trace evidence. [Asset registry](pilot-asset-mappings.csv)

### High-resolution line coverage

At 2× and 3×, GS lines now step and round on the finer render grid. The
previous shader expanded each rounded GS pixel into a block of samples,
which produced stair-step edges. Half-pixel ties on the finer grid use
the original 12.4 endpoints and exact integer remainders. GPU line shading
also preserves equal endpoint color channels exactly at all scales. The
old weighted sum could darken a constant channel by one level.

The native regression exercises both line directions, horizontal and vertical
lines, scissor clipping, fractional coordinates and lines shorter than one
GS pixel. The Game Modes, play-call and defensive-drive captures are
pixel-identical to the prior renderer at 1× and 2×. In the old shader the
tests find a flat-color mismatch at 1× and extra covered samples at 2×/3×.

On Apple M1, two headless 2× kickoff trials measured 40.21–40.32 ms per
field with 16×16 raster tiles and 38.63–38.64 ms with 8×8 tiles. The defensive
checkpoint measured 21.81–23.03 and 21.32–21.61 ms respectively. These trials
use fenced native rendering with stock art. Five separate kickoff captures
with ISO HD art enabled match pixel for pixel at both tile sizes. A 50%
texture decode coverage threshold produced overlapping results on the 8×8
defensive trials.
The native timing logs are in `build/hd-raster-2x`.

The four 1280×720 browser runs used 2× internal resolution, ISO HD UI, and
active audio throughout the defensive-drive timing window. With 16×16 tiles
they reached 24.57 and 22.25 fields/s, with 148 and 192 audio underruns. With
8×8 tiles they reached 23.68 and 23.54 fields/s, with 158 and 155 underruns.
The two timing ranges overlap, so the default remains 16×16. The final
gameplay poses varied between repetitions at the same submitted field, including
between the two 8×8 runs. See `build/hd-raster-2x/browser-tile-comparison.json`.

The four matched 720p Game Modes and play-call captures reproduce the previous
browser build pixel for pixel, including with ISO HD text and icons. The local
release also boots directly from the ISO and passes the live 720p and 480p
output checks. See `build/hd-raster-2x/ui` and
`build/hd-raster-2x/release-check.json`.

### HD texture matching cost

The GPU now checks distributed texels to discard mismatched HD candidates
before reading the full source. Every surviving candidate still requires an
exact comparison against the live GS texture and palette. The raster shader
checks the match result when it loads a draw setup, before sampling the
original texture.

Two native runs in each mode used 2× internal resolution and the original
ISO-derived HD art. The timing windows wait for GPU completion.

| Saved route and field interval | Previous ms/field | Updated ms/field |
| --- | ---: | ---: |
| Game Modes, 2210–2266 | 16.10–16.55 | 12.84–13.67 |
| Kickoff, 9210–9345 | 46.40–49.84 | 40.81–40.87 |
| Defensive drive, 9870–10050 | 28.64–28.81 | 26.60–26.66 |

The matched captures for these three routes are pixel-identical. Six
additional 2× menu and play-call captures also match across stock art,
logo-only plus ISO UI, and the V3 display pack. Keeping an ordinary decoded
texture alongside each candidate match increased dispatch counts and yielded
overlapping kickoff timings. That variant was discarded.

`gs_hd_match_test` checks 64-, 128-, and 256-invocation workgroups. A test
texture that agrees at every early probe but differs elsewhere still uses
the original GS texture. A deliberately incomplete prefix-only shader
fails that case. A difference outside the original image rectangle still
permits its upscale. Native replay and test evidence is in
`build/hd-decode-fallback`.

Across four Chromium runs at 720p output with 2× rendering, ISO HD art and
audio running, the defensive drive went from 26.05–26.24 to
26.49–26.55 fields/s. The slowest 60-field window improved from
22.34–22.64 to 23.34–23.38 fields/s. The audio worklet recorded
151 underruns in each previous run and 145–147 in the updated runs.
Four matched 720p Game Modes and play-call images reproduce the previous
release exactly. The packaged build also passes ISO-only boot and both
live output sizes. See `build/hd-decode-fallback/browser-drive-summary.json`
and `build/hd-decode-fallback/release-check.json`.

The separate 120-field browser kickoff return improved from 21.60–21.74 to
23.04–23.05 fields/s with the same display settings. Audio underruns dropped
from 24–25 to 21. All four screenshots at the submitted field 9350 match
exactly. See `build/hd-decode-fallback/browser-kickoff-summary.json`.

### Raster bounds and audio pacing

The GPU raster shader now uses the host's scissor-clipped primitive bounds
for scissor rejection. This removes duplicate setup loads and per-sample
checks. On Apple M1, the 2× native kickoff window improved from 41.01–41.02
to 40.42 ms per field, and the defensive window from 26.59–26.70 to
26.23–26.25 ms. These are two fenced runs per variant with ISO HD art.
Early depth checks, deferred texture interpolation, and earlier scan-mask
rejection slowed the tested kickoff replay and were left out.

If browser audio stops consuming PCM for 150 ms while the queue is above
its target, emulation resumes pacing from the wall clock. When the worklet
processes audio again, it discards the stale queue and fades in after a
fresh prebuffer. The AudioWorklet test verifies the recovery across the
32-bit PCM counter wrap.

The packaged 720p launcher was tested with a PCM consumer that stopped
advancing its read counter. The previous release stopped at field 5 with
99 ms of queued PCM. The updated build reached field 47 during the same
observation interval and reached field 171 after attaching the real
worklet. A separate kickoff recovery advanced from field 9199 to 9222
without a consumer, then reached 9349 with 91,286 non-silent output frames
after the worklet reattached. Underruns still occurred during the drive.
See `build/hd-triangle-work/audio-control.json` and
`build/hd-triangle-work/audio-candidate.json`, plus
`build/hd-triangle-work/audio-kickoff-recovery.json`.

Eight matched native Game Modes and gameplay captures are pixel-identical
at the tested 1×, 2× and 3× scales. The strict cold ISO boot also reproduced
fields 1800, 3600 and 5400 exactly against the previous fidelity samples
with no compiled dispatch misses. See
`build/hd-triangle-work/captures.log` and
`build/hd-triangle-work/cold-route/comparison.json`.

At 720p, the four browser Game Modes and play-call captures and the
kickoff frame at field 9350 match the previous release pixel for pixel.
The single kickoff timing run averaged 23.56 fields/s and logged
20 worklet underruns. The packaged launcher boots from a local ISO and
passes the live 720p and 480p output checks.

### Batched texture decodes

Texture decode jobs with the same texel count now share a compute dispatch
within the raster batch. Each job keeps its own source setup and output
allocation. HD candidates share a separate dispatch and one workgroup
still verifies each candidate group against the complete original source.
Both passes finish before raster sampling starts.

The cross-batch reuse trial discarded cached data after VRAM writes and
kept CLUT slots separate. It saved zero dispatches on the tested kickoff and
defensive replays and was discarded.

| Native 2× ISO HD route | Previous time | Batched time | Previous decode and match dispatches | Batched dispatches |
| --- | ---: | ---: | ---: | ---: |
| Kickoff, fields 9210–9345 | 40.38–40.42 ms/field | 38.07–38.12 ms/field | 83,541 | 12,135 |
| Defensive drive, fields 9870–10050 | 26.25–26.32 ms/field | 24.55–24.57 ms/field | 68,384 | 10,332 |

The dispatch counts cover each complete replay, and the measured field
intervals wait for GPU completion. The revised texture tests cover separate
sources in equal-size jobs and HD matches with differing results in adjacent
workgroups. See `build/hd-texture-reuse/batch-bench.log` and
`build/hd-texture-reuse/tests.log`.

Two Chromium runs per build used 720p output, 2× rendering, ISO HD art,
and active audio on Apple M1. Kickoff improved from 23.41–23.55 to
24.87–24.89 fields/s, with 20 underruns per control run and 21 per updated
run. The defensive drive improved from 27.10–27.12 to 32.67–32.73 fields/s.
Its slowest 60-field window went from 23.24–23.47 to 24.36–24.41 fields/s,
and worklet underruns fell from 137 to 111 in both pairs.

Four browser kickoff frames at field 9350 and four browser Game Modes
and play-call frames matched the previous build exactly. The native
capture set includes 1×, 2×, and 3×, three art configurations, and the
strict cold-boot fidelity samples at fields 1800, 3600, and 5400. All
matched their previous pixels. The repackaged launcher passes ISO-only
boot and the 720p and 480p display checks. See
`build/hd-texture-reuse/browser-comparison.json`,
`build/hd-texture-reuse/cold-route/comparison.json`, and
`build/hd-texture-reuse/release-check.json`.

### HD texture filtering

Verified HD replacements now honor the draw's GS point or linear filter
selection. Linear filtering uses the active artwork rectangle, so texels
from padding beyond a font atlas cannot bleed into its edge. When a draw
uses texture alpha, the filter interpolates premultiplied color before
returning straight RGB. RGB-only draws interpolate the RGB values directly.

The match test covers both alpha modes on the same pair of colored texels.
The previous nearest-only HD sampler fails this check. Stock Game Modes
and play-call captures match pixel for pixel at 1× and 2×.

Checking replacement matches before mip sampling avoids adding the HD
filter to each mip sample. The final 2× timings on Apple M1 were
38.03–38.04 ms/field on the kickoff replay and 24.47–24.48 on the
defensive replay. The controls measured 37.87–38.10 and 24.53–24.55
respectively over the same intervals. The earlier per-mip check slowed
both replays and was discarded. See `build/hd-art-filter/float-bench.log`.

The 1280×720 browser captures with ISO HD text and icons pass the same
region checks for text, buttons, and the scoreboard. The captured stock
Game Modes, play-call, and kickoff images match the previous release. The
audio-enabled kickoff pair measured 24.86 fields/s before and 24.66 after,
with 21 worklet underruns in each run. The 5,400-field strict native cold
route reproduced all three existing fidelity samples exactly.

The ISO-only package passes cold launch and the live 720p and 480p output
checks. See `build/hd-art-filter/browser-comparison.json`,
`build/hd-art-filter/720p-detail.png`, and
`build/hd-art-filter/release-check.json`.

### Preserving coverage when reducing the output

WebGPU presentation now averages the source pixels covered by each output
pixel along a minified axis. At 2× internal resolution, for example, the
1280×896 source needs a vertical reduction for 1280×720 output. The new
filter accounts for all rows that intersect each output row. The footprint
is bounded at three source texels per axis, which covers the tested NCAA
720p and 480p modes.

A ROM-free WebGPU test compared the actual shader with an independent
coverage calculation. For an alternating 896-row pattern reduced to 720
rows, the previous shader missed by up to 47 RGB levels. The area sampler
stays within one level. It also passed the two-axis and mixed-axis cases,
and the integer-magnification control was exact. See
`build/hd-scanout/filter-math.json`.

The desktop Game Modes replay opened a 1280×720 drawable with 2×
rendering and HD art from the ISO. Its two logged intervals reached 61.6
and 59.7 fields/s. This is a short menu sample. See
`build/hd-scanout/window/run.log`.

Chromium Game Modes and play-call captures passed the 720p lettering,
icon, and scoreboard checks at 1×, 2×, and 3×. All four 1× captures
matched the previous build pixel for pixel. The 3× kickoff replay also
reached field 9350 at 854×480. See `build/hd-scanout/browser-comparison.json`
and `build/hd-scanout/720p-detail.png`.

On Apple M1, the two audio-enabled 2× kickoff runs each measured 24.47
fields/s. The controls measured 24.22 and 24.65 over fields 9230–9350.
Each pair had one run with 20 worklet underruns and one with 21. The
ISO-only package passes cold launch and switching between 720p and
480p. See `build/hd-scanout/release-check.json`.

### Triangle and sprite raster pipelines

GPU timestamps over 30 kickoff fields at 2× on Apple M1 attributed 33.43
of 36.83 ms per field to the raster pass. The largest batches starting
with triangles accounted for most of that time. One mixed batch starting
with a sprite averaged 9.99 ms.
See `build/hd-raster-hot/kickoff.tsv`.

The host now selects a shader specialization for triangle-only and
sprite-only batches. Both use the same coverage, shading, and storage
code as the general pipeline. Mixed batches keep their existing primitive
order. The raster loop also rejects out-of-bounds pixels before loading a
primitive's state. The software-reference test compares every VRAM byte
after overlapping sprite, triangle, and sprite draws at equal depth.

On the same Apple M1, Chromium kickoff with 2× rendering, 720p output,
and active audio improved from 24.24–24.48 to 25.50–25.96 fields/s over
fields 9230–9350. The controls had 21 worklet underruns in each run and the
updated runs had 21 and 22. Sustained gameplay and audio still need work.

The 900-field defensive drive improved from 31.94–31.99 to 33.69–33.95
fields/s. Worklet underruns went from 119–122 to 115–116. The two browser
control replays produced different player animation poses at the final
field, so the browser drive result measures cadence. The fixed kickoff
and menu views are used for browser pixel comparison. In the native runner,
the strict compiled-EE replay loads field 9803 and advances to 10740 with
the same recorded inputs. Its final image matches the control byte for byte.
See `build/hd-raster-hot/native-drive.log`.

All 12 stock and ISO HD Game Modes and play-call comparisons at 720p
matched at 1×, 2×, and 3×. The kickoff comparisons were also exact. All 46
selected graphics and web tests passed, and the packaged launcher passed
cold ISO boot and live 720p and 480p switching. See
`build/hd-raster-hot/comparison.json` and
`build/hd-raster-hot/release-check.json`.

### Format-specific gameplay raster pipelines

The kickoff replay writes a 32-bit GS color buffer and a swizzled 16-bit
depth buffer (PSMCT32 and PSMZ16S). The renderer can now compile those
layouts into the triangle-only and mixed raster pipelines. The existing
batch key fixes both layouts for every draw in each dispatch. This avoids
format selection in the hot path while preserving target addresses,
depth saturation, framebuffer masks, and per-pixel draw order.

Native timings at 2× on Apple M1, with ISO HD art enabled and GPU
completion included, use two runs per build in ABBA order.

| Replay interval | Previous time | Format-specific time |
| --- | ---: | ---: |
| Kickoff, fields 9210–9345 | 37.68–38.41 ms/field | 33.23–33.43 ms/field |
| Defensive drive, fields 9870–10050 | 24.97–25.20 ms/field | 22.18–22.25 ms/field |

Moving depth rejection before attribute interpolation was tested separately.
It increased 2× kickoff time from 38.34–38.46 to 40.05–40.15 ms/field and
2× drive time from 24.58–24.99 to 26.03–26.31 ms/field. That experiment
was reverted. See `build/hd-raster-format/timing.log` and
`build/hd-early-depth/timing.log`.

The strict native defensive-drive capture at field 10740 matches the
control byte for byte. A cold compiled-EE run also reproduces all three
earlier stock frames at 1800, 3600, and 5400, with no missed EE addresses
and the exact original card contents. All 46 selected graphics and web
tests pass, including whole-VRAM software comparisons for the specialized
triangle and mixed paths. See `build/hd-raster-format/native-drive.log`,
`build/hd-raster-format/cold-route/comparison.json`, and
`build/hd-raster-format/tests.log`.

Chromium at 1280×720 with 2× rendering and active audio advanced the
kickoff replay at 26.26 fields/s in both updated runs. The prior package
measured 23.19–23.67 fields/s in the same test session. Worklet underruns
were 20 in each control and 20–21 in the updated runs. All four kickoff
captures at field 9350 are pixel-identical.

The 900-field defensive drive measured 25.93–29.11 fields/s with the new
build and 23.22–25.83 in the controls. Audio underruns measured 131–139
and 135–174 respectively. All twelve 720p Game Modes and play-call
comparisons against the previous package matched across 1×, 2×, and 3×.
The ISO-only launcher passed cold boot and live 720p/480p switching.
A single kickoff pass at 1× measured 31.87 fields/s at 720p and 34.08
at 480p, with 16 and 12 worklet underruns. Sustained original-speed play
and uninterrupted audio remain open. See `build/hd-raster-format/comparison.json`,
`build/hd-raster-format/release-check.json`, and
`build/hd-raster-format/lower-output.log`.

### Paused display settings

Opening Settings during solo play stops execution at a dispatch boundary.
Quick saves and loads still run on the emulation thread. The audio worklet
fades out and discards queued PCM while paused, then waits for fresh audio
on resume. Hosted rooms keep running.

The Chromium kickoff replay held the emulated and displayed fields while
switching from 1280×720 to 854×480 and back. The game image returned to the
same pixels in the visible area on both direct WebGPU and the 2D canvas
copy path. A quick save made during the pause was restored to its saved
field. The ordinary 720p kickoff capture at field 9350 still matched the
prior build byte for byte. See `build/web-settings-pause/frame-comparison.json`,
`build/web-settings-pause/gpu-pause-check.json`, and
`build/web-settings-pause/kickoff-normal.sha256`.

### Shared field sampling during output reduction

When two interlaced fields are available and the output reduces either
axis, the WebGPU presenter computes the coverage coordinates and weights
once for both fields. It retains their independent color sums for
motion detection. The regular pipeline handles single-field output and
magnification.

A Chromium WebGPU fixture on Apple M1 compared 32 geometry and filter
combinations, including 480p, 720p, mixed-axis scaling, and optional Smooth
edges. All pixels matched. The GPU timings sample the presentation pass.

| Source and output | Settings | Previous time | Shared sampling |
| --- | --- | ---: | ---: |
| 1280×896 to 1280×720 | Reduce motion ghosting | 0.641 ms | 0.444 ms |
| 1280×896 to 1280×720 | Reduce motion ghosting, Smooth edges | 6.184 ms | 4.108 ms |
| 1920×1344 to 1280×720 | Reduce motion ghosting | 0.879 ms | 0.628 ms |
| 1920×1344 to 854×480 | Reduce motion ghosting, Smooth edges | 5.493 ms | 3.950 ms |

The 12 kickoff captures at field 9350 also matched pixel for pixel across
the control and updated build, as did four stock and HD Game Modes and
play-call captures at 3×. The controller Settings chord paused the kickoff
replay while switching to 480p and back. The visible game image returned
to the same pixels. The ISO-only package cold-booted in Chromium and kept
the selected output height and interlace setting after reload.

The full replay at 1× and 720p measured
35.06–39.36 fields/s in the control and 35.96–38.71 in the update. The 2×
runs without Smooth edges measured 27.32–29.04 and 24.88–27.56 fields/s
respectively. A separate session measured 27.81–28.21 in the control and
28.11–28.35 in the update at the same settings. These runs establish the
presentation-pass savings, with inconclusive whole-game throughput and
audio underruns still present. All 88 CTests passed.

See `build/hd-paired-scanout/measurements.json`,
`build/hd-paired-scanout/browser-comparison.json`,
`build/hd-paired-scanout/release-check.json`, and `build/hd-paired-scanout/tests.log`.

### HD texture matching

The WebGPU matcher uses the probe results to select candidates for the
full texture comparison. When one candidate survives, the full pass
samples its source directly. When several survive, the matcher walks the
remaining bits. Each candidate still needs an exact RGBA match across its
active rows.

Apple M1 native WebGPU timestamps for the 13-logo library at 2× showed
the following median durations across two control and two updated runs.

| Match pass | Control | Updated |
| --- | ---: | ---: |
| Team select, 19 textures | 1.393–1.409 ms | 0.886–1.039 ms |
| Play-call, 49 textures | 0.837–0.838 ms | 0.372–0.373 ms |

Both native replay frames were pixel-identical across all four runs.
The 64-, 128-, and 256-lane tests cover surviving candidates at different
slots, mismatches outside the initial probes, and the active rows of
the play-call atlas. All 88 CTests passed.

Four branded 720p Chromium frames matched the previous build at the
same output settings. The ISO-only package cold-booted from a local ISO
with the private logo pack, ISO HD artwork, and the audio worklet active.
The 1× defensive replay measured 50.15–52.51 fields/s in the control
and 50.37–52.40 in the update. The short runs showed overlapping
throughput and audio underruns in both builds. The live drive varied
between repeats, so its final frame was excluded from the pixel checks.

See `build/hd-match-survivors/native-comparison.json` and
`build/hd-match-survivors/browser-comparison.json` for the profiles and
`build/hd-match-survivors/tests.log` for regression results.

### Uniform export speed and ISO field markings

The uniform exporter uses up to four worker processes by default. Set
`--jobs 1` for a serial build or pass slot numbers to rebuild specific
uniforms. For example, to export slots 355 and 233 into a new ZIP:

```sh
tools/bin/python3 scripts/export_ncaa_uniform_hd.py games/ncaa11/disc.iso matchup.zip 355 233
```

On the development Mac, exporting slots 24–47 into a fresh ZIP took
4.34 seconds with one worker and 1.40 seconds with four. Every file,
including the manifest, had the same SHA-256 across both runs. The
ISO matchup builder also reads accessory texture planes directly.
Oregon–LSU and Ole Miss–Tulane pack builds took about 0.52 seconds each,
down from about 0.70 seconds, with byte-identical output.

On the WebGPU launcher, **HD field markings from ISO** defaults to on.
The launcher checks the source hash and builds two 2× markings across
ten mip levels. A uniform-only pack keeps these markings. A pack with its own field art takes precedence. In a 1280×720
Arkansas–LSU replay, the automatic and manually loaded copies produced
identical frames. Switching the markings off changed 46,246 pixels.

### ISO-only uniform presets

In launcher settings, **HD uniforms from ISO** offers Arkansas red / LSU Home,
Oregon Alternate H3 / LSU Home, and Ole Miss navy / Tulane green. Choose
the corresponding uniforms in the game. The launcher remembers the preset,
verifies the two source records, and builds 2× body, helmet, number, and
accessory textures before boot. A custom texture pack overrides the preset.

The resampler uses Lanczos-3 on premultiplied colors, constrains accessory
alpha to neighboring values, and filters each jersey number cell independently.
All 24 Arkansas–LSU, 23 Oregon–LSU, and 25 Ole Miss–Tulane source atlases
matched the offline pack builder byte for byte. With Xbox prompts and HD field
markings enabled for both sides of each comparison, the full presets changed
3,470 pixels in the Arkansas–LSU replay at frame 86340 and
2,835 in the Oregon–LSU kickoff at frame 9200. Both used 1280×720.
The body-only Arkansas preset showed no pixel change at that wide replay frame.

### Independent uniform choices

The launcher now has two independent selectors in **HD uniforms from ISO**.
Choose zero, one, or two of the 20 mapped variants from Arkansas, LSU,
Oklahoma State, Ole Miss, Oregon, Pittsburgh, and Tulane. Both selectors
offer the same variants. Existing saved matchup presets populate both
selectors on reload. The chosen records enable matching graphics for the
uniforms selected inside the game.

The original texture bytes for every variant matched the offline pack
builder. All 190 distinct pairs fit the renderer's eight-candidate limit
in every texture group. At frame 9200 of the Oregon–LSU kickoff, selecting
Oregon Alternate H3 and LSU Home reproduced the previous preset pixel for
pixel at 1280×720. With Pittsburgh Home in the first selector and Oregon
Alternate H3 in the second, the same replay differed from its original
uniform control by 1,606 pixels. That replay exercises Oregon on the field.

### FBS school and uniform index

Both uniform pickers now offer the full 120-school FBS list from the
2010 game. Pick a school, then the uniform selected in the game's own menu.
The launcher defaults each selected school to Home. Existing stored slot
IDs still select the corresponding school and variant.

The disc's STRMDATA.DB links TUNI.TOID to MCRD.MCDI for school cards
(MCTp zero), and TMOC.TGID identifies FBS membership and its conference
ID. TUNI.UFID joins to UNIF.UFID and indexes UNIFORM.DAT. TUNI.TUCO
codes 0–5 correspond to Home, Away, Alternate H1, A2, H3, and A4 in
the six Oregon menu captures. The database assigns 383 uniforms, including
120 home and 120 away uniforms. Arkansas slot 26 remains a separate legacy
art selection based on its decoded texture. It has no TUNI assignment.

Regenerate the [FBS uniform index](fbs-uniform-index.csv) with
`tools/bin/python3 scripts/audit_ncaa_uniform_index.py games/ncaa11/disc.iso`.
Use `--format launcher` for the embedded record metadata. Every source
atlas for all 383 choices and the legacy record matched the offline pack
builder. Every two-record combination fits the renderer's eight-candidate
limit. The 720p Oregon–LSU kickoff reproduced the previous picker frame
pixel for pixel with Xbox prompts active.

### HD edition with original uniforms

Add `--original-uniforms` to the web packager alongside the logo, font,
controller, and title packs. This edition enables HD menu lettering, headings,
score digits, Xbox prompts, title and chalkboard art, and field markings on
first launch. It ignores uniform selections and external uniform packs. The
renderer receives a field-only pack, so it uses the game's original jersey,
helmet, leg, number, and accessory textures. The edition stores its display
preferences separately from the ordinary launcher's art settings.

The Xbox replay artwork uses **LS** with a downward chevron for a left
stick click. The touch buttons and keyboard guide use View, Menu, LS, and
RS while Xbox prompts are active. Touch face-button colors follow the
in-game ABXY artwork. In a 1280×720 Arkansas–LSU replay at frame 86340,
the change affected 392 pixels inside the stick-click prompt.
