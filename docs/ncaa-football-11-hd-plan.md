# NCAA Football 11: HD, modern seasons and native execution

Updated November 21, 2026. Target: USA PS2 `SLUS_219.32` and the existing
ISO-only Web launcher. The physical inventory and first child descriptors are
available. Visual packs, modern season rules and the playoff mode are planned.

## Confirmed direction

- Upscale the original images and textures, retaining their composition and style.
- Update school logos, football uniforms and conference logos with modern artwork.
- Audit models, animation/material dependencies and every place the artwork appears.
- Keep the existing ISO-only launch flow. HD is an optional visual pack selected
  in the launcher; its textures are downloaded/cached by the player.

Use the 2026 season as the first edition. Build three independent layers:
faithful HD originals, modern branding and uniforms, and a modern season
rules pack. Modern conference membership is in scope for the season layer.
An HD pack can work with stock Dynasty rules while the season layer is under
test. Tie current uniform patches to a season and keep stock and modern saves
separate. Use the [NCAA membership data](https://www.ncaa.org/about-us/membership-directory/membership-composition-and-sport-sponsorship/)
and each conference’s official football membership and schedule for the edition.

## Stock fidelity gate and 720p menu pilot

Stock fidelity remains in progress. The reset-to-exhibition audio trace now matches
7,207,199 raw stereo frames and 2,681,625 MMIO reads against the pinned independent
core. This does not qualify every mode or live output. The expanded rendering
audit has two samples below target: controller selection at 98.81975% and the
stadium introduction at 98.06780%, within two RGB levels. Small-text precision
and reference batch behavior are under investigation; the 99% gate remains open.
Keep the stock test corpus
and optional-pack fallback intact while preparing the asset path. See the
[current fidelity evidence](ncaa-football-11-fidelity.md).

The first pilot is the Game Modes chalkboard in `UIS_MMBG.DAT` slot 18.
The original 300×210 RGBA source matches the Game Modes texture capture. A 6×
upscale has been sampled by the native GPU renderer at **1280×720** using the
game's widescreen settings. The missing-texture path matches stock exactly.
The [pilot notes](hd/method5-pilot.md) record the comparisons, school and
uniform evidence, and how to regenerate the run. The web launcher's optional HD chalkboard setting passed a 1280×720
WebGPU comparison and an exact stock-fallback check. Additional asset formats
and a full HD pack remain open.

The launcher now prepares 12 mapped original font and UI textures from the
ISO. Matched 1280×720 captures at 1× internal resolution cover Game Modes
and the scoreboard and defensive play-call screens. [UI pilot evidence](hd/web-display-pilot.md#original-ui-assets-on-the-iso)

## Initial audit: what is actually indexed

The read-only audit fingerprints the entire ISO and each file/record's stored
bytes. It writes no data back to the ISO and extracts no payload files.

| Inventory layer | Verified count |
| --- | ---: |
| Physical disc files | 81 |
| TERF containers with validated directory/data bounds | 60 |
| TERF directory slots | 30,044 |
| Nonempty TERF records | 28,627 |
| Uncompressed records with an MMAP signature | 3,932 |
| Uncompressed records with a DMF signature | 155 |
| FNTS / database signature probes | 18 / 148 |
| Compression-table method 5 / method 1 records | 6,808 / 431 |
| QKL file-reference entries resolved to physical files | 74 of 74 |
| Bounded image descriptors in the observed MMAP v2 layout | 4,318 across 3,932 records |
| Container and descriptor index errors | 0 |

These are **records and signature probes**, not a count of finished textures,
unique models or schools. A record can contain a bundle, palette, mip chain,
model hierarchy or another indexed object. Nested decoding and semantic mapping
remain open. MMAP descriptor dimensions and payload fingerprints establish child
locations. They leave pixel encoding, palette and mip group semantics open.
The runtime's log counts 84 index entries because it includes the three
directories `DATA`, `SYSTEM`, and `CNF`. The inventory counts 81 files.
Empty slots remain visible in the tracker.

The ISO SHA-256 is
`a8d633c1f0e9d408dbc2adbe86eeca75ff6a84bf1363b18d59dc39eb4444a345`.
The supported ELF fingerprint remains
`cc516371eba116f2e3fc39760980814b5be807ef828a3d4cca525349b87b9cdb`.

Generate/update the complete local record tracker:

```sh
python3 scripts/audit_ncaa_assets.py --iso games/ncaa11/disc.iso --out build/hd-audit-ncaa11-deep
```

Outputs are `assets.csv`, `mmap-descriptors.csv`, `qkl-references.csv` and
`summary.json`. Asset IDs bind
the full ISO hash, layer, archive and record index; stored-byte SHA-256 is separate.
Reruns preserve annotations only when identity and stored bytes match. The CSV
contains dimensions, school/conference IDs, uniform slot, variant, action, scale,
owner, status and notes; unknown values are deliberately blank. The container
summary and project work tracker live alongside this plan in `docs/hd/`.

### Asset families and starting points

| Family | Observed container | Indexed slots | Intended work |
| --- | --- | ---: | --- |
| School/conference logo candidates | `UIS_TMLO.DAT` | 401 | All 401 use method 5. Decode, identify variants and map every occurrence before assigning modern artwork |
| Uniform bundles | `UNIFORM.DAT` | 1,206 | All 1,200 populated slots use method 5. Map team, slot and material before modern home, away and alternate sets |
| Field artwork | `FLDDATA.DAT` | 1,425 | Upscale field surfaces; map midfield, end-zone and conference decals |
| Stadium resources | `STADIUMS.DAT` | 2,914 | All 1,880 populated slots use method 5. Decode bundles, upscale materials and find baked signage/logos |
| UI model resources | `UIS_MODL.DAT` | 114 | 113 populated DMF records. Inspect meshes, UVs, materials, LODs and logos baked into geometry |
| UI backgrounds/images | `UIS_BGSP.DAT` | 849 | 689 MMAP descriptors, mostly 128×256. Map the screen composition before upscaling individual sources |
| Menu background candidates | `UIS_MMBG.DAT` | 34 | 34 descriptors with varied dimensions. Trace a visible menu background and its layout before choosing a 720p pilot |
| Coach/player face resources | `COACFACE.DAT`, `PLYRFACE.DAT` | 18 / 80 | Upscale the original portraits; inspect palette and skin-tone consistency |
| Animation dependencies | `ANIMDATA.DAT` | 1,130 | Map model/rig relationships and retain an animation regression set |
| League/data dependencies | `LEAGUE.DAT` | 455 | All 431 populated slots use method 1 and start with the database signature. Decode school, conference and season tables |
| Fonts, icons, trophies, shrine and other UI | Other TERF files | See container tracker | Classify every record, including small/rare screens |
| Audio, video, runtime modules and indices | Remaining files | See inventory | Track dependencies and exclude transient media from texture matching |

Container names are hints until decoded. For example, 401 logo-container records
must not be labeled as 401 schools. `FE.QKL`, `GAME.QKL` and `PL.QKL` reference
other archives. The file links are resolved. Packed preload data still needs
record-level alias and provenance mapping. The TERF
`HSH1` chunk observed in `UIS_CRSC.DAT` is indexed as metadata, not guessed into
school IDs. Compression methods 1 and 5 still need verified decoders.

## Proposed asset flow

```mermaid
flowchart LR
  ISO[User ISO] --> Index[Catalog and decoders]
  Index --> Registry[Asset and entity registry]
  Registry --> Originals[Upscaled originals]
  Registry --> Brands[Modern logos and uniforms]
  Originals --> Pack[Versioned HD pack]
  Brands --> Pack
  Pack --> Cache[Host loader and bounded cache]
  GS[Original game and GS state] --> Sampler[HD sampler prototype]
  Cache --> Sampler
  Sampler --> View[Presentation and readback validation]
```

## Tracking model and completion rules

Use three linked layers:

1. **Source inventory:** immutable file/record locations, signatures and hashes.
2. **Asset registry:** decoded children, dimensions, palettes, mip levels, model
   hierarchy, UV/material links, school/conference IDs, uniform slots and aliases.
3. **Work and QA records:** action, source artwork/version, output hash, scale,
   owner, review result, in-game captures, performance and release-pack version.

Each decoded child needs its own ID under its parent record. Record duplicate
content as aliases while keeping every semantic occurrence. A shared gray uniform
mask or generic logo can serve several schools; matching pixels alone does not
prove which modern uniform should replace it.

Use statuses `indexed → decoded → identified → authored → visual-reviewed →
ingame-verified → performance-verified → released`. Track unresolved entries as
`needs-decoder`, `needs-mapping`, `needs-source` or `needs-model-work`. Keep those
separate from intentionally empty slots and nonvisual pass-through files.

For every school, track primary/secondary marks, wordmarks, dark/light/one-color
versions, helmet decals, midfield/end-zone art, UI/scorebug marks, stadium signage,
shrine/pennant/trophy appearances and each uniform slot. For conferences, include
menu marks, team-colored variants, field decals and uniform patches. Include
crowd/mascot and sideline logo occurrences in the school mapping. Include shared NCAA, bowl/event, broadcast and sponsor marks in
the brand registry, with an explicit modern or historical policy. Track baked
logos in model geometry as model work, rather than reporting a texture swap as
complete.

A uniform entry includes helmet shell/decal, jersey, pants, number font/atlas,
nameplate, socks, gloves/accessories, manufacturer mark and conference patch.
Give every original slot an explicit modern or historical target variant.
Preserve the contracts for dynamic player names/numbers and material tint masks.

## Implementation phases

### 0. Finish the source and semantic inventory

**Already done:** full disc fingerprint, 81 files, validated TERF slot index,
per-container dispositions and compression metadata, QKL file targets,
4,318 uncompressed MMAP child descriptors, and stored-byte hashes. Method 5
also decoded 1,601 records from the logo and uniform archives with matching
reference hashes, adding 34,091 image descriptors and one palette-only record.

Next:

- Extend method 5 validation to field sources and validate method 1 on the
  league database. Compare length-checked outputs with the original game or a
  reference decoder. Extend MMAP decoding beyond the pilot 4-bit format to
  cover other palettes, swizzle, mips and TEXA handling. Implement a DMF bundle reader and identify
  the other animation, media, database and mixed record types.
- Parse school/conference/uniform tables and connect QKL preload aliases to
  canonical source records. Verify IDs in-game with selected team/slot changes.
- Export decoded RGBA originals, raw palette/format metadata and contact sheets.
  Retain the raw source hash and the decoded RGBA hash independently.
- Inventory meshes, material assignments, UV islands, skeletons, LODs, animated
  textures and logos baked into geometry. Add child assets to the registry.

**Gate:** every physical record has a disposition; all visual candidates have
child records or a named unresolved decoder/mapping task. Report both physical
index coverage and decoded/identified coverage.

### 1. Add reliable runtime capture and provenance

Use existing GS capture code as a starting point. Its PPM previews drop alpha and
are not suitable as canonical HD masters; complete palette, 16-bit color/TEXA and
transparency decoding must be shared with the renderer.

Capture canonical RGBA plus texture dimensions, PSM, CLUT/TEXA, mip/region data,
material/tint behavior, team/slot context and source archive provenance where
available. Keep captures and ISO-derived payloads local; the player needs no
automatic upload path. Join runtime captures to the offline inventory. Quarantine ambiguous
matches and keep them on original art until their semantic context is known.

Do not use a VRAM address as an asset identity: addresses are reused. Existing
upload-cache hashes optimize transfers; they are not an HD replacement registry.
Dynamic render targets, video frames, generated numbers and custom-school art
need explicit handling.

**Gate:** one source record can be traced to its visible uses, and shared assets
are resolved correctly across two teams, palette variants and uniform slots.

### 2. Prototype an HD sampler and optional pack loader

The renderer currently emulates GS operations; it does not expose a modern
scene/material importer. Raising internal resolution alone leaves source art at
its original detail. Use host-side replacement images while retaining original
source texture/CLUT layout and logical UV coordinates.

Prototype requirements:

- Resolve replacements with decoded content, palette/format and verified semantic
  context. Preserve FST and ST/Q coordinate behavior, texel centers, region clamp,
  repeat, alpha/TEXA and vertex tinting. Changing GS TW/TH alone is insufficient.
- Prove render-target/readback behavior before choosing the final backend. A
  canonical/HD shadow path may be needed where enhanced rendering feeds a game
  readback. Exercise the previously fixed trophy readback, replay photos, local
  copies and quick saves.
- Handle atlas subrects, edge padding, mip chains and perspective minification.
  Test field-grass shimmer and thin logo edges at gameplay distance.
- Load a versioned pack manifest asynchronously. Missing, late or invalid assets
  fall back to originals. Perform image decoding off the emulation path and
  budget GPU uploads/cache retirement across frames.
- Keep HD cache data separate from memory cards and quick saves. A cache clear,
  pack update, quota failure or missing pack must preserve saved games.

**Gate:** one UI image, one school mark, one uniform material and one field decal
render correctly in the browser, with tested fallback and readbacks.

### 3. Produce the HD-original image/texture library

Upscale from decoded originals with a pinned, repeatable process. Preserve original
composition, glyphs, silhouettes, alpha edges, tiling and palette/tint contracts.
Review portraits, fabric seams, crowds, repeating grass and fine UI lettering at
both gameplay and close-up sizes. Give fonts special review for glyph spacing and
layout; a larger bitmap must not change text metrics.

Texture-pack quality and the existing internal render-resolution setting are
separate controls and need separate performance measurements. Start with 2×
general textures, with 4× candidates for prominent art. Choose logo
sizes from their actual on-screen coverage; keep vector masters for modern marks.
Store lossless masters, output hashes and transformation settings in the registry.
Determine delivery encodings after measuring decoding, memory and sampling costs.

**Gate:** every eligible original image/texture is upscaled and reviewed, or has a
specific unresolved/intentional-exception record. An archive count is not a
completion percentage for this stage.

### 4. Author modern school, uniform and conference packs

Use official school/conference sources and dated uniform references. The seeded
brand registry identifies starting sources for LSU, Alabama, SEC and ACC; it is
not a completed source list or a claim that the artwork has been acquired.

Pilot **LSU + Alabama + SEC** because reproducible match fixtures already exist.
Cover home/away uniforms, helmet decals, number/nameplate behavior, UI/scorebug
marks, midfield/end-zone art and conference patches. Compare day/night lighting,
replay close-ups and distant LODs. Expand to every in-game school/conference after
the ID map is verified. Named alternates and historical slots get explicit targets.

Model work initially audits the original geometry/rigs and fixes material binding
or UV-dependent branding issues. A modern helmet shape or an embossed logo that
requires new geometry gets a separate feasibility task. High-poly replacement
requires access before VU/GS transformation; dropping glTF/FBX into the current
GS renderer is not an available path.

Bind marks and historical variants to verified IDs first. In the modern season
edition, logo selection, uniform patches and field decals use that season’s
football membership. Preserve discontinued conference identities in stock and
historical views.

**Gate:** the school/conference/slot matrix has no accidental old branding,
wrong-team aliases, baked-text misses or unreviewed substitutions.

### 4A. Add modern conferences and playoffs

See the [playoff mode plan](hd/playoff-mode.md) for the 2026 bracket, school IDs, save recovery and acceptance tests.

1. Map stable school IDs across the original roster, official football
   membership, presentation assets and save data. Record effective seasons,
   independents, football-only affiliates, absent schools and venue IDs.
   Audit capacity in the league database, team selectors, standings and saves
   before adding expansion teams. An existing slot retains its identity.
2. Take read-only league and schedule snapshots first. Implement versioned
   season data with validators for membership, divisions or pods, protected
   rivalries, home/away balance, conference title selection, bowl eligibility
   and rollover. Gate a modern Dynasty on a completed season, title game, save
   and reload, and a second offseason. Give new-edition saves their own namespace.
3. Build an original host-side bracket UI and deterministic tournament state
   first. Let players seed manually for the first playable slice. Use the
   existing exhibition flow through a verified matchup/venue adapter, capture
   final scores, advance exactly once, and preserve each bracket on reload.
   Add rankings, automatic bids, bowl placement and Dynasty integration after
   the rules layer and save adapter are verified.
4. Keep selection, seeding, venue rules and bracket shape as season data. The
   [official 2026–27 rules](https://collegefootballplayoff.com/sports/2026/8/9/bracket-place-holder)
   have a 12-team field with four byes and higher-seed first-round hosts.
   The [announced 2027–28 format](https://collegefootballplayoff.com/news/2026/11/9/24-team-expansion)
   expands to 24 with eight first-round byes. Verify each edition separately
   against published examples, including automatic qualifiers outside the top
   seeds and the 2026 Notre Dame rule.

**Gate:** the first bracket can complete and resume every round using tested
game launch and result hooks. The season mode also passes standings, schedule,
postseason and rollover tests. Missing teams remain explicit in compatibility
reports and must be resolved before labeling the edition a full realignment.

### 4B. Improve shaders and lighting incrementally

The presentation pilot can run alongside format decoding using stock captures.
Treat it as an optional effect with its own on/off measurements.

| Order | Visual improvement | Implementation and acceptance |
| --- | --- | --- |
| 1 | Clean presentation | Extend the existing optional WebGPU presentation path in `blit.wgsl` with subtle color grading or edge-aware sharpening, measured independently of its existing edge AA. Use one fullscreen pass where possible and check text, HUD, field lines and dark scenes. |
| 2 | Better field and uniform materials | Supply faithful high-resolution textures and proper mip chains. Test distance shimmer, mip alpha coverage, worn fabric and grass detail before adding new lighting. |
| 3 | Day/night enhancements | Use verified material masks and venue/time context for controlled exposure and highlight adjustments. Preserve HUD colors and keep enhancement out of game readbacks. |
| 4 | Directional light, shadows and specular | Prototype on one field and one uniform once pre-GS geometry exposes normals, depth, materials and transforms. Compare replays and occlusion with stock; only promote effects within the frame budget. |

The current GS input is raster state and already transformed geometry.
Presentation effects can improve contrast, clarity and tone. Material relighting
requires geometry and lighting inputs earlier in the pipeline. Keep stock
output available and compare it separately from deliberately enhanced images.

### 4C. Expand compiled coverage and replace measured runtime bottlenecks

The EE runs through the existing static recompiler, and native VU1 uses
precompiled microprograms with a reference interpreter available. Web VU1 also
has a compiled fallback via its Wasm JIT. IOP modules and PS2 graphics, audio
and devices still use the runtime. Keep those distinctions visible in benchmarks.
The strict cold replay from boot to exhibition finished 9,000 fields with no
EE misses and zero VU1 interpreter entries. Extend that coverage check to
Dynasty, Road to Glory, replays, practice and restores rather than treating one
covered route as representative of all play.

- Expand strict EE coverage by route with `PS2_INTERP=0` and `--misses` on
  desktop. Audit both cold boots and restores. Collect VU1 misses with
  `PS2_VU_COUNT=1` and `PS2_VU_RECORD`, then recompile hot programs and
  compare state, flags, DMA, images and audio before promoting them.
- Time GS raster, IOP, disc and audio separately before replacing guest paths.
  Preserve ordering and native timing across fast paths. Introduce host
  equivalents for high-cost IOP services only after request, completion,
  interrupt and error behavior has a differential test.
- Expose native host hooks for asset identity, schedule reads and isolated
  exhibition launch/results. Hook at verified subsystem boundaries and
  retain snapshot, controller and memory-card behavior. Keep league
  modifications out of the original game’s save slot until migration is verified.
- Keep the existing stock speed goal: the NTSC field budget is 16.68 ms.
  The target-address optimization reaches 24.93 ms in the native headless
  stadium sample. Measure live browser presentation and audio, frame-time
  tails, stalls and cold loads across all supported routes before qualifying
  stock or HD. See the [measured runtime status](ncaa-football-11-status.md).

### 5. Performance, offline-mode and deployment validation

Provisional starting budgets: 128 MiB resident HD texture data for Balanced and
256 MiB for High, with a bounded CPU decode cache. Validate/revise these against
the M1 baseline and queried browser/GPU limits. Texture pixel memory grows about
4× at 2× linear scale and 16× at 4×, before mipmaps. Never preload the whole art
library; retain active teams/scene assets and evict unused resources safely.

The current stock browser baseline still has speed/audio gaps. Establish matched
stock/HD runs using the same snapshots and neutral inputs; report actual emulated
fields, frame-time distribution, GPU time, texture-cache misses, heap/resident
memory, loading stalls and audio starvation events. Require no sustained HD
regression and continue the existing native-speed/audio work independently.

Check menus, logo lists, all uniform slots, weather/day/night, fields, trophies,
replays, saved photos, created schools/players and every offline mode. Test
4:3/16:9, native widescreen, multiple internal resolutions, local multiplayer,
new/existing cards, quick-load cache invalidation and cold-load persistence.
Run stock renderer regressions with HD disabled and dedicated HD sampling/alias
cases with the pack enabled.

Ship a separate versioned manifest and visual assets on the configured static
origin/CDN, with the required isolation/CORS behavior. School websites are source
references for production, not live in-game download dependencies. The launcher
can offer `Original` and `HD Modern`, with Balanced/High quality choices. Start
with prelaunch selection and reuse the current save-before-reload behavior;
live pack changes require their own atomic cache/binding tests.

**Gate:** a clean ISO-only browser launch can enable the pack, save/reload normally,
fall back from an incomplete download and retain the selected native widescreen
format without added sustained speed or audio regressions.

## Work order and first deliverables

| Order | Deliverable | Acceptance evidence |
| --- | --- | --- |
| 1 | Complete decoders + child-asset/ID mapping | Contact sheets and record-to-runtime links, unresolved list |
| 2 | Small HD loader/sampler prototype | Four representative assets, alias/alpha/UV/readback tests |
| 3 | LSU/Alabama/SEC pilot | Home/away and all listed logo contexts, stock/HD captures |
| 4 | Bulk HD-original library | Per-asset review records and reproducible transformations |
| 5 | Full modern branding/uniform coverage | Every in-game school, conference and slot accounted for |
| 6 | Modern season data and playoff pilot | Verified football membership, schedule and isolated saves; one complete bracket |
| 7 | Shader and native optimization pass | Controlled stock/HD comparison, graphics/audio parity, measured field budgets |
| 8 | Deployment-quality HD release | Mode/save checks, matched performance reports and versioned pack |

Do not promise a final asset count or whole-project ETA before nested decoding
and semantic mapping establish the actual work. Record effort after the pilot
and use measured throughput to forecast the remaining schools and asset families.

## References

- [LSU Athletics brand identity](https://lsusports.net/news/2019/12/9/lsu-athletics-brand-identity-guidelines)
- [Alabama official logo sheet, revision January 30, 2025](https://rolltide.com/documents/download/2018/6/28/alabama-logos.pdf)
- [SEC official reference](https://www.secsports.com/manual)
- [ACC brand standards, December 2025](https://s3.amazonaws.com/sidearm.sites/acc.sidearmsports.com/documents/2025/12/19/ACC_BrandStandards_Guide_12_2025_web.pdf)
- [NCAA NEXT source project](https://github.com/ncaanext/NCAA06Next) and
  [texture downloader workflow](https://github.com/ncaanext/ncaanext-textures-downloader-v2)
  provide useful examples of texture variants and pack updates. They target NCAA
  06; their asset hashes, archive edits and uniform mappings require independent
  validation against NCAA 11 and this renderer.
