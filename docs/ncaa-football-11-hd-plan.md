# NCAA Football 11: HD originals and modern branding

Plan date: November 15, 2026. Target: USA PS2 `SLUS_219.32` and the existing
ISO-only Web launcher. This is a plan and an initial inventory, not an implemented
HD renderer or a finished art pack.

## Confirmed direction

- Upscale the original images and textures, retaining their composition and style.
- Update school logos, football uniforms and conference logos with modern artwork.
- Audit models, animation/material dependencies and every place the artwork appears.
- Keep the existing ISO-only launch flow. HD is an optional visual pack selected
  in the launcher; its textures are downloaded/cached by the player.

Use the 2026 season as the proposed branding baseline. The conference-membership
choice is pending: logos-only can use existing game IDs, while realignment also
needs league, schedule, division and save-migration work. Keep this decision
explicit in the tracker. Current uniform patches and the game's conference
branding must use the same chosen policy.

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

After verified MMAP decoding and source-to-screen mapping, choose one original
menu background as the 720p pilot. Export its palette/mips/alpha, retain source
identity and composition, and create a faithful upscale for a **1280×720** canvas.
Record the actual required pixel size for that asset's screen rectangle; a small
icon or atlas tile does not become a full-screen texture. Validate native menu
layout, font edges, transparency, UVs and widescreen placement before bulk work.
School, uniform and conference marks use the separate verified entity/slot map.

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
| QKL file-reference entries | 74 |
| Container-index errors | 0 |

These are **records and signature probes**, not a count of finished textures,
unique models or schools. A record can contain a bundle, palette, mip chain,
model hierarchy or another indexed object. Nested decoding and semantic mapping
remain open. Empty slots are retained in the inventory instead of treated as art.

The ISO SHA-256 is
`a8d633c1f0e9d408dbc2adbe86eeca75ff6a84bf1363b18d59dc39eb4444a345`.
The supported ELF fingerprint remains
`cc516371eba116f2e3fc39760980814b5be807ef828a3d4cca525349b87b9cdb`.

Generate/update the complete local record tracker:

```sh
python3 scripts/audit_ncaa_assets.py --iso games/ncaa11/disc.iso --out build/hd-audit-ncaa11
```

Outputs are `assets.csv`, `qkl-references.csv` and `summary.json`. Asset IDs bind
the full ISO hash, layer, archive and record index; stored-byte SHA-256 is separate.
Reruns preserve annotations only when identity and stored bytes match. The CSV
contains dimensions, school/conference IDs, uniform slot, variant, action, scale,
owner, status and notes; unknown values are deliberately blank. The container
summary and project work tracker live alongside this plan in `docs/hd/`.

### Asset families and starting points

| Family | Observed container | Indexed slots | Intended work |
| --- | --- | ---: | --- |
| School/conference logo candidates | `UIS_TMLO.DAT` | 401 | Decode, identify each mark/variant and map every occurrence; rebuild modern artwork |
| Uniform bundles | `UNIFORM.DAT` | 1,206 | Map team/slot/material layers; modern home, away and alternate sets |
| Field artwork | `FLDDATA.DAT` | 1,425 | Upscale field surfaces; map midfield, end-zone and conference decals |
| Stadium resources | `STADIUMS.DAT` | 2,914 | Decode bundles; upscale materials and find baked signage/logos |
| UI model resources | `UIS_MODL.DAT` | 114 | Inspect meshes, UVs, materials, LODs and logos baked into geometry |
| UI backgrounds/images | `UIS_BGSP.DAT` | 849 | Upscale originals; retain layouts and transparent edges |
| Coach/player face resources | `COACFACE.DAT`, `PLYRFACE.DAT` | 18 / 80 | Upscale the original portraits; inspect palette and skin-tone consistency |
| Animation dependencies | `ANIMDATA.DAT` | 1,130 | Map model/rig relationships and retain an animation regression set |
| League/data dependencies | `LEAGUE.DAT` | 455 | Discover school/conference IDs and table references before assigning artwork |
| Fonts, icons, trophies, shrine and other UI | Other TERF files | See container tracker | Classify every record, including small/rare screens |
| Audio, video, runtime modules and indices | Remaining files | See inventory | Track dependencies and exclude transient media from texture matching |

Container names are hints until decoded. For example, 401 logo-container records
must not be labeled as 401 schools. `FE.QKL`, `GAME.QKL` and `PL.QKL` reference
other archives; their preload data needs alias/provenance mapping. The TERF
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
compression metadata, QKL file-reference list and stored-byte hashes.

Next:

- Implement/validate compression methods 1 and 5, MMAP images/palettes/mips and
  DMF/model bundle readers. Identify remaining record types without assuming
  every `.DAT` entry is an image.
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

Conference choice:

- **Logos only:** bind modern marks/display variants to verified existing IDs;
  explicitly resolve old/retired conference identities and uniform-patch policy.
- **Realignment included:** first validate conference-size/division limits,
  scheduling, bowls, rivalry references, Dynasty rollover and existing-save
  migration. Branding then follows that verified data model.

**Gate:** the school/conference/slot matrix has no accidental old branding,
wrong-team aliases, baked-text misses or unreviewed substitutions.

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
| 6 | Deployment-quality HD release | Mode/save checks, matched performance reports and versioned pack |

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
