# HD work tracking

Start with [the HD plan](../ncaa-football-11-hd-plan.md).

- `container-tracker.csv`: all 81 disc files, fingerprints, slot counts and work disposition.
- `work-tracker.csv`: implementation/art milestones and acceptance gates.
- `brand-sources.csv`: initial official-source registry; game IDs and selected art remain pending.
- `asset-audit-summary.json`: reproducible container inventory and coverage limits.

The full per-record tracker is generated locally at
`build/hd-audit-ncaa11/assets.csv` by `scripts/audit_ncaa_assets.py`. It currently
contains 81 file rows plus 30,044 TERF slot rows. Image/model child assets will
expand this registry as formats are decoded. QKL source-file references are in
`build/hd-audit-ncaa11/qkl-references.csv`.

Fill dimensions, entity IDs, uniform slot, variant, action, owner, status and notes
only after checking the asset. Regeneration preserves annotations when the full
source identity and stored-byte fingerprint match. Family names and initial
actions are suggestions based on archive names/signature probes; they do not
establish semantic identity. Stored-byte duplicates are not automatically merged.

Native game art and extracted payloads stay outside the source repository.
The inventory CSV is metadata, not an HD replacement pack. Completing its physical
index does not establish complete decoding, art replacement or in-game coverage.
