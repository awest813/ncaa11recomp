# NCAA Football 11 PS2 method 5 and 720p source pilot

The offline decoder handles the mode-0 EA Madden Huffman and LZ blocks found in
both pilot archives on the audited US disc (`SLUS_219.32`, ISO SHA-256
`a8d633c1f0e9d408dbc2adbe86eeca75ff6a84bf1363b18d59dc39eb4444a345`).
All 1,601 decoded records matched their TERF COMP lengths and SHA-256 hashes
from a separately run reference decoder. Mode 1 *inside* the method 5 bitstream
and TERF compression method 1 still need decoder work. [QuickBMS TERF method
dispatch](https://aluigi.altervista.org/bms/madden_terf.bms) ·
[Reference decoder revision](https://github.com/RayneDuarte/Madden-NFL-07-Decompressor/tree/02ca378eb7d2a1248fd8f2a084ba63a629266a53)

| Archive | Method 5 records | Image descriptors | Additional findings |
| --- | ---: | ---: | --- |
| `DATA/UIS_TMLO.DAT` | 401 | 401 | 401 blank MMAP group names |
| `DATA/UNIFORM.DAT` | 1,200 | 33,690 | Six empty slots and one palette-only record at 837 with 12 palette descriptors |

```sh
python3 scripts/audit_ncaa_method5.py games/ncaa11/disc.iso build/hd-method5/catalog
python3 scripts/extract_ncaa_menu_background.py games/ncaa11/disc.iso build/hd-method5
```

The audit streams one record at a time and can take several minutes. It writes
record hashes, archive offsets, MMAP group names, child dimensions and payload
hashes, and summary counts. Supply `--reference` with an independently produced
CSV containing `container,record,decoded_sha256` to verify each decoded record.
The MMAP names include `TORSOSLEEVE`, `HELMET`, `HIPTHIGH`, `NUM0` and `DECAL`.
Each name labels a group. The catalog keeps descriptor indices separately until
the material and mip relationships are verified.

## First school, conference, and uniform mappings

| Archive and slot | Observed identity | Evidence |
| --- | --- | --- |
| `UIS_TMLO.DAT` 5 | Arkansas Razorbacks logo | 16,384 RGB pixels match the left logo at stadium introduction field 82199, GS draw 400. |
| `UIS_TMLO.DAT` 44 | LSU Tigers logo | 16,384 RGB pixels match Game Modes field 6420, GS draw 5 and the stadium introduction field 82199, GS draw 414. |
| `UIS_TMLO.DAT` 338 | SEC conference logo | 16,384 RGB pixels match the center logo in the same stadium introduction, GS draw 422. |
| `UNIFORM.DAT` 25 | Arkansas red jersey and helmet bundle | Complete read in Arkansas–LSU Battle for the Golden Boot replay. Jersey texture reads ARKANSAS and the helmet carries the Razorback. |
| `UNIFORM.DAT` 233 | LSU white jersey and gold helmet bundle | Complete read in the same replay. Jersey texture reads LSU and the helmet carries both LSU and the Tiger. |

Use the decoded SHA-256 and descriptor payload hashes in the catalog when
applying these mappings. Continue with one verified capture per selected
school and jersey choice. The
rivalry trace also overlaps slots 24, 26, 232 and 234 at sector boundaries.
Use exact record byte ranges before assigning runtime identity. Record the
selectable uniform name and variant, per-material descriptor indices, and
numeric team and conference IDs as separate evidence becomes available.

The [pilot asset registry](pilot-asset-mappings.csv) extends the first pass with
ten more school logos and uniform records for Arkansas, LSU, Oklahoma State,
Ole Miss, Oregon, and Tulane. Logo rows use exact RGB texture matches and the
on-screen team labels. Uniform rows distinguish full runtime record reads from
identities visible in the decoded jersey atlas. Descriptive colors record the
art present in each slot. The verified menu labels are LSU Home (233) and Away
(234), and Oregon Home (352), Away (351), Alternate H1 (353), Alternate A2
(354), Alternate H3 (355), and Alternate A4 (356). The program read the H1 and
H3 records both in their labeled previews and after starting a match. It read
the A2 and A4 records in their labeled uniform previews. More teams and the
numeric team IDs remain open.

From Select Controller, choose the team's side, press Circle to open
Uniforms/Playbooks, then use Left and Right on Uniform. The opponent uniform
affects the available choices. Selecting LSU Away made Oregon's Away choices
available. LSU's white jersey uses the game's Home label.

Use `scripts/match_ncaa_asset_captures.py` with GS texture dumps and CDVD stream
logs to compare record hashes and calculate full read coverage. The uniform
preview script exports the highest-resolution hip and thigh, torso and sleeve,
and helmet atlases of the supported group layout.

```sh
python3 scripts/match_ncaa_asset_captures.py games/ncaa11/disc.iso \
  --capture build/hd-720p/team-d --uniform-trace build/hd-720p/uniform-d/run.log
python3 scripts/extract_ncaa_uniform_preview.py games/ncaa11/disc.iso \
  build/hd-720p/local-uniform-preview 233 234 351 352 355
```

## Game Modes chalkboard

The export is `game-modes-chalkboard-original.png`, a 300×210 RGBA master from
`DATA/UIS_MMBG.DAT` slot 18, descriptor 0. Outer TERF compression is zero. MMAP
mode 3 decompresses into packed 4-bit indices, low nibble first, and a 16-entry
RGBA palette. The source preserves the original frames' background layer and
exports palette alpha with the PS2 0x80 opaque value mapped to 255. The JSON
alongside the master records record, packed-index, palette, RGBA and PNG hashes.

The captured 512×256 GS texture's top-left 300×210 region matches all 63,000
source RGB pixels. Draws 1–3 in the Game Modes field at 6420 reuse it. The
central draw samples approximately `(0, 0)–(298, 209)` over logical coordinates
`(-107, -1.9)–(747, 226.7)`. The PPM capture covers RGB. PNG alpha comes from
the source palette.

The 6× Lanczos upscale is 1800×1260, covering the original stretched draw without
changing its UV coordinates. The native test boots with the widescreen settings
card, opens Game Modes and saves a checkpoint at field 2200. A private probe
runs the game's GS draw commands with 2× rasterization and the standard blit
shader on a 1280×720 offscreen target. It substitutes the chalkboard sampler
only after the renderer verifies the complete 300×210 source RGBA. The existing shader paths
still draw the title, logo, whistle, text and highlights.

At field 2204, the missing-texture fallback is byte-identical to stock. The
upscale changes 620,586 presentation pixels. A second run accepts Down and
shows Dynasty Mode selected with the HD chalkboard at field 2236. Images and
the JSON validation report are in `build/hd-720p/pilot`. The comparison runner now uses the same GPU texture verification as the
browser.

The comparison runner requires Pillow and the existing native Ninja build.
Use a fresh output directory and a matching widescreen checkpoint and card.

```sh
python3 scripts/probe_ncaa_chalkboard_hd.py games/ncaa11/disc.iso \
  build/hd-720p/wide-modes/modes.state build/native-ncaa11 build/chalkboard-replay \
  --card build/hd-720p/wide-modes/card.ps2
```

## Web launcher

Enable **Settings → Display → HD chalkboard** before pressing Play. This
setting is optional and applies to the supported NCAA Football 11 US ISO with
WebGPU. The launcher reads and verifies a 30,572-byte archive record and uses
high-quality browser resampling to make the 1800×1260 replacement. The art is
generated locally from the ISO. The renderer compares every pixel of the live
PS2 texture, including its palette alpha, before it uses the replacement. UVs,
subsequent rendering passes, and other assets use the game's existing paths.
The local source offset is tied to the audited ISO layout. A different hash
or an unavailable replacement falls back to the original.

The Chromium test selected the ISO through the launcher picker and restored
the in-game widescreen settings at the Game Modes checkpoint. WebGPU presented
an actual 1280×720 framebuffer using 2× GS resolution. On the matched captures,
the HD setting changed 467,207 pixels. Both a corrupt source record and a mismatched live-texture reference
produced the stock frame exactly. A separate run sent Down through Chromium
input and displayed Dynasty Mode selected with HD active. Evidence is in
`build/hd-web/browser-verified`.

The browser probe uses an isolated Chromium CDP instance and the local web
build. Expose the matching Game Modes state and card as `hd-verify.state` and
`hd-verify.ps2` under the development server root, then run the probe. These
fixtures are private development inputs. The static package includes neither
fixture nor extracted artwork.

```sh
node scripts/probe_web_chalkboard.mjs http://127.0.0.1:8647/ \
  games/ncaa11/disc.iso build/hd-web/browser-replay 9347
```
