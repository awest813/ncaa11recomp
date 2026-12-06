# NCAA 11 web display pilot

The current HD gameplay preview boots from the US PS2 ISO with 720p
widescreen, Xbox prompts and packaged artwork enabled by default. Its
roster pack covers 198 school menu marks, including 72 custom alternates.
The pilot instructions below describe earlier, individually loaded packs.

### Initial three-logo pilot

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

The packaged 2,204-texture edition was measured in Chromium on Apple M1
over kickoff fields 9210–9345, with the audio worklet active. The first
line uses the default internal resolution. The numbers are submitted PS2
fields per second over this replay segment.

| Output | Internal resolution | HD field textures | Fields/s | Audio underruns |
| --- | --- | --- | ---: | ---: |
| 720p | 1× | On | 35.09 | 14 |
| 720p | 2× | On | 21.32–21.59 | 25–27 |
| 720p | 2× | Off | 23.06 | 24 |
| 480p | 1× | On | 34.83 | 17 |
| 480p | 2× | On | 21.65 | 24 |

Changing the output resolution kept throughput within the measured range
at each internal resolution. At 2×, enabling the field and stadium art
increased the number of field texture match jobs from 48,969 to 127,791.
The browser still loaded the school logos and Xbox prompts in the field-off
trial. A separate native timestamp check with stock textures put the 2×
raster passes at about 32 ms per field, which makes the raster workload a
larger target than the final output scaling step. Raw runs are in
`build/hd-720-performance/`.

The NTSC target is 60000/1001 submitted fields per second. Loop profiling
at 720p attributed a median 62% of render-loop wall time at 1× and 72% at
2× to the previous-presentation wait in the sampled kickoff windows.
That timing can include GPU backpressure. An earlier audio catch-up
trial improved the short 1× kickoff from 34.03–34.06 to 35.07–35.27
fields/s with identical final captures. Over the longer defensive drive,
it measured 39.56–39.64 versus 39.43–39.44 and provided little sustained
gain. The release retains the original wait policy. Two native shader
trials that removed redundant perspective interpolation or vectorized
trilinear blending also matched the reference frames, with overlapping
GPU timings at 1× and 2×. The shader is unchanged. See
`build/hd-720-performance/loop-report.json` and
`build/hd-perspective-interpolation/` for the profiles.

The native SDL launcher opened a focused 1280 × 720 WebGPU window with
the full team artwork registry, ISO HD UI, and a 48 kHz stereo device.
At 1× the kickoff and scripted defensive-drive runs measured median
one-second windows of 41.1 and 45.2 fields/s. Lighter windows reached the
NTSC cadence. At 2× the corresponding medians were 25.9 and 25.3 fields/s.
No SDL queue writes failed or were dropped by the host, and the queue did
run low during the heavy scenes.

The GPU-fenced headless worker probe with the same registry reached
60.3–61.4 fields/s over the mixed kickoff interval at 1×. Starting from a
checkpoint after both defensive inputs, the same probe measured
45.9–47.7 fields/s at 16 × 16 tiles and 45.8 fields/s at 8 × 8 tiles.
These measurements exclude window presentation and audio pacing. A
two-texel registry lookup filter also produced identical kickoff captures
at both scales, with a 0.03–0.04 ms reduction in the match pass. The
release keeps its original tile size and lookup. Logs and the local
defensive-drive checkpoint are in `build/native-720-cadence/`.

### Chained palette loads

The palette loader now assigns each GPU lane two fixed entries and keeps
their values in registers across consecutive loads. Each destination
palette still gets its own snapshot, including entries carried forward
from earlier loads. The GPU test covers all 512 entries across a wrapped
8-bit linear load, a 16-bit bank update and a partial 32-bit load.

In two Apple M1 GPU timestamp runs per build, the median palette time
fell from 1.53 to 1.36 ms per active-defense field at 1×. The native
GPU-fenced comparisons measured 21.10 versus 21.43 ms per field after
warmup. Both runs produced byte-identical gameplay save states, and both
used the 2,204-entry HD artwork registry. The larger work remains raster
time, approximately 15 ms per field in the same profile. Logs are under
`build/gs-active-drive/`.

The 1280 × 720 Chromium runs used the original-uniforms edition, loaded
all 2,204 artwork keys and advanced through the same 300-field active
drive. The palette candidate measured 34.4–35.6 fields/s with 33–34 audio
underruns. The current package measured 34.2–36.2 fields/s with 31–34
underruns. One 720p capture from each build matched exactly. The earlier
captures differed within the same build as well, so the screenshots do
not establish full browser pixel parity. The candidate package remains
staged locally. Browser results are in `build/gs-active-drive/browser/`.

The [NBA Street V3 port](https://github.com/recomp-code/street-recomp-v3)
uses PCSX2 graphics on desktop and Play!'s WebGL2 renderer in its
experimental browser build. The [SSX 3 port](https://github.com/andersfischernielsen/ssx3-decomp)
captures typed draws before rasterization and keeps its GS path available
as a reference. For NCAA 11, the existing GS capture can measure a
hardware backend on a fixed workload before making changes to the live
renderer. A scoped native draw pilot should also compare its pixels and
artwork against the current 720p output.

The local PCSX2 Metal backend completed a replay of an existing NCAA
stadium capture and produced nine 640 × 448 frames. Comparing the same
frames with the PCSX2 software backend yielded 8.9% exact RGB pixels and
86.4–86.8% within three values per RGB channel. The mean absolute
per-channel difference was 1.44 on a 0–255 scale. This is a graphics-only
reference using the captured game textures. It does not measure the
launcher, HD package or audio. The first pass did not yield a reliable
GPU timing counter. See `build/gs-active-drive/reference-pixel-diff.json`.

Three active-defense fields contain 143,442 triangles with the same
PSMCT32 color and PSMZ16S depth layouts. The largest state family has
47,790 textured, fogged, modulated triangles with no alpha test, blend,
destination-alpha test or framebuffer mask. That family gives a concrete
starting point for a specialized WebGPU draw path. Count GPU time in
eligible complete batches before changing the renderer. Primitive count
alone does not establish a time saving. Raw draw states are in
`build/gs-active-drive/draw-census/`.

The fully opaque specialization applied to only 10 of 2,419 triangle
batches on the active drive. The broader fog pipeline accepts both
textured and untextured triangles in the same batch. Every draw needs
fog and no destination-alpha test. Textured draws need MODULATE. The
pipeline keeps the original depth tests, alpha tests, blending, masks
and draw order. It selected 609 of the 2,419 batches.

Across 28 GPU-timestamped fields, the same 84 eligible batches took a
median 3.82–3.85 ms per field with the specialized pipeline versus
3.99–4.02 ms in the controls. Native whole-field timings were 20.86
versus 21.01 ms, and the full save state matched byte for byte. The
independent fog checks cover fractional fog with both the stock shader
and neutral MODULATE in the specialized path. The pilot can be enabled
with `PS2_RASTER_FOG_MODULATE=1`. Logs are in `build/gs-fog-modulate/`.

In Chrome at 1280 × 720 with the full HD pack and active audio, a warm-up
run followed by a reversed-order comparison measured 40.46–40.96 fields/s
with specialization versus 39.75–39.83 fields/s for the same binary with
the option disabled. Audio underruns remained at 27–28 versus 26–27.
The warmed control screenshots matched each other exactly. The
specialized captures differed from that control in 624–1,930 pixels
of 921,600, with a maximum difference of 8–14 values in one RGB channel.
The option remains off by default pending browser parity. See
`build/gs-fog-modulate/browser-repeat/report.json`.

A separate shader compiled out line and point handling from mixed
triangle-and-sprite batches. It selected 188 batches and preserved the
same checkpoint. Whole-field time was 21.04 ms for both builds, so the
mixed specialization was removed. See `build/gs-triangle-sprite/`.

[DMC Recomp's audit](https://github.com/awest813/DMC-Recomp/blob/main/docs/PERFORMANCE_AUDIT.md)
identifies GS span rejection as a software-renderer optimization and live
register caching as an EE opportunity. The current NCAA 11 timings put
GPU raster work ahead of those CPU paths. The
[San Andreas fork](https://github.com/awest813/sagtarecomp/commit/8552b185e0)
provides a separate audio-pacing comparison once field throughput is
sustained. The [BT3 port](https://github.com/awest813/BT3-Recomp-web)
shows how to keep gameplay hooks and optional presentation packs behind
a host interface.

### Indexed artwork matching

The indexed artwork matcher reads the 16 source texels on separate GPU
lanes and combines them in the registry's original hash order. It scans
past entries with the wrong hash, dimensions or artwork group before
broadcasting a candidate. The full source comparison still runs before
any school, menu or field texture can be replaced.

With the full 2,204-key pack on Apple M1, parallel probes reduced median
matching work from 2.67–2.68 to 2.52–2.54 ms per active-defense field.
Warm native cadence moved from 20.95 to 20.74 ms per field. Compact bucket
scanning measured 2.50–2.51 ms per field in its separate combination
trial, with more variation in total GPU time. Both changes produced a
byte-identical gameplay checkpoint. The fixture verifies a varied probe
order, an unrelated entry in the same bucket, and a colliding candidate
rejected only by its full texture comparison. See
`build/gs-parallel-hash/` and `build/gs-compact-hash/`.

The 720p Chromium comparison used the same build and all 2,204 artwork
keys with audio active. Parallel runs measured 34.15 and 40.26 fields/s.
Serial controls measured 39.37 and 39.71 fields/s after warmup. The
slower parallel run recorded three consecutive 50-field windows close
to 30 fields/s, while its first two windows stayed above 41. During one
of those slow seconds, the render loop spent 698 ms waiting for the
previous presentation callback and 302 ms in render work. The result
does not establish a browser gain, so parallel probes remain opt-in
with `PS2_PARALLEL_TEXTURE_HASH=1`. The captures also varied within the
serial runs. The same 624-pixel difference seen in the earlier fog
comparison appeared in this integer-only comparison with fog
specialization disabled, so this replay alone cannot attribute that
difference to a shader change. Browser timings and source captures are
in `build/gs-compact-hash/browser/`.

### Triangle coverage before draw-state loading

On the M1 defensive-drive trace, triangle-only PSMCT32/PSMZ16S dispatches
averaged 12.54 ms per field. Several batches put over 1,000 triangles in
just five to eight screen tiles. The triangle-only shader now tests the
original edge equations and their inclusive-edge flags before loading the
primitive's draw settings or consulting the texture replacement descriptor.
It reuses those same edge values for interpolation. Mixed draws keep their
original order of operations.

Two warmed native profiles reduced median triangle-pass time from
12.26 ms to 11.69–11.73 ms per field. Total profiled GPU time fell from
20.50–20.51 ms to 19.93–19.97 ms. The game checkpoint matched byte for byte.
A separate trial that moved just the depth test earlier increased total
profiled GPU time to 20.61–20.62 ms and was discarded. Eight matched
native captures were pixel-identical using the same renderer build with
only the shader substituted. The captures cover Game Modes and kickoff at
1×, 2× and 3×, and the defensive drive at 1× and 2×.

At 1280×720 with active audio and all 2,204 artwork keys, four warmed
Chromium trials compared the two shaders in the same WebAssembly build.
The baseline submitted 41.87–41.89 fields/s and the candidate submitted
43.00–44.11. Distinct fields observed at browser refreshes measured
41.05–41.46/s and 41.47–42.57/s, respectively. Audio still lacked
samples for 24.0–24.4% of worklet output with the candidate, compared
with 26.0–26.2% at baseline. The final browser screenshots vary even
among baseline captures, so the timing trial cannot establish pixel
equivalence. The native profiles, browser measurements and screenshots
are in `build/gs-coverage-setup/`.

### Small triangles and shared edges

The defensive drive submits about 29,321 primitives per field. At 1× some
triangles have bounds containing one to four sample positions, all outside
the triangle. The host now tests these positions using the GS inclusive
edge flags before adding a triangle to a tile's work list. It only makes
this decision for short edges whose 12.4 products are exact in float.

An earlier version dropped empty primitives before assembling the draw
batch. The kickoff replay issued 11,318 texture decode dispatches
instead of 11,452 and its capture changed in 404 pixels. Keeping the complete batch and skipping only the
empty tile entries restored exact Game Modes, kickoff and defensive-drive
captures. The active-drive checkpoint also matched byte for byte.

Across 28 profiled drive fields, average tile-list entries fell from 52,557
to 48,035 with identical primitive counts. Median total GPU time went
from 19.93–19.96 to 19.50–19.54 ms per field on the M1. See
`build/gs-small-spans/` for the profiles and matched captures.

A separate test draws 256 triangles with fractional offsets, shared
diagonals, both winding orders, scissor clipping and degenerate edges.
Its independent integer coverage oracle found a missed sample at 3×,
where converting thirds to native pixel coordinates rounded a point off
its shared edge. The shader now tests 3× coverage on the scaled sample
grid and retains the original interpolation. The oracle passes at all
three internal scales. At 3× the Game Modes capture matched exactly and
the kickoff capture changed in 176 of 2,580,480 pixels. Only the synthetic
triangles have an independent per-sample reference in this comparison.

Two warmed packaged Chromium runs at 1280×720 submitted 43.16 and
43.81 fields/s, versus 43.51 and 44.00 for the preceding package. Fields
observed at refresh varied from 32.37 to 43.52/s in the candidate.
Missing audio samples ranged from 22.6% to 27.9%. The native GPU saving
did not yield a measurable browser speedup in this replay.

### Smaller tiles for dense triangle batches

During the defensive drive, a few thousand player-model triangles can
occupy only a handful of ordinary 16×16 tiles. Each tile has one GPU
workgroup that traverses its primitive list in draw order. At native
internal resolution, the first adaptive version used 4×4 tiles for triangle-only
PSMCT32/PSMZ16S batches with at least 512 primitives and a bounding box
of at most 32,768 pixels. The shading, coverage, and depth tests are shared
with the regular pipeline. An explicit `PS2_RASTER_TILE` selection keeps
its fixed tile size. Use `PS2_DENSE_TILE=0` for a same-build comparison.

With 2,204 artwork keys on the M1, the affected batches averaged 14,020
triangles per profiled defensive field. Their GPU time was 4.03–4.04 ms
using 4×4 tiles and 6.22 ms in a separate 8×8 trial. Median GPU time
across all passes was 17.65–17.67 ms with 4×4 tiles, 19.84–19.86 ms
with 8×8 tiles, and 19.45–19.52 ms at baseline. The game checkpoint
matched in all three variants. Native Game Modes, kickoff, and drive
captures also matched at 1×. The dense coverage test verifies pixel
ownership with overlapping draws and an independent integer oracle.
Profiles and captures are in `build/gs-dense-tiles/`.

In two warmed Chromium trials at 1280×720, enabling the smaller tiles
raised submitted fields from 43.83–43.95/s to 48.63–49.12/s. Distinct
fields observed at a browser refresh varied from 41.10 to 46.52/s with
the change and 42.51 to 43.36/s in controls. The AudioWorklet lacked
samples for 14.0–15.8% of output, down from 23.0–23.7%. A cold launch
confirmed the packaged default selected the new pipeline. The final
native build also matched complete kickoff and defensive-drive
checkpoints with the option enabled and disabled.

A separate 300-field browser capture measured 1.19 GB across 930
`GPUQueue.writeBuffer` calls. The calls occupied 3.29 ms per field on
the calling thread, including 2.65 ms per field in writes of at least
1 MiB. This measures synchronous API time and excludes subsequent GPU
work. The recorded `setPipeline`, `setBindGroup`, and dispatch calls
together occupied about 0.06 ms per field. See
`build/gs-dense-tiles/api/report.json`.

### Geometry upload experiments

The same 720p Chromium build ran two warmed trials per configuration
over fields 9938–10238 of the defensive drive. Splitting writes of at
least 1 MiB into 256 KiB or 768 KiB pieces produced 48.44–48.47 fields/s.
Direct writes reached 49.29–49.36 fields/s in the paired controls.

Another trial used four reusable mapped buffers to stage large writes,
with direct uploads when all suitable buffers were busy. Staging served
129–131 transfers and fell back on 166–169. It reduced time inside the
large-write hook, but throughput measured 48.94–49.07 fields/s against
49.25–49.53 for direct uploads. The launcher keeps direct writes.

Over a separate 60-field window, consecutive large uploads to the same
buffer shared 214.6 MB of overlapping address ranges. No entire aligned
128-byte block matched at its previous offset. A dirty-block comparison
at that granularity would add CPU work without reducing those writes.
See `build/gs-upload-chunks/api/report.json` and `build/gs-upload-map/api/report.json`.

A ten-field capture from the packaged launcher traced the GS draw
parameter offsets back to their primitive records. Those records accounted
for 32,650,912 of 36,086,480 bytes in the large uploads (90.5%). Of
291,516 triangles, 172,108 (59.0%) began with both trailing vertices
from the preceding triangle in strip order. The comparison checked
packed position, color, fog and STQ bits. Depth and edge ownership remain
per-primitive and were outside the reuse count. This identifies a smaller
upload representation worth testing while preserving the original
interpolation inputs. See `build/gs-upload-geometry/api/report.json`.

A renderer prototype indexed six original 32-bit words per vertex
(X, Y, color, S, T and Q) against the preceding triangle. Each triangle
retained its own draw settings, scissor-clipped bounds, reciprocal area,
fog, depth and edge flags. For the 4×4-tile pipeline, a 12-word header
and an indexed vertex pool replaced the 28-word record.

The verification build reconstructed and compared all 28 original
words for every packed triangle in two 180-field replays. Geometry bytes
fell 22.04% across 1,567,356 defensive-drive triangles and 22.80% across
3,236,352 kickoff triangles. Both checkpoints matched with the format
enabled and disabled. Game Modes, kickoff and drive images matched at
1×. Total native GPU time measured 17.65 ms per profiled field versus
17.66–17.72 ms with the original layout. Raw logs and the verification
build are in `build/gs-indexed-verts/`.

In warmed 720p Chromium runs, indexing reduced total GPU uploads by 7.9%
over the same 300 fields (1,116 MB versus 1,212 MB). Game progression
fell from 49.18–49.59 to 48.39–48.44 fields/s. The browser observed more
distinct fields at refresh with indexing (45.65–46.18/s versus
38.53–39.34/s), but the fraction of missing audio increased from
14.1–14.2% to 15.4–16.0%. The local preview retains the original
geometry format. The experimental host and shader sources are saved
alongside the captures.

### Two-pixel tiles for dense player geometry

With the original vertex records, a 2×2 workgroup over the existing
dense-batch selection reduced median GPU time from 17.66–17.70 to
15.63 ms per defensive field on the M1. Enlarging the eligible screen
area fourfold raised GPU time to 21.85–21.87 ms with 2×2 tiles. The
32,768-pixel area limit stays in place. All four combinations of tile
size and area limit produced the same gameplay checkpoint.

The host sizes tile scratch space to the batch's scissor-clipped
bounds and translates its local tile indices back to GS coordinates
for the raster dispatch. This avoids reserving a 1024×1024 tile grid
for a 2×2 draw. The dense-triangle test now draws its atlas at a
nonzero, unaligned origin. All ten coverage tests passed, as did the
1× menu, kickoff and defensive-drive image comparisons. The final
build produced byte-identical kickoff and drive checkpoints at both
tile sizes. Profiles and captures are in `build/gs-dense-layout/`.

In two warmed 1280×720 Chromium replays, the 2×2 default reached
54.73–55.24 submitted fields/s versus 48.97–49.16 for 4×4.
Distinct fields observed at a browser refresh were 45.48–53.45/s
versus 38.67–38.85/s. Missing audio fell from 14.4–14.9% to
6.6–6.7% of output samples. Deployment checks passed on the local
HD preview with all seven bundled artwork and UI packs.

The native SDL player also ran four 480-field trials with a 1280×720
WebGPU surface and a 48 kHz stereo device. Median one-second gameplay
windows improved from 36.87–37.05 to 39.64–39.83 fields/s. The Mac
session was locked throughout the window comparison, SDL reported no
input focus, and the audio queue frequently fell below 5 ms. Focused
play and audible output remain unverified for this build.

With display and audio pacing excluded, the final native threaded build
completed the same drive at 62.49–62.78 fields/s with 2×2 tiles, versus
54.60–54.91 with 4×4. Each run timed 300 fields after a 60-field
warmup, fenced GPU work at both endpoints, enabled the ISO-derived HD
UI and loaded all 2,204 artwork keys.

### One-pixel tiles for dense player geometry

At 1× internal resolution the dense triangle path assigns one pixel to each
workgroup. For clipped bounds up to 16 × 16 pixels and original vertex
extents up to 32 pixels, the host walks the GS fixed-point edge equations
to put only covered pixels in each row's tile list. Larger triangles use
the existing conservative bounds. Set `PS2_DENSE_TILE=2` to compare the
previous renderer on the same build.

On the M1, median GPU time across 28 defensive-drive fields was 15.10 ms
with one-pixel tiles and exact spans, versus 15.60–15.61 ms for 2×2 tiles.
Grouping multiple one-pixel tiles in the same workgroup added GPU time.
The 1× Game Modes, kickoff and drive captures matched the previous renderer
pixel for pixel. Kickoff and drive save states matched after 180 fields.

In the first warmed 1280×720 browser comparison, exact spans delivered
56.34–56.52 submitted fields/s and 55.58–55.77 distinct fields/s sampled
at browser refresh. The 2×2 controls delivered 54.56–54.66 and
53.29–54.66 respectively. Missing PCM samples fell from 7.0–7.3% to
3.9–4.6%. These measurements cover 300 fields of the same defensive
drive in headless Chromium with all seven HD packs and original uniforms.
The raw profiles are in `build/gs-exact-spans/` and the browser records
are in `build/gs-one-pixel/browser/`.

Two follow-up comparisons used the packaged one-pixel default with no
tile override. In the first, its submitted rate was 52.54–53.12 fields/s
and the same-build 2×2 control was 52.66–53.18. In reversed order against
the preceding release, the new package reached 53.80–54.81 fields/s and
the preceding release ranged from 45.40 to 53.99. Across the four new
package runs, browser refresh sampled 51.49–54.08 distinct fields/s and
7.0–10.3% of audio samples were missing. These repeats did not reproduce
the prototype's peak or establish a consistent browser throughput gain.
Native GPU-fenced runs without presentation reached 62.02–65.42 fields/s,
versus 62.08–62.35 for 2×2. The local preview uses the one-pixel build.
The native SDL window measured 40.76–41.08 fields/s with 1×1 tiles and
39.74–40.38 with 2×2. The Mac session was locked, and its SDL window had
no input focus. The audio queue fell to 0–5 ms during the one-pixel runs.
The package comparisons and save-state checks are in `build/gs-one-pixel/`.

Run `scripts/check_web_deployment.py --verify-artwork <launcher-url>` to
download every pack declared in the release manifest and compare its byte
count and SHA-256 digest with the package metadata. This catches truncated
packs, stale files and routes that serve the launcher HTML for an asset.

### Browser presentation pacing

An isolated headless Chromium replay on the M1 restored the active defensive
drive with the full artwork pack, 1280×720 output and audio enabled. For
fields 9938–10238, a second observer sampled the latest submitted field in
each browser animation callback. This estimates the number of distinct fields
available at refresh time. Physical display scanout was outside the measurement.

The experiment allowed an 18 ms timeout to acknowledge a submission when its
animation callback was late. Each browser configuration ran one warmup followed
by timeout, control, control and timeout trials on the same build.

| Chrome configuration | Pacing | Submitted fields/s | Distinct fields observed at refresh/s | Missing audio samples |
| --- | --- | ---: | ---: | ---: |
| Default GPU sync | Existing | 41.70–42.18 | 22.93–23.90 | 27.4–27.5% |
| Default GPU sync | 18 ms timeout | 42.24–45.17 | 16.26–16.47 | 23.3–23.5% |
| GPU vsync disabled | Existing | 41.61–41.61 | 23.58–23.58 | 27.7% |
| GPU vsync disabled | 18 ms timeout | 43.24–45.44 | 15.28–17.42 | 23.3–26.5% |

The timeout reduced audio starvation but made fewer distinct fields available
at browser refreshes in all four warmed comparisons. The launcher retains its
existing pacing. Future cadence checks can collect `refreshTimes` alongside
submission timestamps and AudioWorklet counters using
`scripts/probe_web_chalkboard.mjs` and `scripts/check_ncaa_display_probe.py --gameplay-cadence`.
Raw comparisons are in `build/web-present-probe/browser/` and `build/web-present-vsync/browser/`.

### Visible canvas and offscreen control

On Apple M1, the packaged one-pixel renderer restored the defensive drive
at 1280×720 with the seven HD packs, original uniforms and Xbox UI. A
diagnostic redirected the final render attachment into a persistent WebGPU
texture with the same dimensions and format. Game rendering, audio, the
final shader and refresh acknowledgements ran normally. The browser canvas
stayed blank in that diagnostic.

| Destination or acknowledgement | Submitted fields/s | Missing output samples |
| --- | ---: | ---: |
| Visible canvas, normal acknowledgement | 56.36–56.38 | 4.4–4.5% |
| Visible canvas, acknowledge directly inside the refresh callback | 56.12–56.18 | 4.8–5.0% |
| Offscreen texture | 59.94–60.00 | 0.0% |

Each result covers two warmed 300-field samples. Both offscreen runs recorded
zero underruns. The visible controls supplied 48.87–51.28 distinct fields/s
to the browser refresh observer. Moving the target offscreen changes canvas
acquisition, surface storage and compositing together, so these results do
not isolate a compositor stage or measure physical scanout.

Three visible 720p alternatives preserved the normal final shader. Copying
the offscreen texture to the canvas in the same submission reached
56.05–56.28 fields/s against 56.53–56.54 for the corresponding controls.
An OffscreenCanvas transferred through a bitmap renderer reached
56.35–56.38 against 56.43–56.52. Explicit premultiplied alpha ranged from
51.71 to 56.37. These trials keep the existing direct WebGPU presentation
in the launcher. Reports and captures are under `build/gs-present-cost/`,
`build/gs-present-copy/` and `build/gs-present-bitmap/`.

For a timed replay, set `PLAYABILITY_PRESENT_GPU=1` when running
`scripts/probe_web_chalkboard.mjs` to sample one in sixteen canvas render
passes. The probe places timestamps on the pass that writes the acquired
canvas texture and reads them back in one batch after the interval. Run
`scripts/check_ncaa_display_probe.py <capture-dir> --gameplay-cadence` for
the sample count, median, 95th percentile and missing audio percentage.
Zero samples indicate that timing was unavailable. Keep an uninstrumented
run for cadence comparisons. GPU pass timestamps can include waits on
previous work, and omit subsequent browser compositing and display scanout.

The longer drive starts from the possession checkpoint at field 9803,
requests Cross at 9827 and 9865, and measures fields
9840–10740. With all seven packs and the adaptive field blend, two
visible runs reached 37.81 and 43.24 submitted fields/s with 36.6% and
27.7% missing audio. An intervening offscreen run reached 39.13 fields/s
with 33.5% missing audio. Field windows 10630–10690 (31.93 fields/s) and
10050–10110 (34.42 fields/s) were the slowest for the respective visible
runs. This early harness appended the presses to the engine arguments
after page load. The browser's live polling could overwrite them, so the
route could diverge across repeats. These numbers describe observed runs
and cannot isolate a renderer change. Its captures are in
`build/gs-present-long/browser-final/`. The current probe supplies presses
in the launcher URL so both the engine and the live-input guard see the
same field numbers.

Use the `packaged-drive` scenario to run this longer replay through the
packaged launcher's ISO picker. It enables the HD UI, chalkboard and field
art, and checks the active team, field and controller artwork groups, the
Xbox prompt result, all three font applications and the title-pack result.
The browser report records the launcher's UI status. Serve the checkpoint
as `motion-possession.state` alongside the launcher and the matching card
as `/motion-return-card.ps2` on the local test server.

```sh
node scripts/probe_web_chalkboard.mjs "$LAUNCHER_URL" games/ncaa11/disc.iso "$CAPTURES" 9356 packaged-drive
python3 scripts/check_ncaa_display_probe.py "$CAPTURES" --gameplay-cadence
```

A native checkpoint at field 10580 uses the same initial save and input
sequence. Across 57 profiled fields of the later window, the general
triangle-only PSMCT32/PSMZ16S batches took 5.71 ms per field. Mixed
PSMCT32/PSMZ16S batches took 3.12 ms, artwork matching 2.88 ms and the
dense-triangle path 1.12 ms. Some individual triangle batches contained
over 16,000 primitives. An 8×8 general tile trial with one-pixel dense
tiles ranged from 15.16 to 19.61 ms per field, overlapping the 16×16
control at 14.88–21.01 ms. The native checkpoint and per-dispatch profiles
are under `build/gs-present-long/`. These native GPU timestamps measure a
different execution path from the Chromium render-loop wall times.

### Geometry uploads after triangle coverage

The late-drive checkpoint also tests compacting the GPU upload after the
host has built its tile lists. For batches with at least 512 records and
at least one eighth unreferenced, the trial copies contiguous runs of
referenced records and renumbers tile entries in their original order.
Decode planning, feedback snapshots and render-target invalidation retain
the full batch history. Each omitted record saves 112 bytes.

The late native trace omitted 420,117 records, about 806 KiB per profiled
field. The early trace omitted 119,421, about 466 KiB per profiled field.
Both 240-field game-state comparisons matched with compaction on and off.
The Game Modes, kickoff and active-drive reference images also matched and
all 16 coverage and HD texture-matching tests passed. Native timing ranges
overlapped. Logs are under `build/gs-live-records/`.

In the protected-input 900-field Chromium replay at 1280×720, the compact
runs uploaded 2.842–2.845 GB, versus 3.410–3.417 GB for the full records.
This was a 16.7% decrease in total queue uploads. Compact runs delivered
33.93–36.11 submitted fields/s against 33.29–36.17 for full records.
Missing PCM samples were 38.6–42.5% and 38.3–43.1%, respectively. The
upload reduction did not produce a repeatable improvement in field rate.
See `build/gs-live-records/protected/report.json`.

A second comparison restored the native checkpoint at field 10580 for
each run and measured fields 10640–10820. All five runs issued 1,760
dense-triangle dispatches. Uploads dropped from 581,170,216 bytes to
452,699,272 bytes (22.1%). Both compact 720p screenshots matched the
full-record control pixel for pixel. Compact throughput was 36.39–37.53
fields/s versus 35.40–37.54 for full records. The local HD preview uses the
smaller upload by default. Use `PS2_FULL_PRIM_UPLOAD=1` for the previous
upload layout on the same binary.

A separate Chromium main-thread CPU profile of the protected drive
attributed 28.0% of sampled wall time to the compiled GS vertex routine
(including inlined work), 12.1% to batch emission, 10.7% to GIF rendering,
8.8% to WebGPU buffer writes and 21.9% to idle time. It covers the page
thread only. The profile is in `build/gs-live-records/cpu/main-thread.cpuprofile`.

### Packed geometry and triangle setup

Two GIF register layouts accounted for 33.91 million of 37.03 million
packed quadwords in an early gameplay trace and 47.48 million of 52.18
million in late defense. Both contain texture coordinates, color and
position in that order. One carries vertex fog and 24-bit depth. The
other uses the fog register and carries 32-bit depth. The decoder reads
complete vertices directly and uses the register decoder for fragments
split across DMA submissions. Set `PS2_GIF_SCALAR=1` to force register
decoding. GS sequence tracing also selects the register decoder.

The `gs_packed_vertices` test compares both layouts against single-quadword
submissions at every split point, including unaligned data, suppressed
draws and consecutive tags. It compares GS registers, the strip vertex
queue, the active GIF path, the emitted primitive count and final VRAM.

The renderer reuses the setup index and texture range for successive draws
with the same GS state within a batch. It also computes integer triangle
bounds before unpacking vertex attributes. The bounds matched the previous
sample rules for every signed difference between a 12.4 vertex coordinate
and its offset at scales 1, 2 and 3.

In the 180-field late-defense Chromium replay, triangle setup alone
delivered 34.96–35.59 fields/s versus 31.73–33.61 on the preceding
preview. Each run issued 1,760 dense-triangle dispatches and the 720p
captures matched pixel for pixel. Across the protected 900-field
possession, it delivered 32.77–34.80 versus 31.37–31.55 fields/s.
Missing PCM frames ranged from 40.24–44.00% with the change and
46.04–48.07% in the control. These are two measured runs per build
on the M1. The reports are under `build/gs-last-setup/`.

With the packed decoder enabled, both 240-field native checkpoint files
were byte-identical to the earlier preview. The Game Modes, kickoff and
drive pixel comparisons matched. All 24 targeted graphics tests passed.
A native decoding benchmark with raster draws suppressed processed
32.3–36.5 million vertices/s in bulk and 25.5–26.6 million through the
register decoder.

The isolated browser comparison used the triangle setup changes in both
builds. Bulk decoding delivered 33.41 and 34.78 fields/s over the
900-field possession, versus 31.55 and 33.68 for register decoding.
Missing PCM was 42.55% and 40.44%, versus 47.47% and 42.29%. The short
late-defense runs varied more, with 33.34–38.02 fields/s for the packed
decoder and 34.84–35.24 for the control. All five short-run screenshots
matched. Full-possession dispatch counts varied between runs.

A separate ISO-picker run of the packaged build applied the seven artwork
groups, Xbox prompts, three fonts and HD title. The 1280×720 output ran at
32.57 submitted fields/s over 900 fields, with 32.53 fields/s observed on
browser refresh. Its slowest 60-field window ran at 25.34 fields/s.
The worklet reported 45.61% missing PCM and 113 underruns. The local HD
preview uses the packed decoder. Captures, comparisons and deployment
checks are under `build/gs-packed-vertices/`.

Two additional Chrome CPU profiles per build used the fixed late-defense
checkpoint. GIF rendering accounted for 9.0–9.7% of non-idle page-thread
samples with bulk decoding and 15.4–15.9% with register decoding. The
largest remaining symbol was GS primitive submission (`kick`, including
inlined work) at 31.9–32.0% of non-idle samples, followed by GPU batch
emission at 19.7–20.1%. These percentages describe main-thread samples
only. They exclude idle samples, Web Workers and GPU execution.

### Coverage for small triangles crossing tile boundaries

At 1×, a small triangle can straddle two ordinary tiles and miss every
sample in one of them. For bounds up to four pixels wide and high, the
host tests each tile's clipped sample rectangle using the same top-left
edge rules as the previous tiny-triangle test. Decode and feedback
planning still see the complete primitive history. The batch now stores
each 112-byte primitive as a single record and reads its existing bounds
directly. This removes two extra 32-bit writes per submitted primitive.

Across matched native GPU traces, the early drive submitted 428,437
primitives with 966,345 tile entries versus 995,276 previously. Late
defense submitted 616,750 primitives with 1,049,078 entries versus
1,109,827. Both checkpoint snapshots and the menu, kickoff and drive
images matched. All 16 coverage and HD-matching tests passed.

At 720p in Chromium, two fixed late-defense runs measured 33.93 and 35.30
fields/s versus 33.21 and 33.38 on the previous runtime. The longer
900-field comparison measured 31.35 and 30.43 versus 30.62 and 31.75.
The tile-list reduction was repeatable. The longer browser timings
overlapped. Profiles and screenshots are in `build/gs-sample-mask/`.

### Exact VU0 compilation probe

A five-second macOS sample during the active defensive drive identified
the exact VU0 interpreter and the translated EE unit `00FD` on the
emulation thread. Opt-in `PS2_VU0_RECORD` traces recorded nine VU0 programs
in each of two 480-field segments. Entries `02F8` and `01E8` accounted for
97.3% of VU0 instruction pairs during the active drive and 93.7% during
kickoff. The percentages describe VU0 coverage in those segments.

The [GT4 native recomp](https://github.com/moesuito/gt4-staticrecomp)
documents compiling VU microprograms offline and validating them against
an interpreter. The NCAA 11 probe applies that approach to straight-line
VU0 blocks with exact arithmetic. The runner checks the live instruction
bytes before using a compiled block. Other microcode uses the interpreter.
The two blocks ran approximately 1.55 million times in the active-drive
segment, and both the active-drive and kickoff save states were
byte-identical to interpreter runs. The median GPU-fenced throughput was
45.2 versus 45.4 fields/s on the active drive and 52.5 fields/s for both
paths at kickoff. These runs used the full 2,204-entry art pack at 1×.
The compiler remains opt-in, and the launcher package keeps its existing
runtime. Logs are under `build/native-hotspots/`.

A separate Apple Silicon build recompiled the seven most-sampled EE
translation units with `-O3` in place of the existing native `-O1` build
flag. Both scene checkpoints again matched byte-for-byte. Median active
defense was 22.00 ms per field with the higher optimization versus
22.01 ms at baseline. Kickoff was 19.47 versus 19.20 ms per field.
The build flags stay as tested in the existing launcher configuration.

Use `scripts/native_probe.py --record-vu0 <directory>` to collect local
captures and coverage counts. Run `scripts/compile_vu0.py <header> <capture>...`
to generate a header for selected blocks, then configure the build with
`-DPS2_VU0_AOT_HEADER=<absolute header path>`. Set
`PS2_VU0_INTERPRET=1` to compare the same native binary against the
interpreter. The capture files and generated header stay in local build
directories.

### Original-uniforms field pack at 720p

The rebuilt ISO-only edition bundles 2,173 texture keys. Controlled
Chromium replays confirmed the LSU midfield mark, Vanderbilt midfield and
wide marks, and Maryland’s ACC paint. Both local launcher URLs passed the
seven-pack artwork check. The packaged 900-field gameplay run averaged
31.73 fields/s, with a slowest 60-field window of 24.92 fields/s and
47.09% missing PCM. The small-triangle optimization reduced tile entries,
but repeated gameplay timings still overlap the baseline. Captures and
cadence logs are under `build/gs-sample-mask/field-release/`.

### Output resolution and audio gaps on the defensive drive

Four local Apple M1 Chromium runs used the original-uniforms ISO-only
launcher, seven artwork groups, Xbox prompts, adaptive deinterlacing, 1×
GS rendering and the default 80 ms sound buffer. Each submitted all 901
field callbacks from 9840 through 10740. The test alternated output sizes
in the order 720p, 480p, 480p, 720p. All four reached the same defensive
play, with small differences in player and camera positions.

| Output | Submitted fields/s | Slowest rolling 60 fields/s | Missing output PCM |
| --- | ---: | ---: | ---: |
| 1280 × 720 | 31.84, 32.60 | 25.77, 28.43 | 46.92%, 45.82% |
| 854 × 480 | 31.30, 31.65 | 24.04, 22.46 | 47.74%, 46.27% |

The packaged-drive probe now uses the launcher's normal render loop by
default. Set `PLAYABILITY_LOOP_PROFILE=1` to collect the extra render
phase timings and statistics log. Set `PLAYABILITY_OUTPUT_HEIGHT=480` to
repeat the lower-resolution run. The final output size did not explain
the slowdown in this possession.

The probe also records the submitted field when it first observes each
new AudioWorklet report. In the second 720p run, all 27 reporting intervals
contained missing PCM. The worst interval, observed between fields 9950
and 9976, lacked 60.67% of its requested samples. At 480p, 28 of 29
intervals had missing PCM and the worst lacked 70.93%. These field numbers
locate a report on the browser thread with approximately one second of
audio timing resolution. Raw results are under `build/production-cadence/`.

A separate renderer trial cached framebuffer and depth write ranges at
64 × 32 page boundaries. The GS range begins at the target base, and all
target formats use pages at least that large. In the first five million
range queries of the early drive, this reduced recomputations from 57,386
to 6,387. In six million late-drive queries the counts were 67,306 and
7,087. The two 240-field native checkpoint comparisons matched byte for
byte, and all 14 targeted GS tests passed.

The packaged 720p browser control ran at 32.00 and 32.06 fields/s with
46.56% and 46.33% missing PCM. The page-cache trial ran at 31.75 and
31.70 fields/s with 47.02% missing PCM in both runs. The renderer retains
the faster measured control. The comparison sources, screenshots and raw
results are in `build/production-cadence/ranges/`.

### Field-art matching during the defensive drive

The packaged-drive probe accepts `PLAYABILITY_FIELD_ART=0` to measure
the same drive with the stadium artwork switch off. The probe checks the
loaded registry group mask (5 or 7), Xbox prompts, HD title and the three
font applications in both modes. The ISO, runtime and saved input sequence
are the same. The output remains widescreen 720p.

| Field artwork | Mip matching jobs at exit | Submitted fields/s | Missing PCM |
| --- | ---: | ---: | ---: |
| Enabled | 508,362 and 507,553 | 33.56 and 32.14 | 44.00% and 46.59% |
| Disabled | 177,569 and 176,937 | 33.38 and 31.82 | 43.97% and 46.87% |

The jobs count covers the restored run through field 10740. The timing
and audio interval starts at 9840. Removing the field group cut the job
count by about 65%, but the measured throughput ranges overlapped. Both
disabled runs still displayed the HD menu and Xbox assets. Captures are
under `build/production-cadence/field-cost/`.

The updated renderer puts a registry-only mip chain in one GPU workgroup.
The workgroup verifies the full base texture and its live palette before
testing any lower mip. On a verified base, each eligible lower level still
needs its own complete pixel match. A missing or mismatched lower level
uses its original VRAM texels. Legacy field and uniform packs keep their
existing matching paths.

Six GPU matcher configurations passed the base-only, child-only and
mismatched-mip cases. Native checkpoints after 240 fields were identical
on both the early and late drive. At 720p, the LSU, Vanderbilt, Maryland
kickoff and fixed late-defense browser pictures matched pixel for pixel.
One Maryland pregame capture differed from the archived picture. Four
fresh captures at field 5190 matched the archived frame exactly across
both builds, and both builds also matched at field 5191.

| 720p web runtime | Mip matching workgroups at exit | 900-field drive | Missing PCM | Fixed 180-field defense |
| --- | ---: | ---: | ---: | ---: |
| Previous | 506,131 and 507,553 | 32.66 and 33.29 fields/s | 45.62% and 44.60% | 33.99 and 36.56 fields/s |
| Base-first mip matching | 219,291 and 215,514 | 32.92 and 33.57 fields/s | 45.05% and 43.77% | 36.37 and 37.57 fields/s |

A workgroup can now check multiple mip levels. The approximately 57%
reduction counts scheduled workgroups. On short native GPU timestamp
traces the matching pass itself cost more per sampled field (3.15 to
4.11 ms early, 3.43 to 3.88 ms late). Sample counts varied with readback.
The browser results overlap and do not establish a sustained frame-rate
improvement. Both local launcher URLs and the original-uniforms ZIP use
the revised renderer. Captures are under `build/hd-mip-chain/` and
`build/production-cadence/mip-chain/`.

### CPU samples from both browser workers

Set `PLAYABILITY_CPU_TRACE=1` on the packaged-drive probe to collect
a browser-wide V8 trace before starting the game. Submitted-field markers
give the same in-game boundaries on the page thread, both Wasm workers
and the AudioWorklet. Use an ordinary run for throughput comparisons.

```sh
PLAYABILITY_CPU_TRACE=1 node scripts/probe_web_chalkboard.mjs "$LAUNCHER_URL" games/ncaa11/disc.iso "$CAPTURES" 9356 packaged-drive
python3 scripts/summarize_web_cpu_trace.py "$CAPTURES/packaged-drive-cpu.json.gz"
python3 scripts/summarize_web_cpu_trace.py "$CAPTURES/packaged-drive-cpu.json.gz" --first 9950 --last 10010
```

Across fields 9840–10740 in the revised launcher, the emulation worker
spent 25.07% of its sampled time directly in `ps2::vu::run`, 15.62% in
translated EE unit `00FD`, 7.03% in SPU2 tick and 5.64% in the IOP
interpreter. The separate VU1 worker spent 66.65% in futex wait.
The audio output worklet sampled 99.95% idle. Over fields 9950–10010
the emulation worker again spent 24.06% directly in the VU interpreter.
These are self samples per thread. The factors warranting follow-up are
VU execution and the EE code invoking it. The trace and summaries are in
`build/production-cadence/mip-chain/cpu-profile/packaged-final/`.

Use `--focus 'ps2::vu::run('` on the trace summarizer to attribute time
inside that routine and its children to the nearest matching caller.
Across those 900 fields, calls from EE unit `0119` accounted for 30.39%
of the game worker's sampled time. The translated game calls VU0 entry
`01E8` at guest address `00566358` and `02F8` from the block at
`00566A98`.

Both programs also occur in the original US disc executable. The build
can reproduce the capture-derived header directly from that executable.
The compiler checks its SHA-256 before using the revision-specific offsets.
The runtime still verifies the live bytes at every dispatch.

```sh
python3 scripts/compile_vu0.py build/ncaa11-vu0.inc --ncaa11-elf games/ncaa11/disc/SLUS_219.32
```

### Compiled VU0 in the 720p web launcher

The US build compiles both identified VU0 programs from the game executable
during `scripts/build_web.sh ncaa11`. The player still selects the original
ISO. Unknown executable revisions use the ordinary VU0 dispatcher. Build
with `PS2_NCAA11_VU0_AOT=0` to omit the compiled programs. For a comparison
within the same binary, use `PLAYABILITY_VU0_INTERPRET=1` on the packaged
drive probe. Use `PLAYABILITY_EXPECT_VU0_AOT=1` to require positive execution
counts for both programs.

| 1280×720 Chromium run | Mean fields/s over 900 fields | Missing PCM time |
| --- | ---: | ---: |
| Previous launcher, before and after the third compiled run | 35.30, 34.60 | 40.96%, 41.98% |
| Interpreter forced in the new binary | 35.31, 34.94 | 41.11%, 41.83% |
| Compiled VU0 enabled | 38.16, 37.97, 38.94 | 36.98%, 37.01%, 35.14% |

All runs submitted fields 9840 through 10740 with the seven artwork
groups, menu lettering, scoreboard digits and Xbox prompts enabled.
In the first two compiled runs the 44-pair program executed 1,505,409
times and the 34-pair program executed 1,365,202 times. The interpreter
controls reported zero compiled dispatches. On a separate 180-field
defensive sequence, both compiled runs (45.31 and 43.03 fields/s), both
previous-launcher runs (34.00 and 37.23) and the warmup yielded identical
1280×720 images at field 10820. The 900-field scene still falls short of
native cadence and has substantial audio gaps. Captures and measurements
are in `build/hd-vu-trial/` and `build/production-cadence/vu-trial/`.

The LSU, Vanderbilt, Maryland pregame and Maryland kickoff frames also
matched the archived reference images pixel for pixel. The packaged ZIP
contains 21 verified files (35,115,482 bytes). Both local launcher routes
passed the artwork deployment check. In a separate Chromium CPU trace of
the compiled build, VU calls from unit `0119` fell to 20.05% of the game
worker's sampled time. Unit `00FD` accounted for 17.14% directly, the
VU upper multiply-add helper for 8.75%, and the SPU2 tick for 7.21%.

### Scheduler-bounded polling in the football executable

A diagnostic build counted guest instructions in EE unit `00FD` over two
240-field native runs. The five-instruction polling loop at `004F4930`
accounted for 98.95% and 98.92% of the counted instruction budget within
that unit. It polls a global RAM word at `0066DB74` and decrements a
timeout. These percentages describe guest instructions within one unit.

The translator accepts an audited PC and RAM address in `--ram-polls`.
It checks the load, both branches, the delay slots and register usage
before batching iterations. The generated code verifies the address and
loaded value and limits the batch by both the countdown and the current
EE cycle budget. The original final iteration handles the branch, delay
slot and scheduler call. Probes within the loop disable batching.
`scripts/port.sh` reads the NCAA pair from `games/ncaa11/ram-polls.txt`.

Full native save states matched byte for byte at fields 10058 and 10760,
180 fields into each 240-field run. A synthetic translation fixture compares
registers, remaining budget, scheduler event history and device read counts
across timeouts, memory changes, forced unwinds and counter wraparound.

| 720p Chromium configuration | 900-field drive | Slowest 60-field window | Missing PCM time |
| --- | ---: | ---: | ---: |
| Compiled VU0 | 38.03, 39.15 fields/s | 30.34, 29.83 fields/s | 36.70%, 35.10% |
| Compiled VU0 and batched RAM polling | 40.88, 41.72 fields/s | 31.34, 31.67 fields/s | 32.33%, 30.72% |

All four runs used the ISO picker, original uniforms, seven enabled
artwork groups, HD lettering and Xbox prompts. Over the shorter 180-field
defense, the two batched runs reached 49.98 and 53.97 fields/s against
36.75 and 45.54 in the controls. All five captures, including warmup,
matched at field 10820. LSU, Vanderbilt, Maryland pregame and kickoff
also matched the previous launcher at their fixed capture fields.
Measurements are under `build/production-cadence/ram-poll/` and
`build/hd-poll/`.

On the Apple Silicon native worker benchmark, the batched build ran at
56.93 and 53.47 fields/s versus 50.83 and 47.62, over 420 timed fields
per run. These offscreen runs fence GPU work and omit window presentation
and physical audio. A fresh browser trace put direct time in unit `00FD`
at 0.40% of the game worker, down from 17.14%. The vector multiply-add
helper (10.30%) and SPU2 tick (9.74%) now lead its self samples.
Both local launcher routes passed artwork verification, and the current
21-file original-uniforms ZIP passed checksum validation (35,115,186 bytes).

### SPU2 mixer cost and PCM verification

The mixer passes each voice its existing decoded-sample FIFO. It skips
the output additions when the envelope produces a zero sample, after
advancing the decoder, volume sweeps and modulation state. Both cores'
armed sound-RAM interrupt addresses are read once per mixer tick. A
matching fetch still invokes the hardware interrupt handler, including
when both cores watch the same stopped voice.

In a standalone WebAssembly mixer replay initialized from the active-drive
snapshot, 42 of 48 voices were off, and all 42 still had nonzero pitch.
For 96,000 generated stereo frames, median runtime fell from 181.26 ms
to 157.11 ms over 18 runs per build. The replay omitted subsequent game
register writes and device playback. The PCM checksum matched every run.

Across three 240-field native runs (active defense, late defense and
kickoff return), all three 768,812-byte 48 kHz stereo WAV files matched
the preceding runtime byte for byte. The full snapshots at field 180 of
each run also matched. These comparisons used original graphics. All
16 SPU2 test groups passed, including the reference sample clock and the
stopped-voice cross-core IRQ fixture.

Set `PLAYABILITY_PCM_DIGEST=1` when running the browser gameplay probe
to record the pre-playback waveform. The report includes the stereo
frame count and SHA-256 of the 16-bit stereo WAV. Compare digests on the
same save, inputs and stop field. Use the AudioWorklet missing-PCM
metric to measure gaps at the output device.

| Full 900-field browser drive at 1280×720 | Mean fields/s | Slowest 60 fields | Missing playback PCM |
| --- | ---: | ---: | ---: |
| Previous mixer | 43.58, 42.50 | 35.43, 34.93 fields/s | 27.97%, 29.70% |
| Revised mixer | 43.45, 42.84 | 34.78, 32.27 fields/s | 27.88%, 28.73% |

The full-game ranges overlap. Native offscreen throughput was also mixed,
at 58.74 and 53.66 fields/s before and 55.18 and 54.71 after. The revised
browser trace attributed 7.96% of game-worker self time to the SPU2 tick.
Vector multiply-add remained the largest single self sample at 10.76%.

In the initial five fixed-field Chromium runs, one control and one
candidate WAV matched the native reference. The other three produced
distinct hashes at the same stereo-frame count. In a six-run follow-up,
all three controls and all three candidates matched every one of the
192,192 stereo frames from native. All eleven 720p images at field 10820
matched pixel for pixel. Browser playback still experienced gaps under
full gameplay load. Both local launcher URLs and the 35,116,042-byte
original-uniforms ZIP passed release verification. Logs are in
`build/hd-spu-voice/` and `build/production-cadence/spu-voice/`.

Fresh-browser captures also reproduced two alternate WAV digests on both
runtimes. One waveform first diverged from native at stereo frame 154400
(3.217 s), and the other at frame 59717 (1.244 s). Both ran to exactly
192,192 frames. The identical alternate outputs across builds establish
that this replay variability predates the mixer change. Its cause remains
unverified. Sample comparisons are in `build/hd-spu-voice/cold-comparison.json`.

### Compiled VU0 lane arithmetic and flag updates

A 480-field defensive-drive capture supplied 614 inputs to the two compiled
VU0 programs. Each input includes every VU0 register and 4 KiB of local
vector memory. The WebAssembly replay restored those inputs before each of
120 passes. Median times below use twelve measurements per configuration.

| VU0 implementation | Replay time |
| --- | ---: |
| Previous compiled blocks | 67.15 ms |
| Inline each lane's arithmetic | 54.91 ms |
| Skip superseded flag updates once sticky flags are set | 60.28 ms |
| Both changes | 47.27 ms |

The compiler marks an instruction only when a later broadcast arithmetic
instruction is guaranteed to overwrite MAC. Compiled blocks exclude flag
readers and branches. Earlier writes can be skipped after zero, sign and
overflow have all been latched in the sticky status bits. The later writer
still calculates its flags, including writes to VF0 and the ending delay
slot. An experimental four-lane integer SIMD implementation took 77.36 ms
in a separate comparison, versus 67.14 ms for its control.

In 58,944 WebAssembly comparisons the optimized and ordinary flag paths
produced identical registers and all 4 KiB of local memory. Inputs
included captured registers, random bit patterns, signed zeros, extreme
exponents, and both clear and preset sticky flags. The generator tests
also cover a final delay slot that preserves, supersedes or writes flags
through the accumulator. Local captures are under `build/hd-vu-math/`.

At 1280 × 720 with the original-uniforms HD pack, each browser run
measured 900 consecutive game fields after a 60-field warm-up. Two runs
of each build used the same saved position and scripted controller input.

| Scene | Previous fields/s | Optimized fields/s | Previous missing audio | Optimized missing audio |
| --- | --- | --- | --- | --- |
| Defensive drive | 44.34–45.86 | 46.88–47.67 | 23.26–26.21% | 21.27–22.29% |
| Tulane–LSU fourth-and-18 punt setup | 45.68–46.39 | 47.30–48.46 | 22.44–23.37% | 19.00–20.83% |

Missing audio is the share of output frames for which the browser audio
worklet had no game samples. In the defensive drive, the share of game
worker CPU samples inside VU execution called from EE unit 0119 fell
from 24.54% to 18.81%. Native offscreen timings overlapped. The native
checkpoint and audio comparisons were byte-identical in active defense,
late defense and a kickoff return. Browser audio digests varied between
runs. The five defensive captures at field 10820 matched pixel for pixel.
The fourth-down capture ended at the punt setup with the Xbox A help
prompt visible. Sustained native field cadence remains open in both scenes.

Matched 720p captures of Maryland at fields 5190 and 5191 were
pixel-identical between builds. A separate run at 5190 reproduced an
alternate image already present in the earlier Maryland captures. LSU,
Vanderbilt and kickoff matched their archived reference images.

### Defensive huddle with the compiled VU0 launcher

The original-uniforms launcher replayed Oregon at LSU four times on
the same Mac with 1× internal rendering, seven HD art groups and Xbox
prompts. Resolution was the only game setting changed. Each run measured
fields 9840–10740 at the normal audio buffer setting.

| Output in run order | Mean fields/s | Slowest 60 fields/s | Missing output PCM |
| --- | ---: | ---: | ---: |
| 720p | 51.62 | 38.85 | 14.60% |
| 480p | 50.84 | 36.23 | 15.13% |
| 480p | 51.25 | 35.90 | 14.35% |
| 720p | 50.62 | 34.97 | 16.49% |

Field 9955 fell within the slowest 60-field window of all four runs.
A separate 720p capture at that field shows the first-quarter huddle at
4:57, first-and-ten. The measurements support keeping 720p as the default.

The packaged-drive CPU probe now marks every distinct submitted field
during profiling. Run the cadence check on the same capture directory,
then pass `--slowest` to `scripts/summarize_web_cpu_trace.py` to inspect
the worst window of that trace. Profiling moved that window to
10651–10711 in this replay. Use `--first 9932 --last 9992` to examine
the huddle instead. In that interval, the IOP interpreter and SPU2 tick
accounted for 9.14% and 8.15% of the game worker's self samples.
Broadcast multiply-add calls from translated EE unit 00FE accounted
for 6.05% inclusive. The VU1 worker spent 78.98% of its samples waiting.

An isolated WebAssembly trial ran the 18 vector operations from unit
00FE on 1,024 synthetic register sets, 100 times per measurement.
Inlining lane arithmetic and calculating only sticky status for flags
overwritten later took 63.87 ms against 73.00 ms for the control. Both
produced the same final register checksum. This trial has not been
enabled in the game or timed as part of a full drive. Captures, the CPU
trace and the isolated trial are under `build/production-cadence/hd-output/`.

### Broadcast arithmetic during the defensive huddle

A trial build of translated EE unit 00FE retains zero, sign and overflow
sticky bits on intermediate multiply and multiply-add operations. The
last arithmetic instruction still writes the complete MAC and STATUS
registers. The trial covered 17 runs of adjacent register-only operations
in this unit. Each replacement ended before the next instruction outside
the run.

A WebAssembly comparison exercised all 16 intermediate lane masks against
all 16 final lane masks, using random register values and floating-point
edge cases. All 524,288 final register files matched the original. A
second comparison exercised the actual 17 generated sequences against
2,048 register files each, including the two sites absent from the native
gameplay samples. All 34,816 matched.

The instrumented native build evaluated both paths on the same live input
and compared the complete VU0 register file before resuming the game.
Across three 240-field replays, active defense matched on 375,212 calls,
late defense on 519,267 and kickoff return on 459,075. Each replay reached
its expected endpoint. Local captures are under `build/hd-macro-flags/`.

Two 900-field Chromium runs per build and scene used the same local ISO,
720p widescreen, seven artwork groups and Xbox prompts. Runs alternated
control, trial, trial, control.

| Scene | Current fields/s | Trial fields/s | Current missing audio | Trial missing audio |
| --- | ---: | ---: | ---: | ---: |
| Oregon–LSU defense | 48.06–49.85 | 50.48–50.71 | 17.87–20.43% | 16.20–16.87% |
| Tulane–LSU fourth down | 48.50–50.40 | 49.37–50.27 | 15.99–18.96% | 15.80–17.51% |

For the huddle itself, fields 9932–9992 ran at 35.23 and 38.37 fields/s
in the controls and 37.93 and 33.96 in the trial. The trial's overall
defensive gain did not consistently improve this interval or the second
scene. The local 720p edition continues to use the previous runtime.

All three native checkpoint files and their stereo WAVs matched between
the optimized-only executable and the current native executable.
At browser field 10820 every paired 1280 × 720 screenshot matched.
Four additional runs each produced 192,192 stereo PCM frames. One trial
WAV matched a control byte for byte. The two controls diverged from each
other at sample frame 59,717, about 1.24 seconds into the capture.
Browser audio timing and waveform repeatability remain open.

### Browser disc timing and gameplay audio

The late defensive replay reads ten ISO cache chunks from two files,
`DATA/SOUNDDAT.DAT` and `DATA/SPCHDATA.DAT`. Six runs of the previous
720p edition issued the same 106 recorded SPU2 register writes. Only two
of those six WAVs matched the native replay. Injecting 40 ms of host delay
per chunk produced the same different waveform twice.

The CDVD and file-server read jobs used to advance the IOP clock by 1 ms
and poll again whenever a browser fetch was pending. Completing the
transfer at the scheduled guest cycle decouples the sound driver from
browser scheduling. Actual asynchronous media failures still retry before
writing guest memory. A synthetic ISO regression exercises the ordinary
CDVD job and both file-server destinations.

| 240-field replay from the same memory card | Last field | Native and browser WAV SHA-256 prefix |
| --- | ---: | --- |
| Defensive drive | 10118 | `c79f66231cfcaf51` |
| Late defense | 10820 | `e60d67a71f5e6d48` |
| Kick return | 9434 | `da7dc92764696e23` |

Each waveform contains 192,192 stereo frames at 48 kHz. All nine fixed
browser captures from the revised asynchronous reader matched their
native references, including 40 ms delayed reads in all three scenes
and five injected read failures during late defense. Native checkpoint
bytes also matched the preceding build for all three replays.

To exercise host latency in the packaged browser gameplay probe, set
`PLAYABILITY_DISC_DELAY_MS=40` and `PLAYABILITY_PCM_DIGEST=1`. Set
`PLAYABILITY_TRACE_DISC=1` to record the submitted field, byte offset,
length and start/end timestamps of reads through the browser callback.
Compare identical starting states, end fields and scripted input. The
WAV measures what the game generated. The existing AudioWorklet counters
measure how much audio reached the device in time.

The timing fix is available in the local `hd-preview/` launcher. The
regular original-uniforms edition retains its preceding runtime. The two
editions use identical artwork files. In an alternating 900-field drive,
the initial timing fix averaged 44.70–45.04 fields/s against 45.77–46.65
for the previous edition. Its slowest 60 fields ran at 28.65–30.01 fields/s,
against 34.52–37.70. Synchronous Blob range reads and a separate file
reader worker also failed to demonstrate a repeatable speed improvement.
The 59.94 fields/s NTSC target remains open.

The separate reader experiments and their native and browser evidence are
under `build/hd-disc-timing/`, `build/hd-disc-release/`,
`build/hd-disc-local/` and `build/production-cadence/disc-io/`.

A fresh Chrome profile booted the preview from just the selected ISO
and reached My Favorite Team at field 1500. The capture shows LSU's
replacement logo and Xbox A/X prompts at 1280 × 720. The downloadable
preview contains 21 files. Its ZIP passed CRC and release-manifest
SHA-256 verification.

The longer possession replay started at field 9803 and pressed Cross at
9827 and 9865 for 12 fields each. At 10740, the 720p browser and native
player had produced exactly 750,336 stereo frames, WAV SHA-256
`f8b00a4cac78cca24389b72197195148df7ba452f8a42a53e69a9950ad6b9eed`.
Both screenshots show the pass in flight with the same player positions.
The HD field logo differs as intended. Successive previous-edition runs
showed different points in the play at that same field. The browser
report is under `build/production-cadence/disc-timing/long-audio/`, with
the native WAV and image under `build/hd-disc-release/native-drive/`.

### Disc read cost in the huddle

A private 720p experiment ran the same direct file reader twice from the ISO
and twice with every requested chunk already in worker memory. Both paths
copied the same bytes into game RAM. Every warmed lookup hit. Preloading the
23 chunks took place before timing and required 5.75 MiB. This experiment
measures the potential benefit of eliminating file reads for this replay.

| Read source, in run order | Time inside 23 lookup/read calls | 900-field drive | Slowest 60 fields | Missing playback PCM |
| --- | ---: | ---: | ---: | ---: |
| Selected ISO | 555.46 ms | 49.82 fields/s | 31.59 fields/s | 17.37% |
| Preloaded | 0.20 ms | 49.86 fields/s | 35.39 fields/s | 17.38% |
| Preloaded | 0.15 ms | 48.03 fields/s | 33.15 fields/s | 20.27% |
| Selected ISO | 426.42 ms | 46.17 fields/s | 33.27 fields/s | 23.82% |

All four WAVs matched the 750,336-frame native reference. Even with every
read satisfied from memory, the drive remained below 59.94 fields/s.
The native reader made 108 requests totaling 1,042,432 bytes, including
ISO indexing. Most were 6 KiB or 10 KiB. Captures and the requested ranges
are in `build/hd-disc-budget/`.

For captures taken with `PLAYABILITY_TRACE_DISC=1`, the gameplay cadence
checker also reports the elapsed time with at least one browser read
outstanding. It clips reads to the measured window and counts overlaps
once. This metric includes time that the game and renderer can spend on
other work.

### Compiled IOP audio mixer preview

The possession replay executed two eleven-instruction IOP loops 750,080
times each. One scales signed sample words using the low 32 bits of a
product. The other adds sample words into an output buffer. With
`-DPS2_IOP_MIXER=ON`, the runtime checks the complete instruction
sequence in guest RAM before running whole iterations in compiled code.
The interpreter handles partial iterations, changed code, I/O addresses
and writes that could change code or the parameter during the batch.
Instruction probes also select the interpreter.

In the 937-field drive, the compiled path handled 729,324 scale and
727,225 addition iterations, equivalent to 16,022,039 guest instructions.
Snapshot bytes at field 10680 and native PCM at field 10740 matched the
interpreter. The native mixer test checks 4,096 register, memory and cycle
outcomes against single-stepping. In an isolated WebAssembly benchmark
of 3,072 sample blocks, the compiled loops took 3.30–3.36 ms against
38.52–39.92 ms for the interpreter. Each pass produced the same checksum.

| 720p gameplay replay | Interpreter fields/s | Compiled fields/s | Interpreter missing audio | Compiled missing audio |
| --- | ---: | ---: | ---: | ---: |
| Oregon at LSU defensive drive | 46.38–49.94 | 48.75–49.43 | 17.99–22.68% | 18.40–19.35% |
| Tulane at LSU fourth down | 48.56–48.76 | 47.36–49.17 | 18.54–18.94% | 18.33–20.81% |

All eight Chrome runs matched their scene's waveform and 720p screenshot.
A fresh ISO boot reached the LSU favorite-team screen at field 1500 with
the same image as the audio-timing preview. The build option is off by
default. The local `hd-compiled-audio/` edition and its 21-file ZIP include
the compiled path. The Wasm object from the integrated source matched
the packaged trial object byte for byte. Logs and the ZIP are under
`build/hd-iop-mix/`; browser reports are in
`build/production-cadence/iop-mix/`.

### Vector timing during the Oregon at LSU huddle

The Chrome worker trace attributed 3.58% of sampled time at fields
9932–9992 to decoding instruction operands for vector-unit stalls. Over
the full 900-field drive, the same call accounted for 0.48%. Each timing
calculation decodes nine instruction pairs, eight of which overlap the
calculation at the next address. The trial keeps 256 decoded pairs per
vector unit and checks both live instruction words on each lookup.
The existing timing calculation still handles lane dependencies, integer
loads, and reads that wrap around microprogram memory.

The cached path matched the original calculation at 189,440 addresses
across 74 captured programs, tested at both PS2 vector memory sizes.
The 937-field native possession replay produced the reference save state at
field 10680 and the reference PCM at field 10740. Private build and replay
logs are in `build/hd-vu-operands/`.

The NBA Street V3 browser port also reuses vector work across program
uploads. Its documentation describes a separate optimization for indirect
guest calls. NCAA already calls known static targets directly. The sampled
NCAA fallback call path is a separate candidate for measurement.
[NBA Street V3 browser implementation notes](https://github.com/recomp-code/street-recomp-v3#what-the-browser-version-does)

| 720p gameplay | Compiled-audio control, fields/s | Operand cache, fields/s | Control missing audio | Cache missing audio |
| --- | ---: | ---: | ---: | ---: |
| Oregon at LSU defensive drive | 50.09–50.83 | 51.21–51.43 | 16.04–17.24% | 14.01–15.75% |
| Tulane at LSU fourth down | 52.07–52.65 | 52.29–52.56 | 13.58–14.36% | 12.27–13.74% |

All eight runs used the same ISO, card and input sequence for their scene.
The final 1280×720 image and generated waveform matched within each scene.
The slowest 60-field window in the candidate drive reached 31.94–36.08
fields/s. In a fresh pair of full-drive profiles, the game worker spent
0.14% of its sampled time decoding operands for stalls in the control and
0.01% in the candidate. The earlier huddle spike did not repeat in the
control at the same field numbers. The packaged comparisons show a small
gain on defense and overlapping rates on fourth down. The normal launcher
still uses the previous release. Browser reports are under
`build/production-cadence/vu-operands/`.

### SPU2 reverb at 720p

The active-drive SPU2 capture has six active voices, 42 stopped voices
with nonzero pitch, and both stereo reverb returns muted. Stopped voices
still advance the decoder and can raise a cross-core sound-RAM interrupt.
The revised mixer instead reduces work in the 39-tap reverb filter.
It sums symmetric sample pairs before multiplying, omits zero taps and
preserves the clipped center coefficient during upsampling. A muted
return still advances its input and output histories and performs the
effect-memory and interrupt operations. Only its final convolution is
skipped.

A WebAssembly differential check matched 262,144 filter outputs across
both rates and all 64 ring positions, including 60,510 saturated outputs.
The native reverb fixture passed 2,260 cases. Two new stereo cases muted
one channel for 512 samples, checked the other channel, then compared
256 samples after unmuting with a continuously audible control.
The 937-field drive retained the reference WAV and full save-state
digests. Local logs are under `build/hd-spu-fir/`.

In the isolated WebAssembly replay, the median time for 96,000 stereo
frames dropped from 174.20 ms to 135.32 ms (18 measurements per build).
All PCM checksums matched. The test loads the active-drive sound state
and measures the mixer without subsequent register writes from the game.

| 720p Chrome replay | Previous preview, fields/s | Revised reverb, fields/s | Previous missing audio | Revised missing audio |
| --- | ---: | ---: | ---: | ---: |
| Oregon at LSU defensive drive | 49.40–51.23 | 50.45–51.14 | 15.48–18.68% | 15.89–16.66% |
| Tulane at LSU fourth down | 47.54–48.07 | 48.14–51.96 | 19.75–20.93% | 13.39–20.05% |

All eight runs matched their scene's generated waveform and final 720p
screenshot. The drive results overlap. The fourth-down measurements varied
by almost four fields/s between candidate runs. Reports and captures are
in `build/production-cadence/spu-fir/`.

### Xbox receiver markers in the gameplay preview

At the default internal scale and 1280×720 output, the thin letters on
the LB and RB passing targets lost strokes over the field. All five Xbox
targets now use larger, heavier lettering and a single gold border.
The Xbox and PS2-symbol captures differ only inside the three expected
target rectangles at Mascot Passing field 60150 (X, Y, B) and field
12480 (RB, LB, X). Both symbol-mode captures match the previous preview
pixel for pixel. The full prompt pack rebuilt from the verified texture
captures matches the bundled file.

The display probe accepts `packaged-receivers`, `packaged-receivers-symbols`,
`packaged-shoulders` and `packaged-shoulders-symbols`. Serve the two
receiver states alongside the player and the matching cards at the origin
root. Run `scripts/check_ncaa_display_probe.py CAPTURE_DIR --receivers` on
the four captures. The check validates the field, display mode, settings,
marker changes and every pixel outside the target areas.

The browser input poller reuses four packed pressure words per player.
The virtual-controller tests cover mixed keyboard and analog buttons,
signed high-byte values, release and state refresh. A 900-field defensive
drive retained its final screenshot and PCM digest. Release evidence is
in `build/hd-receiver-release/`.

### Resolution and draw-list cost with the receiver-marker preview

Four 900-field Oregon at LSU replays used the same checkpoint, inputs,
audio buffer and 1× internal rendering. In run order, 720p delivered
51.53 fields/s, 480p delivered 51.55 and 50.61, and 720p delivered 48.42.
Every run reached the same game audio digest. The two final images at
each output size matched. All four slowest 60-field windows included
field 9955. The output comparison supports retaining 720p as the default.

Set `PLAYABILITY_QUEUE_CALLS=1` when running the browser gameplay probe
to count main-thread WebGPU queue writes, bytes and submissions at each
distinct field callback. The cadence checker reports synchronous CPU
time in those calls for the whole replay and its slowest window. These
calls can return before GPU work finishes.

In separate instrumented 480p and 720p replays, both resolutions issued
2,732 writes and 900 submissions, transferring 2,754,847,468 bytes. The
calls occupied 12.53% and 11.65% of wall time respectively. In the
slowest windows those shares fell to 5.49% and 5.73%. The captures are in
`build/production-cadence/receiver-output/`.

### Tile-list construction at 720p

The renderer now writes the offset for each occupied tile, accumulates
the primitive count and resets the tile counter in one pass. A 240-field
native replay compared every emitted tile header and packed primitive
index. All 2,069 batches, 831,037 occupied tiles and 8,136,696 primitive
references matched, including the padding. The field-9983 save also
matched byte for byte.

An isolated WebAssembly benchmark replayed the recorded counts from all
2,069 batches twelve times per measurement. Across four measurements per
build in alternating order, median time fell from 138.04 to 84.10 ms
(39%). This measures preparing the tile headers, including reloading the
counts. Other rendering work and presentation are outside that interval.

| 720p Chrome replay | Previous fields/s | Revised fields/s | Previous missing audio | Revised missing audio |
| --- | ---: | ---: | ---: | ---: |
| Oregon at LSU drive | 46.38–49.64 | 47.34–49.54 | 17.81–23.22% | 18.04–21.93% |
| Tulane at LSU fourth down | 48.65–48.91 | 48.55–49.71 | 18.31–18.96% | 16.75–19.31% |

Each scene ran four times for 900 fields. Both builds produced identical
final screenshots and generated waveforms for each scene. The gameplay
rate ranges overlap and the revised renderer still misses the 59.94
fields/s target. The benchmark and native comparison are under
`build/hd-tile-lists/`. Browser captures and reports are under
`build/production-cadence/tile-lists/`.

In a separate instrumented drive, the revised build uploaded the same
2,754,847,468 bytes in 2,732 writes across 900 fields. A fresh ISO-only
boot matched the reference field-1500 menu screenshot and waveform.
The revised build is served at the local `/hd-gameplay-preview/` route.
All 16 files in the served manifest passed SHA-256 verification, and
the 21-member ZIP is in `build/hd-tile-lists/`.

### Memory used to load school and stadium artwork

The linear artwork registry in the gameplay preview contains 2,173 texture
keys. Hash tables, indexed images, swizzle tables and the two trailing
lookup words occupy 131,083,680 bytes in the GPU upload. The previous
loader grew a vector to hold the registry, then appended its two trailing
words. This last append moved the entire table to a larger allocation.
The loader now reserves space for both words before reading the registry.

Across four fresh Chrome profiles, the WebAssembly heap at this upload
was 435 MiB in both control boots and 256 MiB in both revised boots.
This measures WebAssembly linear memory at the upload, not the browser's
total memory or GPU allocation. All four runs uploaded the same table size. Time from Play to the first field was 1.21–1.33 seconds in
the controls and 1.19–1.27 seconds in the revised boots. Each reached
the same field-1500 favorite-school screen and produced the same WAV.

Two 900-field gameplay checks on the revised build matched the previous
preview's final 720p image and generated waveform for Oregon at LSU and
Tulane at LSU. The games ran at 50.87 and 52.33 fields/s, with 16.07%
and 13.07% missing live PCM respectively. The slowest 60-field windows
ran at 33.58 and 39.44 fields/s. Each ended with a 313.625 MiB
WebAssembly heap. Local reports are in `build/hd-registry-startup/cold/`
and `build/production-cadence/registry-startup/`.

The previous build ended the Oregon at LSU drive with a 521.94 MiB heap.
The revised build used 208.31 MiB less at that same field. The paired
control reached 50.02 fields/s. This comparison establishes a lower
memory requirement; more timed runs are needed to distinguish any
gameplay speed change from run-to-run variation.

The revised ISO-only build is available on the local
`/hd-gameplay-preview/` route. All 16 served files matched the release
manifest. A fresh team-picker sweep on this build matched all 196 current
and 101 historical selections. The per-frame reports and captured artwork
are under `build/hd-registry-startup/roster/`.

### Field artwork and texture decoding in the lower-memory preview

In four 900-field Oregon at LSU replays, the stadium artwork changed
697,484 pixels in the final 1280×720 screenshot. Repeat captures matched
within each setting. HD menu text and Xbox prompts were enabled in every
run. The generated audio matched across both settings.

| Stadium art | Match jobs through exit | Fields/s | Slowest 60 fields/s | Missing live PCM |
| --- | ---: | ---: | ---: | ---: |
| On | 220,742 | 49.54–51.29 | 31.07–34.86 | 15.18–18.82% |
| Off | 68,021 | 50.70–51.52 | 31.05–36.11 | 15.00–17.05% |

The stadium pack stays enabled. Removing it cut the scheduled matching
work by 69%, but the defensive huddle remained slow. Reports are in
`build/production-cadence/registry-field/`.

A separate set of six full-art replays tested 64, 128 and 256 threads per
GPU workgroup. The probe recorded the actual specialization constants
on the texture decode and replacement-match pipelines. Every size matched
the reference screenshot and generated waveform. Mean rates were
46.82–49.93, 48.69–49.28 and 48.96–49.53 fields/s respectively.
The first 64-thread measurement overlapped a compiler run. The other
64-thread run reached 49.93 fields/s. The slowest 60 fields at 256
threads dropped to 28.04 fields/s in one
run. These results support retaining the 64-thread default on the test
Mac. Reports are in `build/production-cadence/registry-decode/`.

### SPU2 interrupt checks during mixing

In the earlier operand-cache Chrome trace, sound-RAM interrupt checks
accounted for 3.88% of emulation-worker self samples during fields
9932–9992. IRQ registers cannot change within a mixer tick. The mixer
already recorded each core's enabled, unlatched target for the voice
decoder. The revised code uses the same targets for input reads, reverb
accesses and capture-ring writes. A match runs the original interrupt
logic in core order. DMA and register writes retain their existing checks.

In the isolated Wasm replay of the drive's audio state, mixing 96,000
stereo frames took a median 121.80 ms across 18 measurements, down from
135.67 ms. Each run produced the same PCM checksum. A 937-field native
drive also matched the prior waveform and the field-10680 save state
byte for byte. The 2,260 reverb cases and 86 routing cases passed,
including 20 new checks for both cores watching input and capture rings,
wrapped IRQ addresses and the two unused rings. Local results are under
`build/hd-mixer-irqs/`.

At 720p output, a stopped field-3960 capture of Oregon State in Play
Now shows the difference between internal resolution and postprocessing.
The 2× renderer resolves the teeth and outline more clearly than the 1×
renderer. Smooth edges at 1× softens the edge but introduces speckling
along fine strokes. Two experimental filter kernels sampled a shorter
span or used the output pixel spacing. Both reduced crop error against
the 2× image slightly. The 2× capture is a visual comparator, not a PS2
accuracy reference. Neither kernel is enabled in the launcher. See
`build/hd-menu-sampling/720p-menu-detail.png` and the individual captures
under `build/hd-menu-sampling/browser/`.

| 720p browser replay | Previous fields/s | Revised fields/s | Previous missing PCM | Revised missing PCM |
| --- | ---: | ---: | ---: | ---: |
| Oregon at LSU drive | 49.98–50.18 | 51.24–51.44 | 16.89–17.97% | 14.94–15.48% |
| Tulane at LSU fourth down | 51.59–51.85 | 51.91–52.00 | 13.22–14.06% | 12.91–13.29% |

All eight gameplay replays matched each scene's reference screenshot and
generated waveform. The revised build's slowest 60 fields reached
35.00–36.18 fields/s on the drive and 39.36–40.37 on fourth down.
A fresh ISO boot matched the field-1500 menu screenshot and generated
audio. Its Display settings expose separate internal and output resolution
controls. Changing internal detail before starting retained the selected
ISO and 720p output. The original-uniforms gameplay preview now serves
this build at `/hd-gameplay-preview/`. All 16 files in the served manifest
and all 21 ZIP members passed verification. Gameplay reports are in
`build/production-cadence/mixer-irqs/`.

A separate Chrome CPU trace attributed 1.28% of game-worker samples
over the full control drive and 2.08% during fields 9932–9992 to stacks
containing the named IRQ check. Neither revised interval recorded a sample
in that function. Sampling can miss infrequent calls or attribute inlined
instructions to the caller. These traces are separate from the timing runs.

### Checking the two compiled VU0 programs

The web runtime compares the complete live program against its compiled
copy on every entry. A SIMD128 implementation compares 64 bytes per
iteration and handles the final bytes separately. This preserves
interpreter fallback when DMA or a restored game state changes even a
single instruction byte. The two NCAA programs are 352 and 272 bytes.
A WebAssembly test flipped every bit individually at 16 alignments and
detected all 79,872 mutations. Restoring each bit made the program match
again. A separate test exercised every comparison length from 0 to 352
bytes, including a differing byte immediately beyond the comparison.

For equal programs the standalone WebAssembly comparison took a median
25.18 ns against 48.01 ns with the previous code. In separate whole-drive
CPU traces, 1.43% of the previous game worker's samples were attributed
to memcmp under the VU run function. The trial recorded zero such
samples. The SIMD instructions themselves are included in caller time.

| 1280 × 720 replay | Previous fields/s | Trial fields/s | Previous missing audio | Trial missing audio |
| --- | ---: | ---: | ---: | ---: |
| Oregon at LSU, three runs each | 49.77–50.65 | 49.41–50.72 | 16.74–18.08% | 16.54–18.66% |
| Tulane at LSU, two runs each | 51.54–51.79 | 50.81–52.23 | 13.86–15.02% | 13.55–15.82% |

All ten final screenshots and generated waveforms matched their
respective scene references. A fresh ISO boot matched the field-1500
menu and audio. The compiled-code check is in the runtime source. The
published local gameplay preview stays on the prior SPU2 build because
whole-game cadence and live audio showed no consistent improvement.
The first control drive overlapped the end of a storage cleanup. The
extra control/trial pair also showed overlapping performance across the
experiment. Build evidence is in `build/hd-vu0-identity/` and individual
gameplay reports are in `build/production-cadence/vu0-identity/`.

### Local ISO read size during gameplay

The gameplay probe's `PLAYABILITY_TRACE_DISC=1` option now records both
runtime chunk requests and the number and size of slices requested from
the selected ISO file. File slice bytes describe the browser API requests.
The operating system can satisfy them from its cache. The pending-time
metric counts overlapping browser read promises once and does not include
the interval before the browser receives a request.

An experimental launcher grouped local reads into 1 MiB pages and kept
the eight most recently requested pages. The production reader fetches
256 KiB chunks. The four-run comparisons used 1280 × 720 widescreen, 1×
internal detail, seven artwork groups, HD lettering and Xbox prompts.

| Replay | Production fields/s | Trial fields/s | Production missing audio | Trial missing audio |
| --- | ---: | ---: | ---: | ---: |
| Oregon at LSU | 50.25–52.07 | 50.34–50.70 | 14.28–16.75% | 16.11–16.90% |
| Tulane at LSU | 52.26–52.60 | 50.98–52.55 | 12.04–13.70% | 13.33–15.18% |

In an additional Oregon replay pair the browser requested 22 slices
totaling 5.5 MiB with the production reader and 15 slices totaling
15 MiB with the trial. Their pending times were 439 and 448 ms. In
Tulane the corresponding totals were 10 slices and 2.5 MiB versus seven
slices and 7 MiB. All ten runs matched the final reference image and
generated waveform for their scene. The launcher retains the 256 KiB
reader. Reports are in `build/production-cadence/disc-pages/`.

Across the initial four production replays, the wall time required to
reach the NTSC target would have to fall by 2.10–2.90 seconds per replay.
Browser read promises were outstanding for only 0.14–0.38 seconds.
Further work on the huddle should measure the worker's wait before the
browser starts a read and the CPU time spent between reads.

A separate VU0 experiment wrote the architectural constants VF0 and VI0
after the first instruction pair of each compiled program. It produced
identical registers and VU memory in 58,944 comparisons. Median time to
replay 614 captured blocks 120 times moved from 45.42 ms to 45.00 ms.
This small isolated difference does not warrant a launcher change.
The benchmark results are in `build/hd-vu0-constants/bench.log`.

### Where the game worker waits for the ISO

Set `PLAYABILITY_TRACE_DISC_WAITS=1` on a packaged gameplay probe to
record waits in the game worker as well as reads in the browser. This
requires a runtime built with the worker wait trace. The probe uses the
page and worker performance time origins to align their clocks. The
cadence report pairs overlapping waits and reads by ISO offset and clips
them to each field window. Unmatched waits and waits for a free cache slot
have separate totals. Times include scheduling and callback delivery.

| 720p gameplay replay | Worker waiting for ISO | Before the browser read | During the read promise | After the read promise |
| --- | ---: | ---: | ---: | ---: |
| Oregon at LSU, first run | 535.37 ms | 14.70 ms | 510.97 ms | 9.70 ms |
| Oregon at LSU, repeat | 510.06 ms | 3.87 ms | 499.60 ms | 6.59 ms |
| Tulane at LSU, fourth down | 121.30 ms | 14.48 ms | 105.97 ms | 0.85 ms |
| Oregon at LSU, 40 ms added per read | 1064.32 ms | 16.92 ms | 1043.72 ms | 3.66 ms |

The two ordinary Oregon drives reached 51.43 and 51.08 fields/s. Their
slowest 60-field windows included 476 and 479 ms of worker ISO waits.
In the delayed run the overlapping wait grew by more than half a second.
All four runs reproduced the previous 720p final screenshot and generated
waveform for their scene. The unmodified local launcher remains available
while the probe build is used for measurements. Reports are under
`build/production-cadence/worker-disc/`.

A separate compiled-VU0 experiment tested the sticky arithmetic flags
once on program entry and dispatched to a specialized instruction sequence
when all three bits were set. In 614 captured calls that condition was
true on entry 475 times. The trial passed 58,944 complete register and
memory comparisons. Its median isolated replay time was 48.32 ms, compared
with 48.22 ms for the existing instruction checks. The experiment stays
out of the runtime. See `build/hd-vu0-dispatch/bench.log`.

A separate experiment preloaded the exact 22 ISO chunks requested during
the Oregon drive (5.5 MiB) before starting its timer. The two warmed
replays served every gameplay chunk from memory. Worker ISO wait fell to
12–14 ms from 390–442 ms, and the slowest 60 fields reached 36.20–41.15
fields/s versus 32.46–37.05. Whole-drive cadence and missing audio
overlapped. The warm runs reached 50.46–51.80 fields/s and the controls
49.60–52.39 fields/s. This measures the benefit of knowing the reads in
advance and excludes the cost of preparing the cache.

Using the other matchup's read list served only three of 22 Oregon reads
and three of ten Tulane reads during gameplay. All seven warmup and
control runs matched the reference screenshot and generated waveform.
The launcher keeps the ordinary reader. Reports are in
`build/production-cadence/worker-disc-warm/`.

### Native IOP feedback filter

After the two existing sample-mixer loops had been compiled, the Oregon
drive still executed 86,406,084 interpreted IOP instructions. A record
of 937 fields showed an 18-instruction feedback filter at IOP address
0x62A90 running 375,040 times, or 7.81% of those instructions. Its two
products combine the previous output and the incoming sample. The guest
adds their low words, shifts the signed sum right by ten bits, and writes
the result back to the filter and the output stream.

With `PS2_IOP_MIXER` enabled, the runtime checks all 18 instruction
words and executes as many complete iterations as the IOP cycle budget
allows. It falls back for non-RAM buffers, writes over the code itself,
a pending kernel switch, or entry through a branch delay slot. Parameters
and input are read again each iteration so overlapping buffers retain the
guest's read and write order.

The mixer regression covers 6,144 register, RAM and cycle comparisons
against one-instruction interpretation. New cases include partial
budgets, modified shift instructions, overlapping data and self-modifying
code through an aliased address. The native drive matched the reference
937-field WAV and field-10680 snapshot byte for byte. The compressed IOP
instruction counts and native results are under `build/hd-iop-feedback/`.

A second native instruction count for the same drive recorded 79,983,630
interpreted IOP instructions. The filter eliminated 6,422,454 interpreter
dispatches (7.43% of the previous total) while preserving both the audio
and snapshot hashes. In an isolated WebAssembly comparison, 3,072
streams of 256 samples took a median 8.49 ms with the compiled loop and
80.40 ms with interpretation. Both produced checksum `eca9593e`.

| 720p browser replay | Previous fields/s | Compiled filter fields/s | Previous missing audio | Compiled filter missing audio |
| --- | ---: | ---: | ---: | ---: |
| Oregon at LSU | 49.95–50.09 | 50.07–50.50 | 16.77–17.81% | 15.56–17.80% |
| Tulane at LSU, fourth down | 51.65–52.11 | 51.90–52.58 | 13.79–14.34% | 11.85–13.29% |

The eight alternating browser runs matched their scene's final image and
generated waveform. The compiled filter's slowest 60 fields varied from
28.99 to 35.84 fields/s in Oregon at LSU. A fresh ISO boot matched the
reference field-1500 menu and WAV. The original-uniforms preview now
serves the compiled filter with the previous artwork and Xbox prompts.
All 16 served files and all 21 ZIP members passed integrity checks. The
NCAA web build script enables the IOP mixer by default. Set
`PS2_NCAA11_IOP_MIXER=OFF` to build an interpreter comparison.
Gameplay reports are in `build/production-cadence/iop-feedback/`.

The instruction counts also identify a 41-instruction loop beginning at
0x623C4. It ran 375,040 times in the captured drive. Its remaining
15,376,640 dispatches make it a candidate for the next native audio pass.

### Compiled IOP stereo delay

The Oregon at LSU drive runs a 41-instruction stereo delay loop at
IOP address 0x623C4. The compiled path checks every instruction word,
respects the remaining cycle budget and preserves the order of loads
and stores when delay lines, gains, scratch or output overlap.

Over the same 937 game fields, interpreted IOP instructions fell from
79,983,630 to 66,379,871 (17.0%). The WAV and saved state matched the
previous build byte for byte. The mixer test passed 10,240 randomized
CPU, memory and cycle comparisons, including 4,096 stereo-delay cases.
The remaining IOP profile records 18,828,180 instructions in the
sample conversion loop at 0x66C08 through 0x66D10.

The menu registry audit matched 265 source textures from the game ISO to
their intended HD replacements. These cover all 120 FBS and 78 FCS menu
marks, 22 conferences, five championships, 34 bowls and six team groups.
This check compares the selected replacement pixels against the supplied
logo library and the project artwork for marks absent from that library.

| 720p browser replay | Previous fields/s | Stereo delay fields/s | Previous missing audio | Stereo delay missing audio |
| --- | ---: | ---: | ---: | ---: |
| Oregon at LSU | 50.29–51.26 | 52.14–52.69 | 15.66–16.54% | 12.25–13.17% |
| Tulane at LSU, fourth down | 52.55–52.60 | 52.14–52.72 | 12.20–12.43% | 12.07–12.50% |

In eight alternating Chrome runs, the final 1280 × 720 images and
generated PCM matched for both scenes. Oregon's slowest 60-field
window improved from 33.09–34.52 to 37.76–39.12 fields/s. Tulane's
cadence and missing audio varied within overlapping ranges. Browser
reports are in `build/production-cadence/iop-stereo/`.

In an isolated WebAssembly test of 3,072 streams, the stereo loop took
a median 33.98 ms compiled and 181.73 ms interpreted. All eight passes
returned checksum `2bda5c23`. A cold ISO boot matched the reference
menu image and WAV. The local launcher now serves this build. All 16
served files and all 21 members of the downloadable ZIP passed checks.

### Compiled IOP sample conversion and field logo coverage

On the 937-field Oregon at LSU replay, the sample conversion loop at
0x66C08 through 0x66D10 ran 369,180 times. The compiled path converts
and interpolates unclipped PCM samples and clears consumed accumulator
words. It charges 51 guest instructions per completed iteration. The
interpreter handles saturation, overlapping buffers, short cycle budgets,
and modified guest code. Across the full replay, IOP dispatches fell from
66,379,871 to 50,147,846 (24.5%). The WAV and saved state matched the
previous build byte for byte.

The regression passed 14,336 register, RAM and timing comparisons.
The 4,096 new cases include extreme signed samples, clipped samples,
aliased buffers and interruptions during an iteration. An isolated
WebAssembly test of 3,072 streams took a median 53.58 ms compiled and
217.21 ms interpreted. All eight runs produced checksum `209e0b9c`.

| 720p Chrome replay | Previous fields/s | PCM conversion fields/s | Previous missing audio | PCM conversion missing audio |
| --- | ---: | ---: | ---: | ---: |
| Oregon at LSU | 51.55–52.59 | 51.98–52.28 | 12.94–13.90% | 12.87–13.13% |
| Tulane at LSU, fourth down | 51.86–52.65 | 51.96–52.64 | 11.85–13.19% | 12.10–12.97% |

The slowest 60-field Oregon window increased from 36.50–37.96 to
40.08–40.63 fields/s. Average rates overlapped in both replays.
Each scene kept its reference final image and PCM hash across all eight
runs. A fresh ISO boot matched the reference field-1500 menu and WAV.
The local preview serves this build with all 16 manifest files and all
21 ZIP members verified. The gameplay reports are in
`build/production-cadence/iop-pcm/`.

The field registry audit compares the shipped texture selected by each
mapped ISO field plane against its intended school or atlas artwork.
Across 672 field meshes, 2,016 replacements matched pixel for pixel,
including field artwork for all 198 roster schools. The pack retains
111 atlas planes and 57 invisible planes. The report separately lists
284 meshes outside the school mapping, including bowl, venue and generic
marks. This verifies texture selection in the pack. The two gameplay
replays provide visual checks for their respective venues.
The per-plane report and dispatch counts are in `build/hd-iop-pcm/`.

### 720p play-call lettering and gameplay profiling

The menu font builder also draws 65 play-call glyphs from IBM Plex Sans
Condensed Medium into the 128 × 125 active rows of UIS_FONT slot 0 at
4×. The mask preserves the game's UV cells, placement and advances.
The combined font pack starts with `N11MENU2` and carries the previous
menu mask followed by the play-call mask. The launcher also accepts
the original `N11MENU1` mask. The HD menu lettering setting controls both.

At field 9808 in Oregon at LSU, the two 1280 × 720 captures differed in
9,374 pixels. The package line and footer instructions changed. The
Oregon logo, scoreboard strip, formation heading, player alignment and
the two checked Xbox button regions matched. Screenshots and a close-up
are in `build/hd-play-lettering/`.

An instrumented 900-field replay of the preceding PCM build attributed
25.02% of sampled main-thread time to WebGPU buffer writes, 18.66% to
the GS vertex routine including inlined work, and 14.58% to batch
emission. The game worker spent 20.66% of its sampled time in a queue
wait and 2.59% in the ISO reader wait. In the slowest 60 fields
(9930–9990), the ISO wait accounted for 23.64% of that worker's time.

Two private launcher experiments retained the reference PCM and final
images in all sixteen gameplay comparisons. Letting two fields await a
refresh acknowledgement reduced distinct fields observed per browser
refresh. Oregon delivered 46.32–46.42 observed fields/s compared with
50.61–51.28 in the controls. Tulane delivered 38.07–42.83 compared with
47.76–47.83. Reading local ISO slices in a dedicated FileReaderSync
worker directly into shared Wasm memory also produced overlapping
full-drive rates. Oregon reached 51.03–52.14 fields/s compared with
51.74–52.48 in controls. Tulane reached 52.01–52.17 compared with
52.09–52.15. The preview retains the existing presentation and ISO reader.

A WebGPU upload benchmark compared direct shared-buffer writes with
copying into a reusable nonshared JS array first. Median synchronous
copy-and-write costs increased from 0.483 to 0.519 ms for 1 MiB and
1.413 to 1.543 ms for 3 MiB. Each batch passed a GPU readback check.
These isolated timings exclude game rendering. The traces, comparisons
and upload benchmark are in `build/hd-pcm-profile/`.

The released font build reached 52.23 fields/s in Oregon at LSU and
52.78 in Tulane at LSU. Missing playback audio measured 12.44% and
11.51%. Both generated waveforms matched their previous release hashes.
All 16 served files and all 21 ZIP entries passed verification.

### Native SNDDRV block copy and font inventory

The captured Oregon at LSU drive entered the 36-instruction copy loop
at IOP address 0x61BF4 322,300 times. The native implementation copies
disjoint buffers directly. For overlapping buffers it retains the
original sequence of eight word loads followed by eight stores. It
also retains the final eight guest registers, the branch result and
the 36-cycle cost. Short slices and code or address guard failures
fall back to the interpreter.

Across the same 937 fields, IOP interpreter dispatches fell from
50,147,846 to 39,680,486 (20.9%). The audio and checkpoint matched
byte for byte. The mixer test passed 18,432 register, memory and
timing comparisons, including 4,096 block-copy cases. The native
port script now selects the same NCAA audio and VU0 compiler options
as the web build, including the interpreter comparison switches.

The font inventory decoded 18 atlases across FONTS.DAT and UIS_FONT.DAT.
Five UI atlases matched the active rows of 241 saved GS texture captures
across the available scenes. All five already have HD mappings. The
remaining 13 are decoded and await a matching captured draw. Run
`scripts/audit_ncaa_font_atlases.py ISO CAPTURE_DIRECTORY OUTPUT_CSV`
to update the inventory when additional scenes become available. The
dimensions, glyph counts, pixel hashes and example captures are in
`docs/hd/font-atlases.csv`.

Chrome ran two paired trials per build and matchup at 1280×720 with
Xbox prompts and the HD artwork enabled. Oregon averaged 52.28–52.35
fields/s with native block copy and 52.40–52.43 with the previous
build. Tulane averaged 52.04–52.33 and 52.16–52.32 respectively.
The final image and generated PCM matched the previous build for
both drives. Live audio still missed 12.35–14.68% of requested
samples on the new build. The reduced interpreter work did not
produce a measurable improvement in overall gameplay speed here.

### Sampling small texture draws directly at 720p

The browser renderer can decode a source texture into a GPU buffer once
and reuse that buffer across many samples. On lightly used textures the
decode costs more than reading the original texels during rasterization.
At 1× internal resolution the NCAA launcher now requires the summed
scissor-clipped draw bounds for a setup to cover at least 75% of the
texture area before scheduling an ordinary decode. Those bounds estimate
sampling demand and can overlap. HD replacement matching runs first.
Use `PS2_DECODE_MIN_COVERAGE=0` to reproduce the previous behavior.

| 900-field Chrome replay at 1280×720 | Previous fields/s | 75% threshold fields/s | Previous missing audio | 75% threshold missing audio |
| --- | ---: | ---: | ---: | ---: |
| Oregon at LSU | 52.27–52.76 | 54.77–54.85 | 11.61–13.13% | 8.67–8.80% |
| Tulane at LSU | 52.73–52.81 | 54.37–54.48 | 11.94–12.00% | 9.29–9.51% |

Each condition ran twice per matchup with isolated Chrome profiles, HD
artwork, Xbox prompts and the same scripted inputs. The final images
and generated stereo PCM matched by matchup. Playback still ran short
of samples. The two additional Oregon runs with
`PLAYABILITY_COMPUTE_DISPATCHES=1` counted 24,018 ordinary decode
dispatches and 55,034,608 workgroups at baseline, versus 3,474
dispatches and 1,957,376 workgroups with the threshold. All other
compute entry points recorded the same dispatch and workgroup counts,
including 11,050 HD replacement dispatches.

In single follow-up runs per matchup, increasing the threshold to 300%
produced 54.68 and 54.28 fields/s in Oregon and Tulane respectively.
At 1000% the rates were 54.13 and 54.15. Disabling ordinary decodes
entirely with `PS2_DECODE=0` produced 53.00 and 53.80. All six captures
retained the corresponding final image and PCM digest.

The first launcher candidate set the threshold in JavaScript after
libc had read its environment. Its ordinary-launch GPU trace still
recorded the baseline 24,018 decodes. The web host now copies the
launcher's selected resolution, audio-buffer setting and decode
threshold into libc at Play time, before initializing graphics and
audio. With no threshold in the URL, the rebuilt launcher reproduced
the explicit 75% run's complete compute dispatch counts. Separate
uninstrumented release runs delivered 54.66 fields/s in Oregon and
54.26 in Tulane, with 8.87% and 10.39% missing playback samples.

The rebuilt launcher's screenshots and generated audio matched the
control at fields 9960 and 10200 within the Oregon drive, at both
matchup endpoints and at the field-1500 ISO boot menu. A separate
launch changed the internal renderer to 2× and sound buffering to
160 ms in Settings before Play. Chrome observed SCALE=2 in the compute
pipelines, a 160 ms audio target and no 1× decode override. The verified
ZIP, 23 gameplay reports and screenshot hashes are under
`build/hd-decode-coverage/`.

### Audio recovery during the 720p gameplay replays

After an isolated underrun, incoming PCM can resume at the opposite
polarity from the sample fading out on the device. The worklet now
crossfades the last device output into 64 fresh stereo frames (1.33 ms
at 48 kHz). It consumes those frames at their original rate. A test
that reverses both stereo channels during recovery failed on the
previous worklet and passes with the crossfade. Across five synthetic
gap positions the largest adjacent sample change fell from 1.827240 to
0.028551 on the normalized device output. After recovery both channels
again match the exact signed-16-bit source scaled by 1/32768.

In separate instrumented Chrome runs the Oregon replay recorded 18
quick recoveries and Tulane recorded 11 through the last audio report.
At those same transitions the largest first-sample change measured
0.02477 before blending and 0.000387 after in Oregon, and 0.01590 and
0.000248 in Tulane. The preceding gap still occurs.

The worklet now reports how many missing output frames occurred with
PCM queued while waiting to refill. The checker reports that time
separately from time spent with an empty ring, using the write position
observed at the start of each audio callback. Run
`node scripts/test_web_audio.mjs` to check startup, stereo recovery,
pause, device resets, counter wrap and steady PCM.

The baseline 80 ms versus 160 ms buffer comparison used two runs per
setting per matchup. Oregon missed 9.98–10.65% of device frames at
80 ms and 7.79–9.54% at 160 ms. Tulane missed 9.92–10.30% and
9.40–9.95% respectively. Both buffer sizes had underruns, and the
launcher keeps the lower-delay 80 ms default. Oregon's worst reported
audio intervals clustered around fields 9896–9975 and Tulane's around
16624–16718 in those runs.

An eight-run private experiment allowed audio to resume with 24 ms of
queued PCM after a previously steady stream had faded to silence.
In the two Oregon trials, the longest completed gaps inside the timing
window increased from 189–207 ms to 223–290 ms. In Tulane they decreased
from 156–164 ms to 129–140 ms. Both matchups had more completed gaps
with the shorter refill. The shipped worklet retains the 60 ms refill
after the tail has faded.
