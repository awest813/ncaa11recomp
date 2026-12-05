# NCAA Football 11: native execution, rendering and audio fidelity

Current target: native execution/native-speed play, 99% rendering accuracy,
audio accuracy, then readiness for modern logos/uniforms and 720p menu art.
The browser and desktop builds remain under validation for compiled execution
and sustained original-speed play. Online play is excluded. Existing offline-mode
fixtures remain regression coverage rather than the current work priority.

## 8-bit indexed palettes and triangle text precision

Both renderers apply the starting bank for 8-bit indexed textures with a
swizzled 32-bit palette. Offsets beyond the palette select the last group of
16 entries and retain the low four bits of the index. Palette loads preserve
earlier banks, and direct-color texture writes leave both the palette and the
conditional reload registers alone. The CPU and WebGPU tests check both
8-bit index formats and both filtering modes. A PCSX2 software replay
matches all 144 RGB anchors for the tested bank and reload sequence.

A fresh NCAA cold run reproduced all three prior samples exactly. A separate
build with triangle STQ truncation disabled raised controller selection from
98.81975% to 99.20898% agreement with PCSX2. It raised the stadium introduction
from 98.06780% to 98.77232% and lowered field 1800 from 99.67843% to 98.87626%.
It also failed the STQ boundary test on both renderers. The production build
keeps the existing precision policy and the per-frame 99% gate.

All 30 graphics test groups pass. The ISO-only browser build boots and the
720p kickoff capture matches the prior build pixel for pixel under the same
headless WebGPU settings. Both packages stalled with audio enabled on this
host because the output device did not consume PCM. Browser rendering checks
ran with audio disabled.

## Texture palette banks and decoded texture bounds

Both renderers use all 32 palette banks when a four-bit indexed texture
selects a 16-bit palette. A four-bit texture with a 32-bit palette uses
16 banks. The tests switch banks without reloading and check both CLUT
storage modes and all three four-bit texture formats. An independent PCSX2
software replay matches 96 RGB samples across three frames for the
16-bit bank-switching case.

WebGPU now verifies region-clamp and region-repeat coordinates before reusing
a decoded texture. A draw that reaches outside the decoded dimensions samples
VRAM directly. The tests place two clamp setups in one batch and check both
point and bilinear filtering.

All 30 graphics test groups pass. The original renderer fails the new bank
and shared-decode cases. Three native kickoff captures and one defensive-drive
capture match the previous build pixel for pixel. The 720p Chromium kickoff
capture also matches the previous build.

A fresh native cold run, compared against the same checksum-verified PCSX2
frames at the established alignment, measures 99.67843% agreement at field
1800, 98.81975% at controller selection, and 98.06780% at the stadium
introduction. The latter two still fall below the per-frame 99% target.

## Controller-screen cross-model study

A new private saved-view capture retains the controller screen's original GS
freeze and all four following fields: **4,595,990 raw bytes**, 1,102 GIF
transfers, four VSyncs and no readbacks. Its native even-field image is exactly
the reset audit's failing field-3600 image. Both external models receive those
same original packets. The second model uses a limited host import of 38
rendering registers from the freeze, while the original replay harness retains
its math and compatibility policy (zero skipped/modified registers here).

After independent redraw, model/native RGB agreement within tolerance 2 is
**99.81306%, 99.79143%, 99.81306%** for VSyncs 2–4. Model/PCSX2 agreement is
**98.75488%, 98.79674%, 98.75488%**. Maximum native/model channel error is 12.
Each VSync uses its recorded display-buffer address and its corresponding
native field; no adjacent image is selected. Scanout is explicitly restricted
to this capture's EN2-only PSMCT32, BW10, zero display-buffer offsets and 448
interlaced display lines from 224 framebuffer lines. Native row pairs are
independently verified equal before applying that row expansion to model VRAM.

The first VSync inherits the native display seed and is **not** evidence of
independent rendering. A control clears both initial color framebuffers
(pages 0–139, **1,146,880 bytes**) while retaining source textures and the exact
same packet stream. By VSync 2, its **complete 4 MiB model VRAM is bit-identical**
to the ordinary-seed run, and remains identical through VSyncs 3 and 4. The
later agreements therefore do not depend on pre-rendered seeded color buffers.
This is still a snapshot-initialized model study, not a zero-start capture,
general-purpose freeze importer or console result. The adapters are private
research prototypes with source hashes recorded in
`tests/fixtures/gs-controller-model-study.json`.

This strengthens the case for investigating reference batching/input precision
before removing the runtime's per-primitive correction. It does **not** replace
the original comparison, erase either below-target reset sample or close the
99% gate. No runtime or release changes result from this study.

## Constant-STQ GPU interpolation correction

The broader Q-boundary study found a concrete native CPU/GPU mismatch: with
constant S/T/Q, Q `0x3f800001`, varying depth and a 7-by-7 triangle, the CPU and
PCSX2 select RGB `(16,32,48)` while the GPU selects `(64,80,96)`. Multiplying
constant coordinates by float edge weights can erase Q's last bit. The shader
now preserves the submitted S/T/Q exactly when all three vertices share them;
varying coordinates retain the existing calculation. No depth eligibility,
input-precision masks, comparison tolerance or alignment policy changes.

The strengthened regression checks **576 cases per backend**: four Q values,
three triangle sizes, both windings, four primitive kinds, PRMODE and precision
eligibility/fixed-UV controls. The old CPU passes all cases; the old GPU fails at
the first odd-area, just-above-one Q case. Both corrected production CPU/GPU
tests pass all 576. A separate actual-GIF-DMA boundary atlas repeats over four
native fields and three PCSX2 images; all 32 CPU/GPU anchors now agree. Exactly
18 GPU pixels change per image. The diagnostic EE remains interpreted and is
not compiled-game/speed evidence.

The second model still differs from native/PCSX2 at eight atlas anchors,
including Q `0x3f800100` and `0x3f8001ff`. Its front end reduces Q differently.
This confirms that the second model cannot simply replace the existing oracle
or decide the full-game text policy. The fixed-point/reciprocal investigation
and two below-99% exhibition samples remain open.

After working space became available, **all 74 CTest groups pass** against the
corrected production runtime, including the three GS groups previously blocked
at link time. The fresh 9,000-field reset/exhibition capture preserves the entire
**23,519,322,893-byte raw GS stream** exactly (SHA-256
`8604615d0984c25f8e3249287355783c57a388980383f5fe7598db7151bbbc07`).
Its normalized stream, every packet count and all ten native images also match
the preceding audit exactly. Fresh independent comparisons retain the same two
below-target samples: **98.81975%** at field 3600 and **98.06780%** at 5400.
The correction therefore fixes the synthetic precision defect without closing
the unchanged full-game 99% gate.

The fresh reset audio run preserves the complete prior 9,000-field trace body
and matches **7,207,199 stereo frames and 2,681,625 reads** independently, with
14,422 DMAs, no overlaps and zero channel/read error. Both cards remain unchanged.
Four completed-GPU worker probes in ABBA order measure **11.82071 ms/field
before and 11.83317 after**, over 600 measured fields after 60 warm-up fields
per trial. The small overlapping difference establishes no meaningful performance
change. These timings exclude live presentation, device audio, pacing and frame
readback; they do not qualify sustained window/browser speed.

The corrected shader is in the new unpublished ISO-only package:
`build/deploy-ncaa11-constant-stq/public`, archived as
`build/ncaa11-launcher-constant-stq.tar.gz` (**17,157,774 bytes**, SHA-256
`fac509d52ba9474a05d8eca333feb3225216eae00e58df3702a4f4aba763b79c`).
WASM SHA-256 is `7604e57b37d4dae95f5c686d9339609dabc056385e4530bfa50518df003dd2cb`.
The 161-byte preload, manifest hashes, gzip contents, exact archive file set,
required isolation/MIME headers and game-file 404 checks pass. Interactive browser
and live device-audio validation remain open; the desktop was rechecked and is
still locked. Fresh evidence: `tests/fixtures/gs-constant-stq-requalification.json`.

```sh
python3 scripts/gs_precision_boundary_audit.py \
  --reference build/pcsx2-gsrunner-reference/pcsx2-gsrunner/pcsx2-gsrunner \
  --native build/native-ncaa11/ps2run \
  --model-build build/libgpu2-macos-verified --out build/gs-q-boundary-new
```

Evidence: `tests/fixtures/gs-constant-stq-correction.json`. Generated diagnostic
executables were retired after recording hashes, logs, retained objects and link
recipes. Private raw GS dumps were compacted only after reconstructing their
**original compressed SHA-256 exactly**, using tiny XOR deltas between decoded
streams and verified preset-0 XZ recompression. Source dumps that failed that
round trip remain untouched. Duplicate audit images retain exact bytes/modes/
timestamps in independent CoW clones. The initial ENOSPC failures remain recorded;
additional working space allowed the completed requalification above. Unlocking
the Mac is still necessary for live window/browser/audio validation.

## Longer offensive-play audio and a second GS model

A reset-started strict compiled-EE run now covers **16,200 NTSC fields / 270.27
seconds**, through kickoff, offensive plays and the start of the second quarter.
Rapid CROSS presses after field 7320 keep selecting and snapping plays, rather
than leaving the game in the earlier delay-of-game loop. The final capture shows
the second quarter at 1:00, fourth-and-18, ball on 22. This is scripted coverage,
not a complete manual gameplay/mode qualification.

All **12,972,959 stereo frames and 4,860,411 SPU2 reads match exactly** against
the pinned independent core. There are 26,164 DMAs, no reference overlaps, no
consumed-source mutations/stops, and maximum channel error zero. The IOP clock
reaches **9,963,233,280**, beyond the second 32-bit wrap. The private card and its
source remain unchanged. All eight captures through field 7200 and the entire
200,075,548-byte audio-trace prefix preserve the previous reset audit exactly.
An endpoint format-18 save is retained (54,905,312 bytes, SHA-256
`2638bad4a7c979872d26bcc416272dc1bc431a642fc5ae0766731721de49b7eb`).

To fit the disk, a private FIFO transport forwards each raw trace byte unchanged
to the independent core, which accepts raw input through its transparent gzip
reader. Bounded parsing checks the header, sample clock, event payloads and
terminal counts; SHA-256 values cover the raw stream, pre-footer body and PCM.
The full new trace/PCM is **not retained**. Before capture, this transport replayed
the retained 9,000-field trace and preserved all 7,207,199 samples and 2,681,625
reads against the accepted result. The public normal audit can reproduce the
input sequence in `tests/fixtures/spu2-offensive-exhibition-audit.json` using
repeated `--press`/`--axis` arguments and `--frames 16200 --compact`; it retains
the trace and needs more disk space. The private FIFO prototype is not yet a
general public CLI. No live device-audio/host-buffer qualification is implied.

Two single headless, GPU-complete worker probes load that same endpoint, warm up
for 60 fields and measure the following 600. With the VU worker: **11.814723
ms/field**; without it: **11.775659**. Both fit the 16.6833 ms NTSC budget for this
interval. This pair establishes neither a performance improvement nor sustained
window/browser speed: it excludes presentation, device audio, pacing and frame
readback. The older 74-group production regression result remains current;
production runtime and the verified final-field-save launcher are unchanged.

The ROM-free text-precision study now also runs through
[aap/libgpu2](https://github.com/aap/libgpu2/tree/89c9c4d5dccf90d890ed26d635c4b70e2b60014a),
pinned at `89c9c4d5dccf90d890ed26d635c4b70e2b60014a`. This reconstruction is
another model with a limited hardware-comparison corpus, **not a new console
oracle**. A private macOS build replaces only the unused X11 window with an
aborting stub and adds an aborting assert-symbol shim. The original headless
display classes, GS math and upstream probes remain; all **13 upstream probes
pass**. Source checkout, private copies, commands and binaries are fingerprinted.

The same GIF diagnostic starts with zero VRAM. Its three complete 4 MiB VRAM
snapshots are identical; all **36 anchor observations** agree. The unused scissor
change and varying depth both retain RGB `(64,80,96)`; fixed UV retains
`(16,32,48)`. The upstream harness reports zero skipped registers, cleared MTBA
bits or dropped dialect registers. A modified executable and two unsupported
packet controls are rejected. Unlike the pinned PCSX2/native policies, this model
does not make the diagnostic's texel depend on Z. Its fixed-point STQ conversion
and reciprocal calculation are now available for further vector studies.
**No production precision change is accepted yet.** The two full-game samples
at 98.81975% and 98.06780% still fail the unchanged 99% gate; this research does
not remove those failures or qualify the new offensive images independently.

```sh
python3 scripts/build_libgpu2_reference.py \
  --source tools/libgpu2-reference --out build/libgpu2-reference-new
python3 scripts/gs_model_precision_audit.py \
  --build build/libgpu2-reference-new --out build/gs-model-precision-new
```

Fixtures: `tests/fixtures/gs-model-precision-audit.json` and
`tests/fixtures/spu2-offensive-exhibition-audit.json`. Next rendering work is to
compare fixed-point STQ/reciprocal boundary vectors across this model, native
CPU/GPU and the existing reference, then validate any correction against fresh
game streams. Logo/uniform replacement and 720p original-menu upscaling remain
behind the rendering/audio/speed gates and verified asset decode/mapping.

## Isolated text-precision ambiguity and bounded audio replay

The small-text investigation now has a **ROM-free reproducer** using the actual
GIF-DMA path. Two triangles each have flat depth, but use different depths from
one another. Q is just above one, straddling a known precision/texel boundary.
Moving a scissor edge from 63 to 62 between the triangles clips neither shape.
The pinned reference nevertheless changes both sampled colors from RGB
`(16,32,48)` to `(64,80,96)`: that write splits its mixed-depth batch and changes
its STQ truncation eligibility. Equal-depth, varying-depth, fixed-UV and sprite
controls behave as expected for the pinned source.

The runtime's CPU and GPU preserve all **96 native anchor observations** over
four fields each. Both mixed-depth image patches remain identical with and
without the unused scissor change. The reference repeats that result over three
fields with **36 anchor observations**. There is no native VRAM import;
both start from zero GS memory and use the same generated GIF payload. The ELF
uses interpreted EE instructions only to submit that payload, so it is not a
compiled-game or native-speed test. GPU submissions are verified from the log.
No production renderer change was made. Fixture and provenance:
`tests/fixtures/gs-batch-precision-audit.json`.

This establishes a batch-dependent limitation in the comparison, **not** console
correctness of either policy. Keep the two below-target full-game samples and
the original 99% gate intact. Do not remove the existing precision correction
just to agree with this proxy behavior. Actual console output is still needed
to arbitrate the precision policy. Live window/audio access was checked again;
the Mac remains locked.

Reproduce the diagnostic with the existing reference and native builds:

```sh
python3 scripts/gs_batch_precision_audit.py \
  --reference build/pcsx2-gsrunner-reference/pcsx2-gsrunner/pcsx2-gsrunner \
  --native build/native-ncaa11/ps2run --out build/gs-batch-precision-new
```

The independent audio adapter now retains only the current DMA source for each
core, keeping its previous allocation alive through replacement submission.
The core's original DMA/DSP implementations are untouched. Replaying the same
9,000-field trace preserves **all 7,207,199 stereo frames, 2,681,625 reads and
14,422 transfers** exactly against the accepted report. Retained source payloads
previously grew to **30,618,944 bytes**; the new maximum simultaneous payload
allocation is **10,240 bytes** on this trace. Reference-process peak RSS was
63,029,248 bytes before and 32,714,752 after in one measured pair. This is audit
capacity evidence, not a game-performance improvement.

The 64-bit boundary test still matches all 5,592,408 samples and six reads.
Four malformed DMA requests are rejected before allocation/indexing, including
a word count that previously overflowed a 32-bit byte-count expression. No old
allocator OOM control was run. Evidence:
`tests/fixtures/spu2-bounded-dma-audit.json`. Production runtime, snapshot format
18 and the verified final-field-save web package are unchanged; the existing
74-test native result remains the current production regression result.

## Reset to exhibition: broader evidence and remaining rendering errors

The current audit runs **9,000 NTSC fields / 150.15 seconds** from reset through
Play Now setup, Tulane at LSU, the stadium introduction, a completed kickoff
return and first-and-ten play selection. It uses the existing private
one-minute-quarter profile, a fixed test clock and compiled EE execution with
zero misses. All test cards retain their original fingerprint.
Evidence: `games/ncaa11/reset-exhibition-fidelity-audit.json`.

The independent audio core matches **7,207,199 / 7,207,199 stereo frames** and
**2,681,625 / 2,681,625 SPU2 reads**, with 14,422 DMAs and no reference DMA
overlaps. The compact audit retains every raw DAC sample and DMA payload in the
compressed trace, while avoiding redundant PCM/WAV files. It explicitly does
**not** check host audio transport. This is an emulator-proxy comparison for the
recorded sequence, not console or live-device audio qualification.

The trace reaches IOP cycle 5,535,129,600, beyond the 32-bit boundary. The host
adapter now retains the reference core's existing 64-bit clock type. A ROM-free
boundary test independently checks 5,592,408 silent samples and six status reads
around two DMA deadlines. Restoring the old guard rejects that trace; restoring
the old narrowing casts causes two incorrect reads despite silent PCM matching.
The original 19 DSP inputs remain unchanged.

The new GS host transport streams **23,519,322,893 bytes** of continuous history
to the pinned software renderer without materializing the full dump. Initial
VRAM is zero; 13,462,636 transfers, 8,962 VSync/register pairs and 37 readbacks
are dispatched in order, followed by two drain VSyncs. The largest transfer is
966,880 bytes. All ten native images match the separate audio capture exactly.
The host adapter reproduces all 24 calibration PNGs byte-for-byte against the
canonical reader. It checks 176 pinned renderer/replay inputs; six corrupt-stream
controls fail and a valid short stream succeeds. Renderer and packet dispatch
code are unchanged; input transport and screenshot selection are host changes.

Using the established **native field minus 39** alignment and RGB tolerance two:

| Native field | Agreement |
| --- | ---: |
| 900 | 99.92955% |
| 1800 | 99.67843% |
| 2700 | 99.23270% |
| 3600 — controller selection | **98.81975%** |
| 4500 | 99.97280% |
| 5400 — stadium introduction | **98.06780%** |
| 6300 | 99.49916% |
| 7200 | 99.04925% |
| 8100 | 99.55218% |
| 9000 | 99.55148% |

The expanded rendering gate **fails**. Most controller-selection errors are in
small text. A diagnostic reference build logs font batches with mixed depth,
which skip the reference's batch-level STQ truncation; the runtime checks each
triangle. A saved-view experiment disabling triangle truncation improves one
comparison to 99.20898%, but would undo hardware-derived precision behavior and
the existing boundary fixture. No production graphics change was accepted.
That diagnostic starts from native VRAM and cannot replace the zero-VRAM result.
Resolve the precision discrepancy with a focused reproducer and hardware evidence;
do not raise tolerance, choose neighboring frames or declare whole-game accuracy.

The route also exposed a genuine save bug: a scheduled save on the final allowed
field silently returned success without writing a file. The runtime now finishes
that pending request after normal frame-limit unwind and before teardown. A save
failure still overrides a successful stop. **All 74 CTest groups pass** (78.69 s),
including eleven process scenarios, CRC-checked final-field save/reload and a
failed final-field write. The old `ac18ed2` System object fails both new save
controls. A real field-2400 checkpoint now exists and resumes through home-team
and controller selection. Snapshot format remains **18**.

Live window/audio qualification and sustained original-speed play remain open.
The Mac is still locked. Logo/uniform replacement and the original-art 720p menu
pilot remain behind verified decoding, mapping and stock-fidelity gates.

The current unpublished ISO-only candidate is
`build/deploy-ncaa11-final-field-save/public`, archived as
`build/ncaa11-launcher-final-field-save.tar.gz` (17,156,436 bytes; SHA-256
`4b4d17f3a7a5e309b0dd5c1135a0b227f371984fa0a518547e96ba34e1b9f5cf`).
The 161-byte preload, manifests, gzip payloads, exact archive membership,
isolation/MIME headers and game-file/room 404 checks pass. Package evidence:
`games/ncaa11/reset-exhibition-web-package.json`. No deployment was published;
interactive browser qualification remains open. Older package entries below
are historical checkpoints.

## Saved DMA status and stale-completion protection

The format-18 runtime replaces the startup status-read workaround with a real
saved register: ready follows DMA mode, busy follows the ordinary transfer, and
completion updates the status. Fresh execution no longer invents 16 zero reads.
Saved per-core generations prevent an aborted DMA's old callback from completing
its replacement or asserting that replacement's interrupt. Older token-zero jobs
are checked against remaining transfer/refill progress during migration.

All **74 CTest groups pass**. The pinned independent core matches **98 status
observations**, including repeated reads, mode changes while busy, written bits,
and combined ready/busy status. Empty requests finish after 24 IOP cycles even
without a hardware channel callback. Four stop/restart and checkpoint cases pass.
Two synthetic format-17 IOP fixtures were written and read back by the preserved
`97616d2` runtime; they retain both an old aborted callback and its active
replacement. The new reader handles both safely. Original-runtime controls fail
with 40 different status observations and an early replacement completion.
Format **18** adds **8 bytes** for generations; status uses existing register
storage. Older read-count state is retained only for imported saves.

The independent game trace now covers **2,400 NTSC fields / 40.04 seconds** from
reset, with START at field 1260 and the main menu visibly reached. All
**1,921,919 stereo frames and 684,338 SPU2 MMIO reads match exactly**, with no reference
DMA overlaps or consumed-source mutations. Its initial 960,959 audio frames
preserve the accepted format-17 PCM exactly. All 19 original SPU2 source inputs
match the pinned archive; the bridge taps raw DAC output before host filtering.
The earlier sixteen startup status discrepancies are resolved. This is an
independent emulator comparison for that sequence, not whole-game/device audio.

A fresh GS replay covers eight fixed fields from boot through the main menu.
Their aligned agreements are **100%, 99.95536%, 99.92955%, 99.92955%, then
99.67843% at each of fields 1500, 1800, 2100 and 2400**, within two RGB levels.
Initial VRAM is verified all zero. Adjacent frames are retained for diagnosis;
only the fixed VSync mapping qualifies. The GS and audio capture bridges produce
all eight images and host PCM identically. Five saved-view GS streams also remain
byte-exact, retaining their 35 independent samples at **99.0472–99.9993%**.

The 1,200-field strict-EE gameplay/photo-input route completes without misses.
Its four images and 960,960 stereo frames match the interpreter-only control.
A new format-18 checkpoint preserves field 87421 and 6,400 following audio frames
against uninterrupted play. Loading the real format-17 checkpoint also preserves
its next image and 6,400 frames against the accepted old reload. Isolated cards
remain unchanged; the route reaches photo-save confirmation rather than saving a
photo. The isolated GPU-fenced ABBA control measures **9.02071 ms/field before**
and **9.00028 after**, with no meaningful performance change established.

The current unpublished ISO-only launcher is
`build/deploy-ncaa11-spu2-status/public`, archived as
`build/ncaa11-launcher-spu2-status.tar.gz` (17,156,308 bytes; SHA-256
`f649bb16728b36ce8c3c3b8370880bb221da259790ce5e438c8bf7acde18d58f`). Its 161-byte
preload, manifest/gzip bytes, exact archive set, isolation headers, MIME types and
game-file 404 checks pass. Built HTML accepts format 18 and legacy 17, and rejects
future format 19. Obsolete browser-test save copies were removed only after exact
matching their preserved raw or gzip originals; original files remain intact.
A final ENOSPC compression copy was rejected by byte-hash verification; the
original completed audio trace was retained, compression resumed with more space,
and all trace/PCM hashes reverified.

Reproduce the status fixture with `scripts/spu2_status_reference.py`, and the
scripted game trace with `scripts/spu2_game_audio_audit.py --frames 2400
--press 1260:start` plus its required output path. Game audio/DMA captures stay
private under `build/`. See [recorded audit](../tests/fixtures/spu2-status-game-audit.json),
[status fixtures](../tests/fixtures/spu2-status-reference.json),
[legacy callback fixtures](../tests/fixtures/spu2-dma-legacy.json) and the private
report `games/ncaa11/spu2-status-audit.json`.

The goal remains active. Expand reset-started references into exhibition gameplay
and more modes, qualify aborted-transfer data ordering/readbacks and live output,
and resolve broader rendering/hardware coverage. The latest UI observation was
locked; no live window/browser qualification is claimed. HD decoding, semantic
logo/uniform mappings and replacement hooks remain open before the 720p art pilot.

## Previous clocked DMA baseline (format 17)

The format-17 runtime fixes ordinary SPU2 DMA timing/status, streamed-audio half
buffers and PS2 input-RAM addressing. Ordinary DMA now takes **48 IOP cycles per
32-bit word**. AutoDMA fills requested 256-sample channel halves and playback
follows the global 512-word cursor, including repeated RAM when no refill arrives.
The PS2 mixer no longer overwrites the PS1 CD capture areas, which had corrupted
dormant voice address reads.

A new cold-game bus trace improves from **336,817/960,959 exact stereo frames**
to **960,959/960,959**, with zero sample error against pinned PCSX2 v2.8.2. The
trace covers about **20.02 seconds**, 1,713 DMAs and 322,080 MMIO reads after the
fix. All voice next-address reads now match; reference DMA overlaps fall from
43 to zero. **Sixteen startup STATX reads still differ**. The 19 original source
inputs match the pinned archive; a private DAC hook bypasses host filtering.
This qualifies the recorded raw audio sequence, not whole-game or console audio.

All **71 CTest groups pass**. Eighteen new ROM-free independent cases cover both
ADMA cores at nine cursor phases, comparing 1,024 stereo frames and 20 KiB of
input/capture RAM per case. The original 39 timed-voice fixtures and reverb golden
outputs remain unchanged. Reverb tests now seed controlled input RAM directly,
so their input waveforms do not depend on ADMA startup latency. Short/incomplete
DMA lengths are bounded separately. Format **17** adds 36 bytes for channel-half
position, transfer progress, ordinary-DMA deadline and startup status. Malformed
state values are rejected. Older FIFO saves seed their pending audible window
and then resynchronize; their missing historical ADMA phase is not recoverable.

The strict 1,200-field gameplay/photo-input route completes without EE misses.
All four images and **960,960 stereo frames** match the interpreter-only control.
A fresh checkpoint reproduces field 87421 and **6,400 subsequent audio frames**
exactly. Isolated memory cards remain unchanged; the route reaches photo-save
confirmation. Ordinary native execution matches all 44 current capture images
and their PCM, checking that capture instrumentation preserves production output.

Five saved-view GS streams remain byte-exact, retaining 35 reference samples at
**99.0472–99.9993%** agreement within two RGB levels. A fresh cold GS replay yields
**100%, 99.95536%, 99.92955%, 99.92955%** at the four fixed sample fields. These
remain sampled emulator comparisons, including native initial VRAM in saved views.
An isolated GPU-fenced ABBA series measures **9.00238 ms/field before** and
**9.00231 after**; this shows no meaningful performance change and excludes live
window/audio-device presentation. The most recent UI observation was locked.

The current unpublished ISO-only launcher is
`build/deploy-ncaa11-input-dma/public`, archived as
`build/ncaa11-launcher-input-dma.tar.gz` (17,156,824 bytes; SHA-256
`df84b6b2af62279264589dd956430e92461c9b440683b244f29a09a94970fedf`). Its 161-byte
preload, manifest/gzip bytes, exact archive set, isolation headers, MIME types and
game-file 404 checks pass. Built HTML accepts format 17 and legacy 16, and rejects
future format 18. Low disk space interrupted earlier links and save-writing tests;
verified archive preservation and transparent build/evidence compression preceded
the clean build and 71-group pass.

Reproduce the independent checks with
`scripts/spu2_adma_reference.py` and `scripts/spu2_game_audio_audit.py`; the latter
requires local game files and writes private audio/DMA evidence under its output
directory. See [recorded audio audit](../tests/fixtures/spu2-game-audio-audit.json),
[ADMA fixtures](../tests/fixtures/spu2-adma-reference.json) and the private detailed
report `games/ncaa11/spu2-game-trace-audit.json`.

The goal remains active: expand real-game audio and rendering coverage, resolve
startup status differences, and qualify live native/browser speed and output.
HD work remains behind those gates and verified asset decoding/mapping. The next
art pilot is faithful original menu upscaling to **1280×720**, followed by school,
uniform and conference replacements through validated optional-pack hooks.

## Previous sample-clock baseline (format 16)

SPU2 now advances one hardware sample every **768 IOP cycles**, starting at IOP
reset. Register/DMA accesses render due samples before applying the access;
stale queued jobs cannot duplicate a sample. Device delivery remains in
**32-frame blocks**. An explicit ring cursor corrects the previous capture-RAM
phase. The independent corpus improves from **4/39 to 39/39 exact PCM cases**;
all 39 **16 KiB DAC/voice ring captures** also match the pinned PCSX2 core.
The former batch could start a voice up to 32 samples early. All 19 independent
SPU2 source files match the v2.8.2 archive; the reference hook captures raw output
before host filtering and leaves DSP/register/DMA code unchanged.

All **70 CTest groups pass**, including a checkpoint with 17 rendered frames
pending delivery, continuation across ring wrap, invalid cursor/count rejection,
and retained legacy audio fixtures. Snapshot format **16** adds 134 bytes for
the cursor and pending PCM block. Four version 9 IOP-wire counter fixtures come
from the preserved before-runtime with the prior regression's explicit elapsed
counter conversion, and are verified by its reader. Existing version 8/10/13
fixtures retain their next audible windows. Imported old batches catch up from
saved DSP state; their historical MMIO traffic is unavailable.

The strict-EE 1,200-field NCAA replay/photo flow preserves all four images while
its PCM changes with the timing correction. Its 960,960 stereo frames match an
interpreter-only control exactly. A new checkpoint preserves field 87421 and
6,400 following PCM frames against uninterrupted play. The isolated cards remain
unchanged; this route reaches the photo-save confirmation, not a saved photo.

Five saved-view GS input streams remain byte-exact. Their 35 independent samples
retain **99.0472–99.9993%** agreement within two RGB levels. A fresh cold replay
retains **99.9295–100%** across four samples. Ordinary native execution matches
all 44 current capture images and their PCM. These are still sampled renderer
comparisons, including snapshot-initialized VRAM for saved views.

An isolated GPU-fenced ABBA series measures **8.9890 ms/field before** and
**9.0068 after**, with 60 warmup and 600 timed fields per trial. The small
difference does not establish a meaningful performance change. This headless
measurement excludes window/device presentation. CUA revalidated that the Mac
is locked; interactive qualification remains open.

The current unpublished ISO-only launcher is
`build/deploy-ncaa11-sample-clock/public`, archived as
`build/ncaa11-launcher-sample-clock.tar.gz` (17,155,852 bytes; SHA-256
`252d57ab50abf8bd9bdf2f061bb030390efa81e20a22b6bcff13ed4b335c79e1`). The 161-byte preload, manifest/gzip bytes,
exact archive contents, headers, MIME types and game-file 404 checks pass. Built
HTML accepts format 16 and legacy 15 and rejects future format 17.

See [independent PCM evidence](../tests/fixtures/spu2-pcm-reference.json) and
`games/ncaa11/spu2-sample-clock-audit.json`. Independent full-game SPU2 register/DMA
replay, device/console qualification and broader rendering coverage remain open;
modern logo/uniform art and menu upscaling remain later work.

## Runtime stop reporting and prior launcher

All **68 CTest groups pass**. Runtime failures now return process status 1;
frame limits, normal guest Exit and window close return 0. Scheduled quick-save
write failures stop the run with status 1. A later normal stop cannot hide a
failure. Exit and unsupported Exec syscalls now unwind immediately; previously
the interpreter could continue into guest instructions after recording the halt.
Eight ROM-free process cases and two deliberately broken controls cover these
paths. The real NCAA replay control with old reader-search bounds now returns
1 at `0x01A94610`, where the old runtime returned 0 at the same halt.

The current native runner matches all **44 images and their PCM** from the five
saved routes and cold reference capture. The 1,200-field strict-EE replay/photo
flow completes again and produces the exact same version 15 checkpoint as the
cadence fix. Cards are unchanged. These remain regression checks, with the
rendering/audio qualification limits below.

The current unpublished ISO-only launcher is
`build/deploy-ncaa11-runtime-exit/public`, archived as
`build/ncaa11-launcher-runtime-exit.tar.gz` (17,155,672 bytes; SHA-256
`839b657899ca6ea9c10f687bcf4ec393296f96118c34901cc07ab80d5528a1d4`). Its manifest, gzip bytes, exact archive file set,
headers, MIME types and game-file 404 checks pass; preload remains 161 bytes.
Live browser play remains unqualified. See
[runtime stop evidence](../tests/fixtures/runtime-exit-reference.json) and the
private `games/ncaa11/runtime-exit-audit.json` report. The next fidelity gate is
independent SPU2 PCM replay alongside broader rendering coverage; modern art
and 720p menu production remain later steps.

## Fractional NTSC cadence and save compatibility

Native and Web now share NTSC **60000/1001 fields/s** and PAL **50 fields/s**.
Video callbacks schedule from the previous deadline, so callback lateness no
longer accumulates into game-clock drift. Desktop and browser wall-clock
fallback pacing use the same cadence. Their active audio-queue paths already
compensated frontend throughput; the earlier inferred 48-sample/s deficit was
not a measured device underrun.

All **67 CTest groups** pass. A ROM-free audible ADPCM test injects 37 EE cycles
of lateness per field and checks 600 fields, both blank-end deadlines, long-run
host clock arithmetic and exact NTSC/PAL checkpoint PCM continuation. Original
runtime controls fail both the NTSC rate and PAL drift checks. Snapshot format
**15** preserves older HBlank counter counts/phases and pending timer interrupts;
loading an older state does not invent an absent interrupt. Two actual synthetic
version 14 saves cover both cases. Browser import accepts format 15 and legacy
14 and rejects future format 16.

Fresh independent reference replays retain four cold samples at **99.9295–100%**
and 35 snapshot-initialized stadium/replay/photo samples at **99.0472–99.9993%**
within two RGB levels. The final build preserves their complete incoming GS
streams exactly. Ordinary native execution also matches all 44 captured images
and PCM, checking the private capture bridge. Saved initial VRAM still comes
from native; this does not establish independent prior history or whole-game
console accuracy.

The strict-EE 1,200-field replay/photo-input route completes with an unchanged
isolated card. All four sampled images and **960,960 stereo PCM frames** match
an interpreter-only control. Its new checkpoint preserves the first following
image at field 87421 and 6,400 PCM frames against uninterrupted play. Audio is
cut at the independently measured checkpoint prefix, without similarity-based
alignment. The route reaches photo-save confirmation; it does not save a photo.
These controls share the audio backend and cannot qualify independent audio
accuracy.

Four isolated, GPU-fenced ABBA trials measure **8.9930 ms/field before** and
**8.9829 after**. The control overrides only the original system object. The new
600-field interval advances 0.1% more virtual time. These headless measurements
exclude window presentation, audio playback and pacing; live speed remains
unqualified while the Mac is locked.

The current unpublished ISO-only launcher is
`build/deploy-ncaa11-cadence/public`, archived as
`build/ncaa11-launcher-cadence.tar.gz` (17,155,682 bytes; SHA-256
`d16b4950752debedc50979c737c7dff3ee7f190a4155e68bae77f09722fde216`).
The 161-byte preload, manifest hashes, gzip bytes, archive contents, isolation
headers, MIME types and game-file 404 checks pass. Interactive browser play and
the overall native/rendering/audio gates remain open. Logo/uniform replacement
and 720p menu production remain behind asset identification and those fidelity
gates. See [cadence evidence](../tests/fixtures/video-cadence-reference.json)
and the private `games/ncaa11/cadence-audit.json` report.

## Current evidence and gates

See the machine-readable [baseline](ncaa-football-11-fidelity-baseline.json)
and the broader [implementation status](ncaa-football-11-status.md).

| Gate | Current evidence | Still required |
| --- | --- | --- |
| Native execution and speed | Apple M1 and Web/Wasm builds succeed; six shared generated readers search EE RAM with retained instruction proof and four observed placements; strict EE boot, stadium, reload and additional saved routes pass | Broader strict EE coverage, VU/IOP fallback audit, unlocked interactive speed/input/save verification and a distributable native launch flow |
| Rendering ≥99% | Eight reset-started boot/title/menu samples reach 99.678–100%; 35 independent snapshot-initialized stadium/replay/photo samples reach 99.047–99.999%; twelve internal stadium comparisons reach 99.978% | Isolate residual errors, expand scenes and qualify console captures; whole-game target remains unmet |
| Audio accuracy | Reset through main menu: 1,921,919 raw stereo frames and 684,338 SPU2 MMIO reads exact against pinned PCSX2; 98 status, 39 timed-voice and 18 ADMA phase/core cases; legacy fixtures pass | Broader gameplay/audio modes, aborted-transfer data ordering/readbacks, device/console output and mute/SPDIF |
| Modern art and 720p menus | Physical inventory and HD work/source trackers exist | Decode and identify child assets, implement validated replacement hooks, then produce and review the art |

Current reference calibration uses distinct colors at successive VSyncs:
GSRunner screenshot `frame00001` contains the second VSync. Therefore native
field F maps to screenshot F−39 for the cold trace beginning at field 38.
This replaces the earlier F−38 assumption, with the original reports retained.
No best-neighbor selection or image transform is used. The fresh replay includes
65,433 changed image-upload bytes after ST/Q correction; all register/control
traffic and nontransfer events match. The title has 202 pixels outside tolerance
two, maximum channel error 11. See `tests/fixtures/gs-stq-reference.json`.

The legacy GS freeze layout is now checked against pinned C++ types: 32-bit
internal UV/FOG, a 64-bit obsolete GIFReg, VRAM at byte 364 and 4,194,752 total
bytes. The old exporter inserted 16 extra bytes. Zero initial VRAM hid the error;
a saved nonzero pixel plus destination blending now catches both eight- and
sixteen-byte padding controls. All four corrected cold reference images remain
byte-exact in decoded RGB. See `tests/fixtures/gs-freeze-reference.json`.

CPU and WebGPU now select the game's mip levels, implement nearest/bilinear and
trilinear filtering, generate TEX0 automatic mip bases, and track mip memory
hazards. LOD uses normalized interpolated Q separately from the raw edge weights
used for S/Q. Texture modulation retains seven fractional Gouraud color/alpha
bits; truncating alpha early incorrectly rejects some stadium pixels.

Seven aligned independent stadium samples improve from 84.965–85.241% to
**99.682–99.878%**, with ordinary reference mipmapping enabled. The fresh capture
matches all 15,320 transfers, initial VRAM and register/VSync records in the
corrected trace. The ordinary current native runner preserves all eight sample
images and 6,400 stereo PCM frames exactly. Initial VRAM still comes from native;
this is a snapshot-initialized renderer proxy, not independent execution of the
preceding game history. Sparse maximum channel errors still reach 176. Broader
stadium, replay, weather, uniform and mixed-depth coverage remains open.

Two more saved-route captures expand the independent stadium set to **21 samples**:

| Saved route | Aligned fields | Agreement within two RGB levels |
| --- | --- | --- |
| Short game | 19322–19328 | 99.682–99.878% |
| Exhibition | 17042–17048 | 99.083–99.145% |
| Older widescreen | 36896–36902 | 99.711–99.739% |

Both added capture runs preserve all eight ordinary native images and 6,400
stereo PCM frames each. Corrected freeze layout and calibrated frame labels apply
to every route; reference mipmapping stays enabled. Only eight fields per route
were captured. These are short saved-route samples, not complete matches or an
audit of all venues. Exhibition is closer to the threshold, and sparse maximum
errors still reach 118 and 124 in the added routes. See
`tests/fixtures/gs-additional-stadium-reference.json`.

All **63 CTest groups pass**. There are 264 independent mip input anchors across
three primitive phases (792 scenes on each backend, including direct GPU reads),
plus 128 texture-function scenes per backend. Six negative controls fail as
expected: old sampling, area-scaled Q for LOD, and truncated color, on CPU and GPU.
The pinned reference has a constant-LOD SIMD defect: blue fractions disappear in
two lanes in 16 synthetic cases. The anchors use lane1 from a source-level
invariant; all nine native interior pixels must remain uniform and match that
anchor. The runtime does not reproduce the reference defect. This limits the
synthetic proxy; it does not constitute console accuracy evidence.

Fresh cold-boot replay retains **100%, 99.955%, 99.930%, 99.930%** agreement.
All **1,120,832** stereo PCM frames across the cold and three saved routes are
unchanged. This proves regression parity, not hardware audio accuracy.
Sequential fenced headless ABBA means are **7.298 ms/field before** and
**8.822 ms/field after** (about 20.9% more time). Mip levels currently use direct
VRAM reads to preserve correctness; adding per-level decoded caching is a future
performance option. These timings exclude the window, audio device and pacing
and do not qualify interactive speed. The unpublished package at the mip milestone was
`build/deploy-ncaa11-mipmap/public`, with 161 bytes of preload metadata.
See `tests/fixtures/gs-mipmap-reference.json`, `gs-texfunc-reference.json` and
`gs-stadium-reference.json`; the detailed local report is
`games/ncaa11/mipmap-audit.json`. Earlier padded stadium results remain invalidated.

GS physical addressing is now corrected on CPU and GPU: zero page-row strides
stay zero, and depth-format XOR happens after adding the full base and color
offset. Readback/hazard ranges include reordered pages and wrapped VRAM. The
dense CPU probe now matches **all 2,097,152** independent addresses, eliminating
**498,432** mismatches. A separate fixture adds **10,240 address cases** across
eight formats, five bases (including wrap), four widths and cross-page heights.
Each backend checks 24,320 read channels plus 10,240 constant-value uploads
against independent expected VRAM. The GPU runs exercise 302 decoded dispatches
and a separate zero-decode direct path. Old zero-stride and old depth-XOR controls
fail independently on CPU and GPU. Upload ordering is outside the constant-value
write checks; these component results do not qualify whole-game/hardware accuracy.

Fresh capture streams for all three stadium routes and cold boot match the
previous independent-reference inputs **byte for byte**, including initial
VRAM, transfers, readbacks, register blocks and VSyncs. All checked images and
1,120,832 stereo PCM frames remain exact, preserving the four cold and 21 stadium
comparisons. The isolated address-change ABBA means are **8.783 before /
8.986 after ms per field** (about 2.3% more time); interactive speed remains
unqualified. The unpublished candidate at the address milestone was
`build/deploy-ncaa11-address/public`, archived as
`build/ncaa11-launcher-address.tar.gz`. Manifest, gzip, exact archive file-set,
server/header and built snapshot checks pass; archive metadata files are excluded.
State format remains version 14. CUA rechecked the Mac during this correction:
it remains locked. See `tests/fixtures/gs-address-audit.json` and the local report
`games/ncaa11/gs-address-correction.json`.

Replay native execution now recognizes verified readers beyond observed heap
placements. An explicit aligned EE RAM `search` range is separate from the
observed `at` addresses, preserving all instruction proof. The same original
5,636-byte body appears at `0x01A93058`; the prior range excluded its last reader
at `0x01A94610`. Matched old-range and old-compiler controls fail. Strict 120- and
1,200-field replay/photo-input routes preserve four images each and 1,056,000 PCM
frames against interpreter-only controls. The longer route reaches a photo-save
confirmation; no photo is written. A version 14 checkpoint preserves the next
image at the same absolute field and 6,400 consecutive stereo PCM frames after
reload. All **64 CTest groups pass**. Current headless ABBA means are 8.975 before
and 8.974 after ms/field, with no meaningful timing change.

Fourteen more independent snapshot-initialized samples cover paused replay
(**99.047–99.818%**) and photo confirmation (**99.860–99.999%**). First samples
and sparse large errors remain included, with maximum 255 in replay. The overall
saved-route set is 35 samples, plus four unchanged cold samples. Moving replay,
lighting/weather, full-history and console coverage remain open. The current
unpublished ISO-only package is `build/deploy-ncaa11-reader-search/public` with
161 preload bytes and state version 14. See `tests/fixtures/ncaa-reader-search.json`,
`gs-replay-reference.json` and local `games/ncaa11/reader-search-audit.json`.

A timing audit now identifies a concrete remaining speed/audio gap. Runtime
VBlank scheduling and desktop pacing use **60 Hz**, while browser pacing uses
**59.94 Hz**. The interlaced replay capture has SMODE2=3, and the primary reference
uses 59.94 Hz for this mode. The scripted run produces 800 stereo PCM frames per
field: at the browser's cadence that is 47,952 frames/s against a nominal 48,000 Hz
sink. The inferred 48-frame/s shortfall is before frontend compensation; live
underruns have not been measured. This still needs an emulated/desktop/browser
cadence correction, fractional scheduling and checkpoint/reference regressions.
See `tests/fixtures/ncaa-field-cadence-audit.json`. PCM parity against another
execution path using the same clock does not close this timing gap.

The desktop presentation trial reaches its requested 1,800 fields and opens a
48,000 Hz, two-channel SDL device with 1,024-frame buffers. Its observed throughput
after warm-up is about **41.98 emulated fields/s**, with ten sampled empty audio
queues. **This is not a passing speed result.** The Mac was locked, preventing
visual inspection and requiring an unlocked retest; lock has not been established
as the sole cause of the slowdown. Native input/presentation behavior must be
checked before treating this developer executable as a completed player.

A separate headless stadium diagnostic, without audio playback, frame readback
or a window surface, measures **9.37 ms per emulated field** across fields
19,381–19,981 (600 fields, about 106.7 fields/s). This establishes spare capacity
for that configuration only. It does not close the interactive speed gate or
isolate the window slowdown. A separate 60-field per-pass GPU trace records
431.11 ms raster, 79.89 ms texture decode, 23.85 ms CLUT, 13.34 ms upload and
0.81 ms snapshot work. Its extra submissions/waits change execution behavior;
do not treat its wall time as normal throughput. Private report:
`games/ncaa11/native-headless-fidelity-timing.json`.

## Native-speed verification

Measure emulated fields and actual elapsed time, separately from displayed FPS.
Use the configured game rate; retain the clock/timing configuration in each
report. Keep the original game timing and exclude frame skipping or gameplay
speed changes as ways to meet the target.

Use sequential matched trials on the same machine, with no competing gameplay
run. Record warm-up, sustained throughput, interval minima/distribution, GPU time,
CPU/thread waits, resident memory, audio queue and starvation information.
Record logical window, physical drawable and internal render dimensions; the
first desktop trial does not yet record its drawable size and is not a matched
comparison with the earlier browser timing runs.
Test the browser and interactive desktop frontend separately. Headless rendering
capacity is a useful diagnostic but cannot replace the interactive test.

Include menus, a stadium match, replay/close-up, a busy UI/model scene and saved
photos/readbacks. Exercise controls, native widescreen, cold card loading and
quick-state restoration. Desktop keyboard right-stick controls and input
refresh after IOP reset/state load now pass synthetic SIO2 tests; their live
window behavior still needs an unlocked check. Audit interpreter
fallbacks encountered by those paths;
a successful compiled build alone is not evidence of sustained native speed.

The existing native build was configured without SDL and was therefore headless.
The current local build uses the official SDL2 2.32.10 framework under
`tools/SDL2.framework`, with its bundled license. The downloaded DMG SHA-256 is
`4a7ac31640d70214e848f994be8a12849c0f97918a7e6c2e27a40036166d1a7f`.
This dependency is project-local; it is not a system framework installation.

Developer build/run, after placing that framework in `tools/`:

```sh
cmake -S . -B build/native-ncaa11 \
  -DPS2_GENERATED="$PWD/generated/ncaa11" \
  -DSDL2_DIR="$PWD/tools/SDL2.framework/Resources/CMake"
cmake --build build/native-ncaa11 --target ps2run -j2
PS2_GS=gpu PS2_INTERP=1 PS2_WINDOW_STATS=1 \
  build/native-ncaa11/ps2run "NCAA Football 11 (USA).iso" \
  --memcard games/ncaa11/widescreen-clean.ps2 \
  --ntsc --window --widescreen
```

Use an isolated card for destructive tests. `PS2_WINDOW_STATS=1` writes interval
seconds, the emulated field counter and delta/rate, presented-frame count,
logical/drawable window dimensions, focus state, queued audio, dropped sample
frames and queue errors to stderr. These queue counters do not measure device
underruns. Internal render dimensions still need a separate measurement.
Desktop audio startup reports the negotiated format or its actual
failure. The developer command reads the boot ELF from the ISO in memory;
a standalone desktop package, bundled dependencies and a native file-picker flow
remain unfinished. The separate Web
launcher already has an ISO-only packaging flow.

SDL references: [official release](https://github.com/libsdl-org/SDL/releases/tag/release-2.32.10),
[macOS framework instructions](https://wiki.libsdl.org/SDL2/README-macos).

## Rendering measurement contract

The proposed metric is at least 99% of pixels within two levels in every 8-bit
RGB channel **for each accepted reference frame**, at the original game render
resolution. Report exact matches, errors above tolerance, worst-channel error
and spatial error regions as well. Do not allow a corpus average to hide a bad
scene or change tolerance after observing a failure.

Reference captures need provenance: source hardware/emulator and configuration,
game/ISO revision, card and scene state, exact inputs, field/animation alignment,
4:3/16:9 mode, dimensions and any fixed capture/crop/color conversion. Distinguish
real PS2 output from an independent emulator proxy and from this project's own
CPU renderer. A proxy result must remain labeled as such.

The first independent cold-boot proxy captures are now available; they fail the
target overall and expose unresolved CRT metadata and field/presentation behavior.
Broad independent scene coverage and console capture qualification remain open. CPU/GPU agreement
already exceeds 99% in the four stadium samples, but both implementations can
share a hardware error. The remaining pixels also include significant local
errors, with worst-channel differences up to 86. This cannot be reported as
“99% console rendering accuracy.”

Build coverage across menu text/icons and models; uniforms and skin; field lines
and decals; stadiums/crowds; day/night/weather/fog; alpha edges and blending;
perspective/minification/mips; shadows/depth; replays, trophies and saved photos.
Keep alpha/depth/VRAM readback tests alongside image comparisons. Missing models,
unreadable text, wrong colors/alpha or broken readbacks remain failures even when
small enough to fit inside a global one-percent pixel budget.

## Audio work order

The first correction fixes signed fixed-point rounding in exponential envelope
attenuation. Truncation left a release at ENVX=4,095 in the failing regression.
Quiet releases now reach zero, decay reaches its sustain target and decreasing
voice-volume sweeps finish. Multiplication also replaces a negative signed left
shift. The voice/state layout is unchanged.

The regression uses real scheduled SPU processing, register reads and stereo PCM,
with an independent attenuation-magnitude oracle. It covers both cores, four
starting levels and three release shifts, plus decay and volume-sweep completion.
All 36 CTest groups pass. A matched 300-field stadium replay produces identical
240,000-frame, 48 kHz stereo PCM before/after, with no clipping and identical
render captures. That fixture does not expose this envelope defect and does not
establish whole-game audio accuracy.

Four-tap Gaussian interpolation now replaces the former two-tap linear filter.
The 512 documented hardware coefficients match all 256 phases of the PS2
reference table. Each signed product is shifted before summing; the hardware
coefficient attenuation is retained. The current decoder retains the four-sample interpolation window in its FIFO;
its key-on startup alignment is covered by the independently executed reference
traces described below.

Eighteen scheduled cases cover both cores, eight pitches (including every
fractional phase and ignored low fraction bits), block/loop seams, key-on and
snapshot FIFO state. Golden PCM checksums come from independent direct convolution
over a repeating source rather than runtime interpolation helpers. The old
linear runtime fails the new regression. Versions 9/10 stored the previous-block interpolation history; version 11
stores the actual queued samples and decoder position. Older snapshots retain
their saved audible window through migration. Version 8 retains paired-card
semantics; browser tests cover versions 7–12 and reject version 13.

A matched 300-field stadium replay changes 479,815 of 480,000 stereo samples,
with RMS sample delta 1,091.02, peak 22,383 and no clipped samples. Its four
rendered fields remain byte-identical. A new version-9 checkpoint reloads and
advances another 120 fields; the isolated memory card remains unchanged.
Private evidence: `games/ncaa11/audio-gaussian-field-comparison.json` and
`games/ncaa11/probes/audio-gaussian-after` / `audio-gaussian-reload`.
This confirms integration and the documented filter behavior, not whole-game
agreement with captured PS2 audio.

References: [documented Gaussian ROM](https://psx-spx.consoledev.net/soundprocessingunitspu/#4-point-gaussian-interpolation),
[PS2 reference coefficients](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/SPU2/interpolate_table.h).

The dry mixer now honors per-voice left/right VMIX masks and MMIX voice/input
channel gates. Core 0 passes through core 1 AVOL, external gates and master
gain rather than bypassing them. Voice sums saturate before input mixing and
master gain. Wet voice capture rings now contain their selected voice bus even
with zero effects volume; they are not the reverb return.

Fifty-eight scheduled cases cover all paths above, low/high voice-mask words,
raw voice capture, signed DMA/external gains, continued ADSR while masked, and
snapshot restoration. The old mixer fails the first channel-isolation case.
The matched 300-field stadium replay changes PCM by at most three sample units,
with no clipping and four identical render captures. A 1,200-field cold boot
reaches the title screen; resuming its version-9 checkpoint generates 96,000
stereo frames with peak 20,935 and no clipping. The isolated cards remain
unchanged. Evidence:
`games/ncaa11/audio-routing-field-comparison.json`, `audio-routing-after` and
`audio-routing-coldboot` / `audio-routing-title-resume` probe reports. The stadium fixture sets wet voice masks and
EVOL to zero and does not validate audible effects. Wet MMIX and reverb are
now implemented as described below; noise/modulation is implemented and proxy-tested
as described at the end of this document. Mute/SPDIF and detailed
hardware timing remain unfinished.

Routing references: [PS2SDK register map](https://github.com/ps2dev/ps2sdk/blob/master/iop/sound/libsd/include/spu2regs.h),
[SPU2 mixer reference](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/SPU2/Mixer.cpp),
[MMIX gate reference](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/SPU2/spu2sys.cpp).

Master sweeps now clock per sample instead of treating every sweep command as
full gain. Voice sweeps also advance without key-on. Negative phase, signed
clamping, linear/exponential modes, frozen rate and current master-volume
readback are implemented. Writes to the current-volume registers are ignored.
The volume clock uses a fractional accumulator so rate changes retain phase.

Ninety-six scheduled cases check PCM, channel independence, inactive/frozen
clocks, readback, rate changes and migration. Eighteen 64-sample gain trajectories
were independently executed through the PS2 emulator reference sweep methods;
the resulting golden PCM checksums agree. This is emulator proxy evidence,
not captured console audio. Extreme rates, fast exponential/phase details and
register-write latency still need independent hardware traces. The prior
runtime fails the negative-phase zero-crossing case.

Version-10 snapshots store master gain/clock and the new voice sweep clock
semantics. Versions 2–9 migrate their elapsed voice counters to fractional
phase. Historical master-sweep state never existed there: migration starts a
sweep from the full gain used by the old renderer, while fixed gains retain
the programmed value. Exact old master-sweep history cannot be recovered.
A real version-9 stadium snapshot advances 300 fields and creates version 10;
that checkpoint reloads for another 120 fields. Matched before/after PCM and
four render captures remain identical, with no clipped samples. Its master
registers use fixed gains, so it does not expose this sweep defect. Evidence:
`games/ncaa11/audio-master-sweep-field-comparison.json`, the
`audio-master-sweep-before/after` and `audio-master-sweep-reload` probes, and
`build/reference-sweep-conformance.json`.

The decoder now fetches one ADPCM word (four samples) when its queued depth
is at most twelve. It observes loop flags at its current decoder address,
updates ENDX and stops non-repeating voices when that fetch reaches the block
end. This replaces the two-block prefetch that could mute a short sample before
it began. Gaussian interpolation uses the FIFO's next four samples, including
at key-on. NAX reports the fetch address; word/header reads check both cores'
IRQs, and stopped voices still advance their decoder addresses. SSA/LSA and NAX
writes obey their alignment rules.

The scheduled suite checks 1,526 FIFO/PCM, loop/end, address and IRQ cases on
both cores. Its 760 reference trajectories execute the independent PS2 emulator's
ADPCM decode, FIFO, address and interpolation methods, then pin PCM and four
sets of NAX/ENDX/LSA observations. Cases include all five valid predictors,
shifts 0/3/9/15, zero/fractional/maximum/clamped pitch, repeat/non-repeat flags,
manual loop-address changes and live flag changes. Reserved-filter behavior
matches the tested proxy only. Word-level reads after live RAM writes and
register/bus latency still need hardware qualification.

Version 11 stores queued samples, fetch/header state, predictors and fractional
position. Versions 2–10 reconstruct a word-aligned fetch and predictor history
from their old decoded buffers while retaining the saved audible window. The
legacy fixtures were emitted by pre-FIFO commit `af3f109`, contain no game data,
and retain the next 64 stereo samples exactly for versions 8 and 10. They are
component-state regressions, not a claim of universal legacy determinism.
See `tests/fixtures/spu2-legacy.json` and `build/reference-fifo-conformance.json`.

The real version-10 stadium state advances 300 fields and creates version 11;
that checkpoint resumes another 120 fields. PCM changes in 177,902 of 480,000
samples, with peak 29,020 and no clipping; all four render captures remain
byte-identical. Cold boot reaches the same title image at field 1,200 and
produces nonzero PCM without clipping. The isolated card remains unchanged.
A sequential headless timing pair measures 9.50 ms/field after versus 9.27 before,
over 600 fields each. This single pair has no audio playback or window surface
and does not establish interactive speed or a statistically stable regression.
Private reports: `audio-fifo-field-comparison.json`, `audio-fifo-before/after`,
`audio-fifo-reload`, `audio-fifo-coldboot` and `native-headless-fifo-timing.json`.

Reverb is now implemented, including the ten signed coefficient registers that
previously discarded writes. Wet voice, DMA input and core-0 external routes
feed the effect path. Both cores apply the documented 39-tap resampling filter,
alternating half-rate reflection/comb/all-pass processing, circular effect-RAM
addressing, signed EVOL gain and return mixing before master volume. Disabling
effects stops RAM writeback/IRQs while existing buffer output can still play.
EEA low-word writes are ignored after programming the effect range.

The scheduled suite checks 2,258 cases. Its 2,248 pinned trajectories execute
independent reference reverb/resampling methods and compare stereo PCM plus
both effect-RAM regions. It covers voice/DMA/external/dual-core routes, wet
channel gates, dry+wet mixing, zero/signed EVOL, full and narrow work
areas, address aliasing, enable/disable transitions and inactive ranges.
Additional cases check cross-core read/write IRQs and snapshot restoration.
The old runtime fails coefficient readback. The reference is an emulator proxy,
not console audio. Extreme arithmetic, overlap/bus ordering, reset defaults and
other hardware details still require qualification.

Version 12 preserves coefficients, both FIR histories, their cursors and the
shared sample clock. Earlier versions dropped coefficient writes and never
modelled the histories: their migration clears unavailable effect state and
estimates clock phase. Their original preset/tail cannot be recovered. A fresh
boot is necessary to validate the newly initialized effect path fully.

The version-11 stadium checkpoint advances 300 fields and creates version 12;
that checkpoint resumes another 120 fields. Matched PCM and all four render
captures remain identical, without clipping. Cold boot reaches the same title
image and produces nonzero PCM without clipping. The observed game setup has
zero coefficients and effect output volume, so these runs establish integration
stability rather than audible reverb accuracy. The isolated card is unchanged.
A single sequential headless pair measures 9.50 ms/field after versus 9.44 before
across 600 fields each; this does not close interactive speed. The Mac was
rechecked and remains locked.

Evidence: `tests/fixtures/spu2-reverb-reference.json`,
`audio-reverb-field-comparison.json`, `audio-reverb-before/after`,
`audio-reverb-reload`, `audio-reverb-coldboot/effect-registers.json` and
`native-headless-reverb-timing.json`. References:
[documented reverb equations/FIR](https://psx-spx.consoledev.net/soundprocessingunitspu/#spu-reverb-formula),
[PS2 reverb reference](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/SPU2/Reverb.cpp),
[reference resampling](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/SPU2/ReverbResample.cpp).

Next, establish an independent rendering reference and qualify remaining audio
bus/write timing. Extend
independent cases to ADSR phase/counter
transitions, sweeps, looping/key-on/off, pitch/modulation/noise, routing and DMA/IRQ
behavior. Compare aligned PCM against independent references before judging
content accuracy. Separately measure delivery underruns and latency; larger
buffers cannot substitute for correct sound generation or native-speed playback.

Arithmetic reference: [PCSX2 SPU2 ADSR implementation](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/SPU2/ADSR.cpp).

## Readiness for modern art and 720p menus

Proceed to art replacement after the runtime/fidelity gates above are supported
by evidence. Use the existing [HD plan](ncaa-football-11-hd-plan.md) and
[asset trackers](hd/README.md): upscale originals, update school/conference logos
and uniforms, and account for model/material dependencies and every visible use.

The menu target is **1280×720 output** with sharper replacement art, legible text
and preserved layout. Track original logical dimensions/UVs separately from HD
asset dimensions. Preserve transparency, glyph metrics, atlas padding, safe
areas, native widescreen behavior and original-art fallback. Raising internal
render resolution alone does not provide upscaled menu textures.

Start with the LSU/Alabama/SEC pilot already planned, then expand only after
school/conference/uniform IDs and aliases are verified. Keep game data, saves,
quicksave behavior, render-target/readback semantics and performance intact.

## Desktop input parity and independent GS setup (2026-11-16)

The desktop keyboard now matches the browser's right stick (T/G/R/Y or numpad
8/2/4/6) and L3/R3 (3/4). Keyboard stick components take precedence over the
same controller components while other controls merge. Live input refreshes
on every poll, including neutral controls, so state loads and IOP resets cannot
leave stale controls merely because the host sample did not change. Focus loss
publishes neutral input. Player one remains reserved through the final release
of CLI button/axis scripts; snapshot rebasing publishes the updated bounds
before guest execution. Player two remains live throughout.

`desktop_input` exercises this through SIO2, including a real SDL virtual game
controller and analog trigger pressure. All 37 CTest groups pass, and the SDL
native player builds. These are headless regressions, not physical gamepad or
interactive window validation. The Mac remains locked on the latest check.

The independent rendering investigation selected PCSX2's
[GS dump runner](https://pcsx2.net/docs/advanced/gsdumprunner/) for replaying
identical GIF traffic with its software renderer. The official v2.8.2 macOS
archive was downloaded and its published SHA-256 verified, but its app bundle
contains no runner. Its Qt CLI help also fails with the unavailable offscreen
platform plugin. No GUI workaround was attempted. Building the separate runner
requires additional dependencies; with about 1.2 GiB free, that build has not
been started. No independent rendering comparison has been executed, and the
99% hardware accuracy gate remains open. Local reference downloads stay ignored.

## Shared noise and pitch modulation (snapshot version 13)

NON selects a shared per-core noise generator instead of the voice's ADPCM
sample. Each core's six-bit ATTR noise clock advances its LFSR once per sample,
including while voices are off; all selected voices observe the same sample.
ADPCM fetching, envelopes, pitch progression and IRQ checks continue. PMON
uses the preceding voice's output after ADSR and before volume or routing to
scale the next voice's pitch, bounded to 0–0x3FFF. Voice zero ignores PMON.
Muted modulators still drive later voices, including cascades and high-numbered
voice masks. Stopped OutX retention matches the tested emulator proxy; hardware
bus ordering and extreme PMON arithmetic remain unqualified.

The 2,820-case suite pins PCM and decoder addresses from 448 independently
executed 512-sample emulator trajectories, repeated on both cores and voice
slots 0–2, 15–17 and 21–23. Another 64 independent 131,072-sample noise
trajectories exercise the slowest oscillator transitions and long-term
counter/LFSR arithmetic on both cores. It covers live clock/loop-flag changes,
late key-on, shared noise, ADPCM/noise modulation chains and muted modulators.
The reference source/harness/trace hashes and scope are pinned in
`tests/fixtures/spu2-modulation-reference.json`; only numeric observations are
committed, with no reference implementation or game data shipped.

Version 13 appends 208 bytes for the two noise generators and 48 OutX values.
Earlier snapshots load with unavailable history cleared: their runtimes did
not implement these features, so exact historical LFSR/OutX cannot be recovered.
New snapshots preserve the next 96 stereo frames exactly in synthetic tests.
The browser accepts versions 2–13 and rejects version 14, including its built,
minified validator. A general state regression now derives the supported and
future version from the schema constant rather than hard-coding them.

The real version-12 stadium checkpoint advances 300 fields, creates version 13,
and reloads for another 120 fields. Both matched runs retain identical PCM
(240,000 stereo frames, peak 8,844, zero clipped samples), five identical render
captures and the isolated card hash. The source has PMON/NON cleared on both
cores, so this proves stability on the observed route, not audible game use of
these features. Private evidence: `games/ncaa11/audio-modulation-field-comparison.json`
and the `audio-modulation-before/after/reload` probes. All 38 CTest groups pass;
the SDL native and optimized Web builds succeed. Interactive speed, independent
rendering accuracy and console audio qualification remain open.

A fresh 1,200-field version-13 cold boot also reaches the same title frame and
retains the prior 852,032-frame PCM stream exactly (peak 26,345, zero clipping).
Private report: `games/ncaa11/probes/audio-modulation-coldboot/pcm-report.json`.
Negative controls linked with the prior SPU2 implementation fail independently:
noise-selection PCM differs, and an ADPCM-only PMON cascade reports the wrong
NAX trajectory. Report: `build/modulation-negative-control/report.json`.

## Fixed-point bilinear texture filtering

Both renderers previously used full floating-point fractions and rounded the
final color. The independent PCSX2 SIMD filter uses four fractional coordinate
bits, with truncation after each horizontal and vertical interpolation. For
example, a 0→255 channel at fraction 1/16 produces 15; both old paths produced
16. The CPU and WGSL filters now follow the fixed-point operation, for all four
channels. Nearest filtering and host presentation scaling retain their behavior.

The complete reference `GSVector4i` header was executed in a private x86_64 SSE4.1
harness through Rosetta, using its unmodified `lerp16_4`. It generates 9,216
numeric RGBA anchors across 36 neighborhoods and every 16×16 fraction pair.
Each runtime path checks 46,080 results, including exact UV/STQ coordinates,
sub-1/16 STQ fractions, non-unit Q, negative coordinates and wrap edges. The GPU
checks both pre-decoded textures (180 decode dispatches) and direct sampling
(zero decode dispatches). Only numeric observations and provenance are committed
in `tests/gs_bilinear_golden.hpp` and `tests/fixtures/gs-bilinear-reference.json`.
Both prior renderers fail the 0→255 case. References:
[software sampling](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/GS/Renderers/SW/GSDrawScanline.cpp),
[SIMD interpolation](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/GS/GSVector4i.h).

The matched stadium fields now differ internally in 2,228/2,340/2,330/2,322 of
286,720 pixels, at the unchanged RGB tolerance of two; worst channel errors are
54/85/32/27. Their minimum agreement is 99.183873%. The shader change affects
52,164–53,170 pixels per frame beyond that tolerance compared with its prior
output, so the former image hashes are historical, not current expectations.
The audio remains identical (96,000 stereo frames, peak 22,184, zero clipped
samples) and the isolated card remains unchanged. Evidence:
`games/ncaa11/gs-filter-field-comparison.json` and the `gs-filter-before/after`
probes. These are integration and internal agreement checks; only the filter
component has an independent proxy oracle, not the full game frames.

All 41 CTest groups pass, as do the native/Web builds and built snapshot
validator. Four sequential headless timing trials in before/after/after/before
order measure 9.52/9.52/9.57/9.53 ms per field over 600 timed fields each.
Means of 9.525 before and 9.545 after do not establish a meaningful speed change.
No audio playback, window surface or frame readback is active in those trials;
interactive native speed remains unproven. Report:
`games/ncaa11/gs-filter-headless-timing.json`. The Mac remains locked on recheck.

## Fog color and interpolation precision

The old CPU and GPU fog weights summed to 255 but were divided by 256. This
darkened even equal source/fog colors: white became RGB 254 instead of 255.
The corrected integer-vertex weights sum to 256. Interpolated F also retains
seven fractional bits, matching the reference vertex scaling and SIMD multiply;
rounding F down to an integer before blending loses gradient detail. RGB uses
those weights, while alpha remains unchanged. The state format stays version 13.

The private reference executes the unmodified `GSVector4i::lerp16<0>` and
`mix16` methods, with the reference's factor scaling. It supplies 18,432 numeric
results across 36 source/fog colors, all 256 integer factors and 256 positions
along a linear fractional gradient. Each renderer checks 55,296 values through
points, a horizontal line and a triangle's top row, both with vertex colors
and textured decal colors. Different vertex/texture alpha values check that
textured alpha is retained through fog. Arbitrary scanline stepping and subpixel
interpolation are not fully qualified by these anchors. Provenance is pinned in
`tests/fixtures/gs-fog-reference.json`. The original paths fail the white-color
case; an intermediate integer-only fix fails the fractional gradient at x=2
(expected RGB 1, actual 0). References:
[vertex scaling](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/GS/Renderers/SW/GSRendererSW.cpp),
[fog SIMD operation](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/GS/Renderers/SW/GSDrawScanline.cpp).

The four stadium fields now differ internally in 1,856/1,950/1,790/1,826 of
286,720 pixels, with the same RGB tolerance of two. Their minimum agreement is
99.319894%; worst channel errors remain 54/86/33/28. These numbers describe
CPU/GPU agreement, not independent full-frame or console accuracy. The matched
96,000-frame PCM and the isolated card remain identical. Evidence:
`games/ncaa11/gs-fog-field-comparison.json` and `gs-fog-fixed-after`. The earlier
`gs-fog-after` probe used only the intermediate integer-weight correction and
is not the final renderer. All 43 CTest groups, the native/Web builds and the
built snapshot validator pass.

Four isolated headless fog timing trials, before/after/after/before, measure
9.49/9.49/9.46/9.50 ms per field over 600 timed fields each. Means of 9.495 before
and 9.475 after do not establish a meaningful speed change. This diagnostic
still excludes window presentation, frame readback and audio playback. Report:
`games/ncaa11/gs-fog-headless-timing.json`.

The latest build is also staged as the ISO-only launcher candidate under
`build/deploy-ncaa11-gs-fidelity/public`, with archive
`build/ncaa11-launcher-gs-fidelity.tar.gz`. Packaging checks permit only launcher
artifacts; the preload is 161 bytes of boot/build metadata. Every manifest
hash, the required isolation/MIME headers and real 404s for game data pass on a
temporary localhost server, which is closed after validation. No ISO, boot ELF,
card or snapshot is bundled. This candidate is not published or interactively
qualified; the earlier verified release remains available. Provenance and
archive hash: `games/ncaa11/gs-fidelity-release-candidate.json`.


## Signed texture coordinates and native asset readers

Nearest sampling and bilinear filtering now convert coordinates to signed
16.16 before shifting, biasing or extracting four-bit fractions. Floating
half-texel subtraction could round a fraction up to 16 beside a boundary;
large coordinates also disagreed with the independently executed SIMD
conversion. The CPU, decoded GPU and direct GPU each pass 41,488 sample
comparisons plus two framebuffer-feedback checks. The enabled GPU run performs
144 texture-decode dispatches. The new coordinate mapping also requires the
host feedback hazard tracker to flush conservatively outside its bounded
coordinate range: the old tracker can read stale framebuffer texels with the
new shader. This tracker does not control the full-texture pre-decoder.
Numeric fixture provenance and limitations are pinned in
`tests/fixtures/gs-coordinates-reference.json`. These tests qualify component
behavior against an emulator SIMD proxy, not the PS2 divider, nonfinite GPU
arithmetic, arbitrary scanline stepping or complete hardware frames.

The canonical stadium snapshot previously stopped immediately in strict EE
mode at `0x01A88600`. Capturing runtime-generated asset-reader code now compiles
five observed roots and 1,409 instructions. Its final window starts at
`0x01A87400`, contains `0x4C00` bytes and hashes to image
`01A87400_E94559E4`. A broader trial included neighboring mutable data and
correctly tripped code guards later in play. The bounded capture excludes that
data; no code-integrity checks were disabled. `scripts/windows.py` accepts
`base size exact` in the tracked `games/ncaa11/windows.txt`; ordinary two-column
windows retain the previous 16 KiB base alignment. The captured game-code image
and generated C++ remain local ignored inputs, not repository assets.

With `scripts/native_probe.py --strict-ee`, `PS2_INTERP=0` disables EE fallback.
The final native build passes 1,200 cold-boot fields, stadium fields
19,320–21,120 and a reload from 21,060 through 21,180, without interpreted EE
entries. The old binary fails the same strict stadium start. A matched
120-field before/after route has identical four rendered PPMs and 96,000 stereo
PCM frames (SHA-256 `2e348ab69191a3fe29809bdbd06260a08b3ca65edf056aaecaf43e2dfd9f6591`).
Its checkpoint differs only at `Cpu.base`, the native module-dispatch field,
and the enclosing CRC; every other state byte agrees. The isolated card hash
is unchanged. Evidence: `games/ncaa11/reader-exact-final-comparison.json` and
`probes/reader-exact-final-{match,long,coldboot,reload}/report.json`.
This covers these EE routes, not all game modes, VU/IOP execution or live speed.

All 47 CTest groups pass. Native and Web builds and the built HTML snapshot
validator pass with snapshot version 13 unchanged. The updated ISO-only
candidate is `build/deploy-ncaa11-coordinates-readers/public`, archived as
`build/ncaa11-launcher-coordinates-readers.tar.gz`. Manifest hashes, isolation
and Wasm MIME headers, and missing-game-data 404s pass on a temporary localhost
server. It contains 161 bytes of preload metadata, no ISO/ELF/card/snapshot,
and remains unpublished and unqualified in an interactive browser. Private
package evidence: `games/ncaa11/coordinate-reader-release-candidate.json`.


## ADSR phase clock and release timing

The previous envelope counted elapsed samples at the currently selected rate.
It carried that count through key-off and could reinterpret previous progress
when ADSR registers changed. Release now starts with a cleared phase clock on
every key-off; attack and sustain advance a Q15 clock, preserving progress when
rates or exponential thresholds change. Silent sustain stops the voice. Very
slow clocks match the independent emulator's minimum increment rather than
waiting the old longer elapsed interval. The reference itself marks infinite
settings as uncertain; hardware qualification remains open.

A private harness executes the unmodified reference `V_ADSR::UpdateCache`,
`Calculate`, `Attack` and `Release` methods. Numeric observations cover all 128
attack/sustain rate values with four sustain direction/mode combinations, live
ADSR/ENVX changes, repeated release and new attacks. There are 512 twelve-batch
sequences, plus eight 131,072-sample slow-rate trajectories. Scheduled runtime
PCM and ENVX on both cores pass 12,304 checks. The prior runtime fails a release
case (ENVX 32,759 instead of 32,767); fixing only key-off and silent termination
still fails a live clock/threshold PCM comparison. Another 28 cases verify
version-14 reloads and that legacy export leaves the live clock untouched.
Provenance and negative controls:
`tests/fixtures/spu2-envelope-clock-reference.json`. Reference:
[PCSX2 ADSR operations](https://github.com/PCSX2/pcsx2/blob/master/pcsx2/SPU2/ADSR.cpp).
This is an emulator component proxy, not console PCM or a batch-MMIO timing
qualification. Hardware mute and SPDIF behavior remain open; the emulator's
ATTR mute handling is deliberately disabled, so copying that behavior would
not establish hardware accuracy.

Version 14 records the fractional clock in the existing voice field without
adding bytes. Versions 2–13 remain readable: elapsed ticks are mapped to phase
progress using the saved rate/level. Historical rate changes were not retained
by those formats, so their exact fractional history cannot be reconstructed.
An actual pre-change version-13 synthetic IOP snapshot, saved with 63 elapsed
ticks in a 64-tick sustain interval, reproduces its next 64 stereo frames after
migration. Existing version-8/10 sample-history fixtures also still pass. New
snapshots preserve exact clock progress across reload. Older runtimes reject
version 14 rather than misreading its counter semantics.

All 48 CTest groups pass, including the browser snapshot group rerun after its
expected legacy-version count was updated. Native and optimized Web builds
and the built snapshot validator pass. A matched 120-field stadium route keeps
four captured images and 96,000 stereo PCM frames identical, with no clipping;
1,200 cold-boot fields preserve all 852,032 prior PCM frames. Strict EE cold
boot and a version-14 checkpoint reload advance successfully, and isolated
cards remain unchanged. These observed game routes do not expose the synthetic
envelope defect. Evidence: `games/ncaa11/envelope-clock-game-comparison.json`.


The version-14 ISO-only candidate is staged at
`build/deploy-ncaa11-envelope-clock/public`, with archive
`build/ncaa11-launcher-envelope-clock.tar.gz`. Hash/MIME/isolation and missing
game-data checks pass; no game data is preloaded. It remains unpublished and
needs interactive qualification. Provenance:
`games/ncaa11/envelope-clock-release-candidate.json`.

A broader strict EE audit advances five additional 120-field saved routes:
main menu, recruiting central, Road to Glory dash, option-attack drill and
trophies. The older exhibition-gameplay snapshot stops immediately at
`0x01A891C0`. Its bytes at the existing capture base differ from the compiled
reader image (diagnostic CRC `491F0521` versus `E94559E4`); simply adding an
entry to the existing image would not cover it. A bounded capture of this
variant and its observed roots is the next native-coverage step, with all code
guards retained. Report: `games/ncaa11/strict-offline-coverage.json`. Advancing a
saved route is narrower than qualifying an entire mode.


## Relocatable native asset readers

The exhibition failure above was a relocation of the same reader code, not a
new implementation. All 5,636 bytes of six contiguous functions match at
`0x01A87438` and `0x01A87C08`. Scanning 103 local root snapshots finds ten with
this exact body and three unique placements; the third is `0x01A923F8` in the
older widescreen-field snapshot. The body contains 1,409 instructions. The
tracked `games/ncaa11/reader-templates.json` pins its hash and placements without
including game code. Preparation verifies the bounded code range, excludes
adjacent writable metadata and compiles it as a single relocatable template.
The normal port workflow prepares it when its local captured source is present.
See [template preparation](templates.md). Captures and generated code remain
local ignored inputs.

Template lookup now tries the actual entry before searching back to the
previous return. This supports the first function after metadata and a first
entry at the catalog's lower bound. A piece's delay slot must fit in the area;
installing a catalog clears old negative lookups. Hashes select candidates,
while all compiled instruction checks remain enabled. Seventeen synthetic
cases cover first/interior entries, word-aligned relocation, live dynamic
fields, immutable changes sharing the same masked hash, delay-slot mutations
and catalog refresh. The prior runtime fails the first entry after metadata.
Three preparation tests invoke the real builder, check repeatable metadata and
reject invalid input while preserving prior outputs. All 50 CTest groups pass;
the preparation group was rerun after bounding source reads to the code range.

With the final native build, strict EE checks pass a 1,800-field exhibition
route, a 1,800-field older widescreen route, cold boot (1,200 fields), reload
and the saved main-menu, recruiting, Road to Glory dash, option-attack and
trophy routes. Both exhibition and widescreen had stopped immediately before
this coverage was added. Disabling templates in the final binary restores the
exhibition stop at `0x01A891C0`. Three matched 120-field routes retain their
12 captured PPMs and 288,000 stereo PCM frames exactly. Their checkpoints differ
only in `Cpu.base` dispatch bookkeeping and the enclosing CRC; all other bytes
match. The current native binary's SHA-256 is pinned alongside every final
route report. Reports: `games/ncaa11/reader-template-final-comparison.json`,
`reader-final-coverage.json` and `reader-placement-audit.json`. This is observed
EE coverage, not a claim of interpreter-free VU/IOP or complete mode coverage.

Across the three stadium fixtures, the 12-field diagnostic's minimum CPU/GPU
agreement is 99.056920%, with a channel tolerance of two. The exhibition route
has worst channel errors of 182; those residual differences remain unresolved.
The original shortgame route retains its 99.319894% minimum. These expanded
internal samples still do not establish independent 99% console accuracy.

Four sequential headless trials, before/after/after/before, record
9.52/9.46/9.45/9.49 ms per field over 600 timed fields each, with EE fallback
disabled. Means of 9.505 before and 9.455 after do not establish a meaningful
speed change. Presentation, frame readback and audio playback are excluded;
interactive speed remains unqualified. Report:
`games/ncaa11/reader-template-headless-timing.json`. The Mac remains locked.

Native/Web builds and the built HTML snapshot validator pass with version 14
unchanged. The ISO-only candidate at `build/deploy-ncaa11-reader-templates/public`
is archived as `build/ncaa11-launcher-reader-templates.tar.gz`; manifest hashes,
isolation/MIME headers and missing-game-data 404s pass. Its preload remains
161 bytes of metadata. It is unpublished and needs interactive qualification.
A final probe reached its frame limit but could not write its checkpoint during
low disk space; the failed report is preserved under
`reader-final-exhibition-match-write-failure`. Verified lossless compression of
old build binaries and removal of redundant derived RAM dumps freed space;
the checkpoint retry and the remaining route checks then passed. Native
backup hashes/restoration modes are retained in
`build/native-backup-compression.json`. User game inputs and saves were preserved.


## Native worker wakeup correction

On macOS, timed `Ring::wait_for_work` calls wait on a condition variable.
Ordinary posts previously notified an atomic wait instead. That notification
could not release the condition-variable waiter: the render loop used its
4 ms timeout and the VU worker its 50 ms timeout. `Ring::post` now uses the same
backend-aware `wake()` path as explicit wake requests, retaining release
publication and the existing Linux/Web futex behavior. The old code fails the
idle-post regression: work arrives but the consumer observes it only after
its timeout. The corrected queue also passes explicit wake, empty timeout and
4,096 ordered packets across wrapping/backpressure. All 51 CTest groups pass;
the queue group also passes after explicit portable thread linkage is added.

The optional `ps2threadprobe` target reproduces the native EE/VU/render workers
without opening a window or audio device. It warms up for 60 fields and fences
GPU completion at both measurement boundaries. The probe adds no per-field
measurement fence or frame readback, pacing or surface presentation. Build and
run it explicitly:

```sh
cmake --build build/native-ncaa11 --target ps2threadprobe -j2
PS2_GS=gpu PS2_INTERP=0 build/native-ncaa11/ps2threadprobe \
  games/ncaa11/disc/SLUS_219.32 games/ncaa11/disc.iso \
  games/ncaa11/probes/strict-offline-exhibition-gameplay/audit.ps2 \
  build/native-fidelity-field.state 660
```

Inputs must match the compiled game. The checkpoint input is a raw state, or
`-` for a cold boot. `PS2_THREAD_PROBE_STATE=/path/to/checkpoint.state` saves
60 fields before the end for functional tests; leave it unset for timing.
`PS2_NO_VU_THREAD=1` selects the separate EE/render diagnostic. The executable
is excluded from default builds and is not a new player or launcher.

For the before comparison, the exact same probe object and current game/runtime
libraries are linked with the pre-fix queue object from `f8d27fe`. Four sequential
before/after/after/before trials, each with 600 measured fields, record
23.204751 / 7.174243 / 7.178174 / 22.762725 ms per GPU-complete field. Means are
22.983738 before and 7.176209 after. A separate single EE/render-only pair records
8.390820 before and 8.678733 after; it is too small to establish a change. The
default worker topology remains unchanged. These results establish a substantial
reduction in avoidable polling delay for this threaded stadium fixture, not
interactive 60 FPS or all-mode performance. The Mac is still locked; live
window and device-audio verification await unlock. Report with binary, source,
queue-object and input hashes: `games/ncaa11/queue-wake-threaded-timing.json`.

Matched 120-field GPU-fenced worker runs keep the entire 54,905,162-byte
checkpoint and all 96,000 stereo PCM frames identical, without normalizing any
state fields. A second comparison reloads that version-14 checkpoint and agrees
with continuous execution at field 19,500, with the same final field 19,560;
all 144,000 resumed stereo frames match the continuous run's tail. The regular
runner also preserves its four stadium PPMs, PCM and full checkpoint, with EE
interpretation disabled and the isolated card unchanged. Earlier unfenced
functional experiments overlapped builds and checkpoint I/O; their printed
timings are not speed evidence. Reports:
`games/ncaa11/queue-wake-fenced-comparison.json`,
`queue-wake-reload-comparison.json` and `queue-wake-standard-comparison.json`.
These are regression/parity checks, not hardware audio or independent rendering
qualification.

An additional serial-versus-threaded audit finds 25 differing snapshot bytes,
confined to the VU-worker decoder copy, GIF signal-scan copies and CRC. The
serial copies are zero; the active worker decoder matches the EE VIF1 view
except ERR, and all scanner paths are idle. Every other state byte and the PCM
match. This is not whole-file equality across modes and does not qualify
cross-topology snapshot loading. The exact ranges and checks are recorded in
`games/ncaa11/queue-wake-serial-parity.json`.

Native/Web builds and the built HTML snapshot validator pass with snapshot
version 14 unchanged. The optimized Wasm and all 14 packaged files are
byte-identical to the existing reader-template ISO-only candidate; its staging
and archive remain the current Web artifacts. The duplicate package was removed
after equality verification. Report:
`games/ncaa11/queue-wake-web-package-comparison.json`. Older staging directories
were removed only after every staged file was verified against retained release
archives; `build/archived-release-staging.json` records those recoverable copies.


## Direct ISO boot in the native developer runner

The game-specific native executable now reads the `SYSTEM.CNF` BOOT2 program
from the supplied ISO into memory and uses the same ELF loader as the extracted
file route. No extracted executable is needed at launch. Directory records,
extents and complete file reads are checked. ELF format, table and segment
bounds are checked before any segment changes guest memory. This does not yet
provide a standalone native package or native ISO picker.

All 52 CTest groups pass; `disc_boot` adds 29 synthetic loading checks. Strict
EE comparisons of 1,200-field cold boots and 120-field stadium reloads preserve
eight sampled images and 948,032 stereo PCM frames exactly between ELF and ISO
launches. The isolated card remains unchanged. For the accepted cold-boot
comparison, a private test interposer fixes `time()` at Unix 1700000000; it is
independently checked and does not change the normal runtime. Uncontrolled
cold-boot PCM varied, while the stadium reload was exact without clock control.
Report: `games/ncaa11/disc-boot-comparison.json`. The prior committed stadium
PPMs also remain exact. This qualifies launch parity, not hardware accuracy.

The shared runtime's Web build and built HTML snapshot validator pass. The
current unpublished ISO-only candidate is
`build/deploy-ncaa11-disc-boot/public`, with archive
`build/ncaa11-launcher-disc-boot.tar.gz` (17,020,284 bytes, SHA-256
`8875528be5c7f86acaf38b29c09c8d8b2d23a833d9fcfafaa53b51eda0c18e60`).
The 161-byte preload, manifest hashes, compressed assets, archive contents,
HTTP isolation/MIME headers and game-file/room 404 checks pass. Report:
`games/ncaa11/disc-boot-web-package.json`. Interactive browser qualification
remains open; the Mac is still locked.

At that stage the independent PCSX2 full-frame route was unavailable. Matching-version
Qt 6.11.1 offscreen/minimal plugins require a platform OpenGL method absent
from the reference app's OpenGL-disabled QtGui and abort before emulation.
The original app bundle is unchanged and no independent full frames have been
produced. The numerical component proxy coverage remains separate from this
unmet full-frame reference gate.


## First independent full-frame proxy

PCSX2 GSRunner now builds locally from the pinned v2.8.2 source archive. The
176 GS/replay source files are byte-identical to that archive. Qt UI, Vulkan,
OpenGL and precompiled headers are disabled; the native software renderer uses
the matching release dependencies, with Metal for output. A one-line host patch
changes an obsolete audio-output key to `Backend=Null`; no GS/replay core change
is included. The compatible Qt minimal plugin separately passes the app's
headless configuration check, but is not needed by GSRunner.

The standalone pipeline passes a ROM-free transport smoke check:

```sh
python3 scripts/gs_reference_smoke.py \
  --runner build/pcsx2-gsrunner-reference/pcsx2-gsrunner/pcsx2-gsrunner \
  --workdir build/new-reference-smoke
```

The output directory must be new, so old PNGs cannot produce a false pass.
The script writes a small supported legacy-v8 GS freeze and synthetic sprite
commands, requests software/surfaceless replay, checks PNG integrity and verifies
all 12,288 RGB pixels across three 64×64 outputs. A no-op runner and a corrupted
PNG are rejected. This proves transport for the tested case, not game accuracy.

The private game bridge captures a strict-EE serial cold boot with zero initial
VRAM: 70,195 GIF transfers, 1,162 VSyncs and 13 FIFO reads. It rejects later GS
resets and overlapping path fragments rather than silently flattening them.
It does not import a rendered framebuffer or bootstrap from a snapshot. The
ordinary runner's four images and PCM match exactly with capture enabled; the
isolated card remains unchanged. Two explicitly recorded VSync drain events let
the reference snapshot worker emit the final captured picture. Selected frames
and their neighbors are retained; unrequested generated screenshots are removed.

The first replay leaves runtime `SMODE1=0` unchanged and produces duplicated
vertical images after the mode transition. The runtime HLE stores `SetGsCrt`
arguments but does not program SMODE1. A separate replay supplies NTSC
`SMODE1.CMOD=2` from the three traced mode-2 calls. This is explicit input-metadata
translation, not a product CRT-register fix or an image transform. Original
captures and first-replay failures remain available. The PNG reader's decoded
RGB agrees exactly with macOS CoreGraphics for a 640×448 reference image.

| Native field | Reference VSync index | Pixels over RGB tolerance 2 | Agreement | Worst channel error |
| --- | --- | --- | --- | --- |
| 300 | 262 | 0 | 100% | 0 |
| 600 | 562 | 137,700 | 51.974% | 182 |
| 900 | 862 | 149,314 | 47.923% | 175 |
| 1200 | 1162 | 16,574 | 94.219% | 14 |

The mapping uses the first GIF field (38), not a best-image search. Adjacent
captures diagnose field/presentation differences but are not substituted for
these nominal samples. Field/display parity is unresolved at intermediate
captures. The stable title sample remains below 99% across all retained adjacent
images, so presentation metadata alone does not remove the remaining errors.
The matching title checkpoint SHA-256 is
`f4f1bd2e2e95b14905bcd6b4ee9fd8a0e0b2b8c6bf9f06e82ece1553dc6c7915`;
it and the draw log are private under `build/reference-title-repro/`.

Manifest: [full-frame reference](../tests/fixtures/gs-full-frame-reference.json).
Full private audit: `games/ncaa11/gs-reference-first-frames.json`. Source/build
commands and dependency provenance remain under `build/reference-runner-*` and
`tools/pcsx2-reference/`. This is provisional independent emulator-proxy evidence.
The rendering gate remains open, as do gameplay/replay/weather/uniform coverage,
console capture qualification, whole-game native coverage and audio qualification.

Primary references: [GSRunner documentation](https://pcsx2.net/docs/advanced/gsdumprunner/),
[pinned GSRunner source](https://github.com/PCSX2/pcsx2/blob/v2.8.2/pcsx2-gsrunner/Main.cpp),
[pinned freeze layout](https://github.com/PCSX2/pcsx2/blob/v2.8.2/pcsx2/GS/GSState.cpp).


A strengthened private copy of the existing depth-interpolation fixture also
exposes a separate constant-color failure: input RGBA (128,128,128,128) becomes
(127,127,127,127) at pixel (11,9), while depth remains exactly 1. It checks the
actual CPU rasterizer output, not only an arithmetic model. The current weighted
sum does not preserve a constant attribute when float weights round separately.
At that stage the defect was uncorrected. The correction below now verifies its
contribution using a fresh same-input reference replay. Report: `build/constant-color-negative.json`. The normal
existing test checks nonzero color and therefore does not catch this failure.


## Preserve constant triangle color components

CPU and WebGPU triangle interpolation now return the exact vertex value for each
RGBA component shared by all three vertices. Separately rounded barycentric
weights previously darkened flat and constant Gouraud channels. Varying channels
keep the previous weighted calculation; this does not flatten an alpha gradient
when RGB happens to be constant. Texture-coordinate interpolation is unchanged.

The strengthened depth/color regression covers 512 scenes per backend: four
RGBA vectors, flat/Gouraud shading, constant/varying alpha, four integer depths,
both coplanar depth tests, subpixel offsets and both windings. Interior coverage
comes from independent integer edge tests. Both old-code controls fail against
the current test: CPU RGBA `01010101` becomes zero, while a flat GPU alpha of
192 becomes 191. Both corrected backends pass. All **53 CTest groups** pass,
including the new GPU variant. One earlier full-suite run suffered temporary-card
write failures during low-space validation; unchanged code passes after verified
filesystem compression of build-only binaries. The failed log remains retained.

A new 1,200-field strict-EE cold boot is independently replayed after the fix.
The raw trace differs from its predecessor in six image-upload records following
readbacks (391,310 image bytes); all non-image register/control traffic and all
other event types match. Reusing the old reference would therefore compare
different inputs. The accepted after-result uses a fresh PCSX2 replay of the new
trace, retaining the same explicit NTSC metadata and no image transforms.

| Native field | Before agreement | After agreement | After pixels over tolerance 2 |
| --- | --- | --- | --- |
| 300 | 100% | 100% | 0 |
| 600 | 51.974% | 54.561% | 130,282 |
| 900 | 47.923% | 50.313% | 142,464 |
| 1200 | 94.219% | 98.357% | 4,710 |

The stable title sample removes 11,864 failing pixels, but still misses 99%.
Worst-channel error remains 14. Intermediate field/presentation differences
remain open; adjacent images diagnose them and are not substituted for the
nominal samples. Manifest: [constant-color correction](../tests/fixtures/gs-constant-color-reference.json).
Private full audit: `games/ncaa11/constant-color-audit.json`.

All three saved stadium routes pass with EE fallback disabled. Their twelve
internal CPU/GPU comparisons range from 99.639% to 99.994%; maximum local error
still reaches 182 in the exhibition route. These are regression diagnostics,
not independent console qualification. A new title checkpoint loads successfully
in mirror mode and produces one exact internal frame and a second with 230 pixels
over tolerance (maximum 12). The checkpoint is
`build/reference-title-after-color/title.state`, SHA-256
`f68a7307801cdc582b18ee2ebcc5953225b7c16ebec399cd85534f41c86b91a4`.
Its frame matches the fresh cold capture, and 25 draw/texture files preserve the
remaining failure for further sampling investigation.

Four isolated, GPU-complete threaded trials in ABBA order measure 7.185 ms/field
before and 7.210 after, over 600 measured fields per trial and 60 warm-up fields.
Both use the same current probe object/runtime; the control overrides only the
old raster and embedded shader objects. The small difference does not establish
a meaningful performance change. This excludes window presentation, audio
playback, frame readback and pacing and cannot qualify live FPS. The Mac is still locked.

The cold boot, canonical and exhibition stadium intervals and the first 96 fields
of the older-wide route preserve **1,120,832 stereo PCM frames** exactly against
their earlier baselines. The isolated cards are unchanged. This is an audio
regression check; hardware audio accuracy remains unproven. Snapshot format 14
and the built HTML snapshot preflight/import/rollback checks remain unchanged.

The current unpublished ISO-only candidate is
`build/deploy-ncaa11-constant-color/public`, archived as
`build/ncaa11-launcher-constant-color.tar.gz` (17,019,740 bytes, SHA-256
`f3699de57fa4934949109cec128f7fb9ae51fe012948423d86e991041dee0dc2`).
The 161-byte preload, manifest hashes, gzip payloads, archive contents, isolation
and MIME headers, and game-file/room 404 checks pass. Validation report:
`games/ncaa11/constant-color-web-package.json`. Interactive browser qualification
and the overall native/rendering/audio gates remain open.
