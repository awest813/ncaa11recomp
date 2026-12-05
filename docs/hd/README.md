# HD work tracking

Start with [the HD plan](../ncaa-football-11-hd-plan.md).

- `container-tracker.csv`: all 81 disc files, fingerprints, slot counts, MMAP descriptor counts and work disposition.
- `work-tracker.csv`: art, shaders, native execution, conferences and playoff milestones.
- `brand-sources.csv` records the initial branding sources and pilot artwork.
- `asset-audit-summary.json`: reproducible container inventory and coverage limits.
- [Modern logos and web menu textures](web-display-pilot.md) records the 720p display pack and gameplay checks.
- [Team logo roster](team-logo-roster.csv) maps all 198 FBS and FCS menu logos to their replacement artwork.
- [Conference and bowl menu logos](menu-event-logos.csv) lists the logo slots, supplied artwork, and custom badge labels in the 720p edition.
- [Stadium artwork](stadium-art.csv) maps audited cloth banners and decals to their mesh variants and texture fingerprints.
- [Custom team marks](custom-marks.md) documents how to rebuild the logo, field paint and stadium banner pack.
- [Method 5 and Game Modes background pilot](method5-pilot.md) records corpus checks, school and uniform mappings, and the source for the first 720p upscale.

Run `scripts/audit_ncaa_assets.py` to generate the full local tracker. The
reviewed run is in `build/hd-audit-ncaa11-deep`.

- `assets.csv` contains 81 file rows and 30,044 TERF slot rows.
- `mmap-descriptors.csv` maps 4,318 bounded MMAP image descriptors to their
  parent records, with dimensions, raw mode/flag words and payload hashes.
- `qkl-references.csv` resolves all 74 references to disc file IDs. Packed
  record aliases and runtime uses remain to be mapped.

The method 5 audit adds decoded records and child descriptors for the two pilot
archives. Other compressed archives, MMAP pixel layouts, model topology and
remaining team or slot identities are tracked in the work list.

Run `scripts/audit_ncaa_shared_stadium_materials.py` with the local ISO and
an output directory to rank shared stadium surfaces. The census counts
material-bound indexed textures across 240 venue codes and 595 primary
lighting meshes. It also checks for shared index patterns with alternate
palettes. One source exceeded half of the venue inventory. It is a ribbed
surface used in 233 venues and 582 meshes. The HD pack adds an original,
seamless 128 × 128 material for that exact source. It uses the
**HD field logos and stadium textures** launcher setting. A 720p Ben Hill
Griffin browser comparison and two native WebGPU Tiger Stadium frames
verified the ribbed surface in the stands.

The same setting enables 2× textures for the shared grass, turf and mud
color materials. The artwork builder preserves the colors and broad shading
of the original field and adds fine detail to the nearest two mip levels.
With the full artwork pack and Xbox prompts enabled, A/B browser replays at
1280 × 720 verified the grass at Tiger Stadium and the mud variant at Ben
Hill Griffin Stadium. Changed pixels were confined to the field in both
captures. The separate field markings and replay controls retained their art.

Fill dimensions, entity IDs, uniform slot, variant, action, owner, status and notes
only after checking the asset. Regeneration preserves annotations when the full
source identity and stored-byte fingerprint match. Family names and initial
actions are suggestions based on archive names/signature probes; they do not
establish semantic identity. Stored-byte duplicates are not automatically merged.

Native game art and extracted payloads stay outside the source repository.
The inventory CSV is metadata, not an HD replacement pack. Completing its physical
index does not establish complete decoding, art replacement or in-game coverage.
