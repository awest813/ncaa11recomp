# HD work tracking

Start with [the HD plan](../ncaa-football-11-hd-plan.md).

- `container-tracker.csv`: all 81 disc files, fingerprints, slot counts, MMAP descriptor counts and work disposition.
- `work-tracker.csv`: art, shaders, native execution, conferences and playoff milestones.
- `brand-sources.csv`: initial official-source registry; game IDs and selected art remain pending.
- `asset-audit-summary.json`: reproducible container inventory and coverage limits.

Run `scripts/audit_ncaa_assets.py` to generate the full local tracker. The
reviewed run is in `build/hd-audit-ncaa11-deep`.

- `assets.csv` contains 81 file rows and 30,044 TERF slot rows.
- `mmap-descriptors.csv` maps 4,318 bounded MMAP image descriptors to their
  parent records, with dimensions, raw mode/flag words and payload hashes.
- `qkl-references.csv` resolves all 74 references to disc file IDs. Packed
  record aliases and runtime uses remain to be mapped.

Pixel decoding, nested compressed assets, model topology and team/slot
identities remain in the backlog. The MMAP descriptor table is evidence for
dimensions and byte ranges, while the pixel layout needs separate verification.

Fill dimensions, entity IDs, uniform slot, variant, action, owner, status and notes
only after checking the asset. Regeneration preserves annotations when the full
source identity and stored-byte fingerprint match. Family names and initial
actions are suggestions based on archive names/signature probes; they do not
establish semantic identity. Stored-byte duplicates are not automatically merged.

Native game art and extracted payloads stay outside the source repository.
The inventory CSV is metadata, not an HD replacement pack. Completing its physical
index does not establish complete decoding, art replacement or in-game coverage.
