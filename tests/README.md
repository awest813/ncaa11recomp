# Recompiler regressions

These tests construct small ELF files from synthetic instructions and need no
game data. Build the recompiler and run them from the repository root:

```sh
cmake -S . -B build/tools -DCMAKE_BUILD_TYPE=Release
cmake --build build/tools --target eerecomp
python3 tests/analysis_tailcall.py
python3 tests/elf_bss.py
python3 tests/elf_text_ranges.py
python3 tests/codegen_fallthrough.py
```

Each script accepts `--recompiler /path/to/eerecomp` to check another build.
The fallthrough test also uses `clang++` or `g++` from `PATH` to check that the
generated C++ compiles.

Runtime and browser regressions are also registered with CTest when configured
with `-DPS2_BUILD_TESTS=ON`. Run `ctest --test-dir <build> --output-on-failure`.
With SDL2 available, `desktop_input` checks both keyboard sticks and their
clicks, numpad input, focus release, unchanged-input refresh after reset/state
load, and scripted input handoff including snapshot-relative field rebasing.
It uses a real SDL virtual controller for stick/button merging and analog
trigger pressure, then checks actual SIO2 replies for both ports. It needs no
window or physical gamepad; physical device and live window checks remain
separate. Set `SDL2_DIR` when configuring to enable this test.
The GPU/reference raster test skips explicitly if no adapter is available.
`gs_queue` checks that an idle consumer wakes on ordinary posted work and on an
explicit no-message wake, then checks empty timeout behavior and 4,096 ordered
17-byte packets through a 256-byte ring to force wrapping and backpressure.
The old macOS notification path leaves ordinary posts waiting for the test's
timeout; the condition-variable wake correction passes. These tests need no
window, SDL device or game data.
`code_windows` checks legacy aligned captures and word-aligned `exact` ranges,
including an actual synthetic ELF/RAM capture whose checksum excludes mutable
neighboring data. Exact ranges are useful for runtime-generated code that shares
a 16 KiB unit with writable objects; integrity guards remain enabled.
`code_templates` checks cold and cached relocatable dispatch, first functions
after metadata, entries at the catalog boundary, interior entries, live dynamic
fields, immutable-word mutations with unchanged masked hashes, delay-slot
changes and catalog refresh. `ncaa_reader_templates` runs the real template
builder on synthetic captured bytes, checks placement metadata and repeatable
output, and rejects invalid ranges/hashes/placements without overwriting prior
outputs or unrelated files. Neither test needs game data.
`spu2_envelope_clock` checks 12,304 scheduled PCM/ENVX observations on both cores
against independently executed ADSR methods, including all 128 attack/sustain
rates, live register changes, key-on, repeated release and 131,072-frame slow
attacks. Another 28 cases check exact version-14 reload and that legacy export
does not mutate live state. `spu2_legacy_audio` additionally loads an actual
version-13 synthetic snapshot with a partially elapsed envelope and checks the
next 64 stereo frames. Numeric provenance and limits are pinned in
`fixtures/spu2-envelope-clock-reference.json` and `fixtures/spu2-legacy.json`.
The browser audio and input tests run the embedded handlers from `web/shell.html`
under Node, without game files:

```sh
node scripts/test_web_audio.mjs
node scripts/test_web_input.mjs
node scripts/test_web_card.mjs
node scripts/test_web_state.mjs
node scripts/test_web_launcher.mjs
```

After a web build, run `node scripts/test_web_state.mjs --built-html
build/web-ncaa11/ps2web.html` to check the minified snapshot validator too.
This applies the browser's HTML NUL normalization before checking new and
legacy snapshots; the former escaped-NUL tag check fails this regression.

The launcher test checks bounded ISO metadata/chunk reads, boot-entry matching,
truncated volumes, bad directories, wrong-game and compressed-file rejection,
failed server checks, canceled file selection, overlapping validation, and
prelaunch/live display-setting behavior. Real browser checks additionally cover
file input/drop events, a local game boot with the hosted ISO missing, no local
disc uploads, compact layouts and settings-panel repositioning after resize.

ISO-only boot checks cover bounded executable extraction, SHA-256 rejection
before filesystem staging, selection locking during startup, and snapshot game
checks before an ELF is present. `web_package_test.py` checks the release
allowlist, preload-content gate, asset manifest and overwrite protection.
Actual packaged-browser checks additionally cold-boot from only a local ISO,
reject a modified executable, format/save a new card and restore it after reload.

`gs_perspective_test` uses twelve independent rational texture-coordinate
anchors, including both triangle windings and samples just below/at/above a
texel boundary. It catches the former software-renderer rounding error without
assuming the GPU is always correct. The same anchors run separately on the GPU
as `gs_perspective_gpu` (explicitly skipped when no adapter is available).
`gs_depth_interpolation_test` and `gs_depth_interpolation_gpu` each check 512
constant-depth/color scenes: four RGBA vectors, flat/Gouraud shading, constant
and varying alpha, small/large integer depths, both coplanar depth tests,
subpixel offsets and windings. Strict interior coverage comes from independent
integer edge tests. Constant channels must remain exact even while another
channel varies; an alpha gradient must retain its range. The old CPU and GPU
controls fail this same test. See `fixtures/gs-constant-color-reference.json`.
Constant depth must neither drift nor reject coplanar pixels.
`gs_stq_precision` and its GPU variant exercise actual GS register submission,
not direct raster calls. Twenty-four scenes cover triangles, strips, fans,
sprites, both PRMODE selectors, varying-depth/fixed-UV controls, sprite Q2 and
unchanged shared input vertices. The old GS input path fails both backends.
`scripts/gs_stq_reference.py --runner <gsrunner> --workdir <new-directory>`
checks the same 24 texel-boundary anchors in three independently rendered frames.
See `fixtures/gs-stq-reference.json` for provenance and coverage limits.
`scripts/gs_batch_precision_audit.py --reference <gsrunner> --native <ps2run>
--out <new-directory>` diagnoses a limitation of that proxy: an unused scissor
change splits mixed-depth batches and changes its texture samples. The same
ROM-free GIF payload reaches the runtime through an EE ELF and actual GIF DMA.
CPU/GPU preserve 96 anchors and identical split/unsplit patches; the reference
repeats its different behavior across three frames. This external audit is not
a CTest group, compiled-game test or console oracle. Evidence:
`fixtures/gs-batch-precision-audit.json`.

`gs_stq_precision_test` now checks 576 Q-boundary/primitive/PRMODE/winding/size
cases per backend. It exposes loss of a constant Q's last bit in odd-area GPU
triangle interpolation; the old GPU fails where CPU and PCSX2 select the first
texel. The corrected shader preserves constant S/T/Q exactly. The independent
`scripts/gs_precision_boundary_audit.py --reference <GSRunner> --native <ps2run>
--model-build <pinned-libgpu2-build> --out <new-directory>` repeats 32 Q-boundary
anchors through actual GIF DMA and both external models. The models still
disagree on other boundaries; this does not establish hardware precision.
Correction evidence: `fixtures/gs-constant-stq-correction.json`. Fresh
`fixtures/gs-constant-stq-requalification.json` records all 74 CTest groups
passing, the unchanged full 9,000-field GS stream, exact independent audio,
ABBA completed-GPU worker timings and the rebuilt ISO-only package. The two
below-99% exhibition samples and live/hardware qualification remain open.

`scripts/build_libgpu2_reference.py --source <clean-pinned-libgpu2-checkout>
--out <new-build>` builds a separate macOS headless research model, retaining
its GS math and original headless display classes. Only the unused X11 window
and host assert symbol are stubbed with aborts. All 13 upstream probes pass.
`scripts/gs_model_precision_audit.py --build <that-build> --out <new-directory>`
replays the same ROM-free GIF diagnostic from zero VRAM, checks 36 anchors and
three complete identical 4 MiB snapshots, and reports the upstream compatibility
filters (all zero for this input). A modified runner and unsupported packets are
rejected. The model keeps texels stable across unused scissor/depth changes; the
native and existing reference policies differ. This is research, not console
or full-game qualification. Evidence: `fixtures/gs-model-precision-audit.json`.

`fixtures/spu2-offensive-exhibition-audit.json` records a longer reset-started
strict-EE input recipe, through offensive plays and the second quarter. All
12,972,959 raw stereo frames and 4,860,411 MMIO reads match independently. The
private bounded FIFO transport was calibrated against the complete retained
9,000-field trace; the new full trace/PCM was not materialized. The public normal
audio audit can reproduce the recorded inputs with more disk space. Completed
headless worker timings exclude live display/audio and are not live-FPS checks.

`spu2_mix_test` drives actual ADPCM voices,
scheduled SPU ticks and stereo output through quiet/loud mixes, positive/negative
samples and signed master gains. It catches master-volume overflow before
final clipping; the old mixer turns a loud positive signal negative.

For repeatable CPU-controlled speed/audio runs, `web_probe.mjs --neutral-input`
holds both ports neutral and blocks accidental game-key input until the probe
ends. It cannot be combined with scheduled gameplay input. Reports include the
chosen audio-buffer target; compare actual emulated fields and starvation
transitions after warm-up rather than relying on displayed FPS alone.

The input test covers both keyboard sticks, L3/R3 mapping, two virtual
controllers, analog pressure, controller selection and disconnection, and
immediate release on focus loss, hidden pages and toolbar menus. It also feeds
multitouch events to the shipped handler, checking simultaneous sticks and
buttons, a down/up kicking motion, finger ownership and individual releases.
The test also checks press/release publication without a rendered frame,
gamepad polling from the animation loop and refreshing unchanged controls after
a backend reset or snapshot load. URL startup scripts retain player-one input
priority through their final release, player two stays live, and held physical
controls take over afterward; invalid script entries do not delay that handoff.
Physical devices still need testing.

`snapshot_pairing_test` verifies current machine/card/display restoration,
including pending card writes, legacy compatibility, corruption and executable
mismatch rejection, and failed card-write rollback. Card bytes are staged until
the entire machine body and metadata validate; a failed commit cannot leak its
card into a later flush. A structurally invalid body with a recomputed checksum
can still partially alter machine state, so failed loads require a player reload.
The browser state test runs the shipped quick-save/import and startup handlers,
checking cancellation, recovery-copy failures, bounded downloads, and preservation
of the existing slot after invalid imports. These doubles do not replace live
browser gameplay checks.

`sio2_input_test` checks real SIO2 analog-pad replies, the version-7 snapshot byte
layout, restoring saved controls while retaining current controller connections,
and concurrent host updates during polling, reset and snapshot operations.

`scripted_input_test` boots a synthetic guest and checks actual SIO2 replies
at vblank boundaries. A left-stick/button hold must survive an independent
right-stick schedule; an explicit left-axis hold takes precedence on its own
component. Final releases clear the script and subsequent live input remains
untouched. The old axis path erased the left hold and kept recentering live
input after the script ended.

`gs_readback_test` uses a real render-thread queue and GIF upload/readback
packets with software rasterization. It replaces four VRAM pixels and reads
them repeatedly at identical coordinates, checking that every read returns
the current pixels. The former coordinate-only byte cache fails the second
read by returning the first upload. The test requires no GPU or game data.

The card test drives the shipped storage coordinator with delayed and failing
IDBFS callbacks. It checks that failures cannot reload away the in-memory card,
retry preserves pending continuations, debouncing retains import callbacks,
writes never overlap, and newer saves become durable before a pending reload.

For local gameplay checks, `scripts/native_probe.py` wraps the native runner
with disc/card validation and a bounded input sequence. It preserves a JSON
report of the exact command, frame progress, GPU adapter, fallback entries,
log, final checkpoint and captured frames. Pillow optionally adds a PNG preview.
Use a new output directory for each run and keep disc-derived output private:

```sh
python3 scripts/native_probe.py --runner build/native-ncaa11/ps2run \
  --elf games/ncaa11/disc/SLUS_219.32 --disc games/ncaa11/disc.iso \
  --card games/ncaa11/exhibition.ps2 --state games/ncaa11/drive.state \
  --frames 600 --press 60:cross --out games/ncaa11/probes/drive
```

The probe explicitly enables the interpreter fallback and requires a formatted
card. Its success means the requested frame interval completed and a checkpoint
was written; inspect the images and game behavior for the scenario's assertions.
Add `--record-vu games/<game>/vu1` to retain newly encountered vector programs
for a later AOT rebuild; that path is recorded in the report's environment.

New probe reports include the runner and ELF SHA-256 plus card hashes before
and after execution, to identify which build and data produced the result.

The probe accepts gzip-compressed snapshots. If an old `checkpoint.state` has
been archived as `checkpoint.state.gz`, either path works: the probe expands it
in a temporary directory, records the archive as `source_state`, then removes
the temporary copy after the runner exits. An existing raw or archived output
checkpoint prevents accidentally reusing that probe directory. To load an
archive directly in `ps2run`, first restore it with `gzip -dk checkpoint.state.gz`.
Add `--compact-state` to compress a new output checkpoint after the run. The
probe checks the expanded SHA-256 before removing the raw duplicate and records
the archive path, format and checksum in its report.

The CDP browser probe, `scripts/web_probe.mjs`, also accepts `--keys file.json`
with events `{ "ms": 5000, "code": "KeyG", "down": true }`, or `--touches
file.json` with events `{ "ms": 5000, "type": "touchStart", "points":
[{ "id": 0, "x": 768, "y": 341 }] }`. Times are milliseconds after Start.
Use `--viewport 844x390` to fix touch coordinates, and `?touch` in the player URL
to expose touch controls. Each probe records its input sequence, releases held
inputs and resets viewport/touch emulation on exit. Use an isolated Chrome
debug profile; the probe navigates its first page tab.
Use `--screens 9000,10000,11000` to retain intermediate PNGs with elapsed time
and frame-counter metadata. Key acknowledgements are recorded as well; a late
CDP response cannot shorten a requested key hold into an instantaneous tap.
The probe foregrounds new pages and enables focused-page emulation for tests before
waiting for startup because the GPU presentation check needs animation frames.
The report records this setting; `--keep-open` retains the page and game state.
Each attached probe reapplies focus emulation because Chrome can reset it when
the previous CDP connection closes. Background rendering between probes is not
guaranteed. These runs do not validate physical window focus behavior.
Startup failures retain console
messages, resource timings and a screenshot in `.failure.json`/`.failure.png`.

Use `--card-hash` to record the card loaded from browser storage and its bytes
before/after the run. A subsequent probe with `--expect-card SHA256` and without
`--card` verifies a fresh page loads those exact bytes from IndexedDB. The hash
check does not force a storage flush; game writes must use the normal save path.
Use `--export-card path.ps2` to retain those bytes for another native or browser
probe before replacing the browser card. Export reads without forcing a flush,
checks its size and SHA-256 against the report, and refuses an existing path.

For long matches, `--keep-open` leaves the game running after a probe.
Use `--attach --keep-open` to observe or control that existing game without
restarting it or importing a card; its URL must match the active page.
`--attach` skips startup navigation, but without `--keep-open` the probe still
navigates to `about:blank` on exit, ending the running game. A new
`--stop-file path` lets the observer finish its report once that file appears.
Create it after observing the desired result. A stop marker requests the probe
to stop; it does not establish that a match or mode completed.

`ncaa_asset_audit_test.py` checks independently constructed TERF directories,
optional HSH1/COMP chunks, relative DATA offsets, compression metadata, invalid
bounds, QKL source references and preservation of work annotations. The real ISO
audit additionally validates all 60 TERF directories. Neither test establishes
MMAP decoding, semantic school mappings or HD rendering.

`spu2_envelope_test.cpp` drives real scheduled SPU output for exponential release,
decay and voice-volume sweeps on both cores. An attenuation-magnitude oracle
checks stereo PCM and completion to zero/sustain. The prior signed division
leaves ENVX at 4,095; the regression verifies the fix without treating an
unchanged real-game recording as proof of complete sound fidelity.

`spu2_gaussian_test.cpp` checks scheduled stereo PCM against pinned independent
convolution checksums: eight pitches on both cores, all fractional phases,
block/loop boundaries, key-on clearing, current FIFO snapshot restoration. Genuine pre-FIFO fixtures now cover
legacy migration separately. The pre-Gaussian runtime fails the new test. Older snapshots
cannot restore history they never stored, so migration checks convergence after
three source samples advance rather than claiming an exact initial waveform.

`spu2_routing_test.cpp` checks 58 scheduled routing/capture cases: low/high voice
masks, left/right VMIX and MMIX isolation, both cores, raw voice capture and
continued ADSR while masked, wet voice capture, signed AVOL/BVOL, DMA input,
core-0 cascade through core 1 and snapshot restoration. The former flat mixer
fails the first isolation check. Mixing regressions also require saturation of
the voice bus before master attenuation; clipping only at the DAC is incorrect.
Reverb processing, wet input/external MMIX gates and independent PS2 PCM captures
remain outside this coverage.

`spu2_sweep_test.cpp` checks 96 scheduled voice/master sweep cases across both
cores: signed phase and clamping, linear/exponential modes, frozen rate,
channel independence, continued clocks without key-on, current-volume readback,
rate-change phase and current snapshot gain/clock restoration. A legacy wire
fixture checks conversion of elapsed voice ticks; old master sweeps initialize
from the full gain rendered by the previous runtime because no history existed.
The 18 pinned trajectories in `spu2_sweep_golden.hpp` were separately executed
through the independent PS2 emulator reference's sweep methods and agree with
the golden PCM checksums. They qualify the tested proxy behavior, not console
hardware accuracy or extreme-rate/write-latency behavior.

`spu2_fifo_test.cpp` checks 1,526 cases on both cores against pinned independent
PS2 emulator traces: ADPCM predictors/shifts, Gaussian startup, zero/fractional/
maximum/clamped pitch, repeat/end flags, manual loop-address updates and live
header flag changes. Each trace supplies PCM and four batches of NAX/ENDX/LSA.
Additional cases check FIFO fill at pitch zero, no IRQ for an unfetched word,
cross-core fetch IRQs, NAX write alignment and address processing while stopped.
Reserved predictors match proxy behavior; hardware qualification remains open.

`spu2_modulation_test.cpp` checks 2,820 scheduled noise/PMON and snapshot cases.
It compares 448 independent short emulator trajectories, repeated on both
cores and voice groups 0–2, 15–17 and 21–23, plus 64 long noise trajectories
of 131,072 samples each on both cores. PCM checksums and decoder addresses cover
shared noise, muted/cascaded modulators, high mask words, live clock/loop flag
changes and late key-on. Version-13 snapshots retain the next 96 stereo samples
exactly; legacy states initialize unavailable history consistently. The
reference methods, hashes and scope are in `fixtures/spu2-modulation-reference.json`.
The prior implementation fails both noise-selection PCM and ADPCM-only PMON
address trajectories. This is emulator proxy evidence, not hardware qualification.

`spu2_legacy_audio_test.cpp` uses Zlib when available to load actual synthetic
component-state streams emitted by pre-FIFO commit `af3f109`, in formats 8/10.
Their next 64 stereo samples match the original runtime exactly after migration.
Fixture provenance/hashes are in `fixtures/spu2-legacy.json`. These fixtures
contain no game assets. The test does not synthesize an older state using the
new decoder's data layout or claim exact timing for every historical state.

`spu2_reverb_test.cpp` checks 2,258 cases. Pinned independent emulator trajectories
supply PCM and both effect-RAM checksums for voice/DMA/external/dual-core wet
routes, channel gates, dry mixing, signed/zero EVOL, narrow/wrapping/aliased and
invalid regions, and enable transitions. Separate cases exercise both read and
write IRQs across cores and version-12 restoration of coefficients/FIR history/
clock phase. Coefficient readback and ignored EEA-low writes are also checked.
Provenance is in `fixtures/spu2-reverb-reference.json`. This verifies the tested
proxy behavior; it does not prove hardware arithmetic, bus ordering or fidelity
of every real-game sound. Older states never stored effect coefficients/history.

`gs_bilinear` checks 46,080 CPU samples against independently executed PCSX2
SIMD results; `gs_bilinear_gpu` and `gs_bilinear_direct_gpu` repeat them with
pre-decoded and direct GPU sampling. All RGBA channels, 16×16 fractions, UV/STQ,
sub-1/16 fractions, non-unit Q and negative/wrapped footprints are covered.
The old CPU and GPU paths both round 0→255 at 1/16 to 16 instead of 15.
The fixture manifest pins the reference headers, private harness and numeric
results. This qualifies the sampled filter component against an emulator proxy,
not complete game frames or console hardware.

`gs_fog` and `gs_fog_gpu` each check 55,296 outputs against independently
executed SIMD fog operations: 36 RGB/alpha color sets, all 256 integer F values,
and a fractional gradient, through points, lines and triangles with vertex or
texture colors. The prior weights darken equal colors by one; keeping only
integer F also fails the gradient anchors. The fixture manifest pins source,
private harness and numeric output hashes. General scanline/subpixel stepping
and console capture qualification remain outside this component coverage.


`gs_coordinates`, `gs_coordinates_gpu` and `gs_coordinates_direct_gpu` each
check 41,488 sample outputs plus two framebuffer-feedback cases. Golden values
come from independently executed SIMD float-to-fixed conversion, integer bias,
shifts and four-bit lerps. Cases include adjacent floats at fractional
boundaries, signed conversion limits, all wrap modes and repeated extreme
batches. The GPU tests exercise both predecoded (144 dispatches) and direct
texture access. Feedback cases independently expose stale reads with the old
host hazard bounds. See `fixtures/gs-coordinates-reference.json` for pinned
sources, fixture hashes and the component proxy's hardware limitations.


`disc_boot` checks direct ISO boot using a synthetic ISO9660 image and ELF32
MIPS executable. Its 29 checks cover BOOT2 whitespace/case, missing/foreign boot
targets, complete bounded file reads, corrupt/truncated directory records and
extents, executable format/table/segment bounds, BSS and scratchpad loading.
Malformed later ELF segments must leave guest memory and the output entry
unchanged. No proprietary game data is required.


The optional `scripts/gs_reference_smoke.py` uses an external PCSX2 GSRunner,
not CTest's internal rasterizer. See `fixtures/gs-full-frame-reference.json`.
It generates a ROM-free v8 GS dump, forces software/surfaceless replay into a
new directory, checks PNG CRCs/encoding and requires three exact 64×64 RGB
outputs, destination blending a different color at every VSync with a saved
nonzero pixel. This calibrates screenshot labels (file label N contains VSync
N+1) and detects misplaced initial VRAM. Pinned C++ types give a 364-byte VRAM
offset and 4,194,752-byte v8 freeze. Both eight- and sixteen-byte padding controls
fail the same sentinel check. See `fixtures/gs-freeze-reference.json`.
The transport rejects missing/stale output;
no-op-renderer and corrupt-PNG negative controls were exercised. Four calibrated
cold-boot game samples now exceed 99%; broader independent scene/hardware
qualification remains open. These optional external checks are separate from
the internal CTest groups. Seven independent snapshot-initialized stadium samples
now reach 99.682–99.878% after mip/precision corrections; the reference's normal mipmapping remains enabled
for qualification. Disabling mipmaps is a separate diagnostic, never a passing
accuracy result. See `fixtures/gs-stadium-reference.json`.
The one-line reference-runner host patch selects the current `Backend=Null`
setting so graphics validation does not open device audio.


`gs_mipmap`, `gs_mipmap_gpu` and `gs_mipmap_gpu_direct` each check 792 scenes
from 264 independent input anchors, across sprites and both triangle windings.
They cover levels0–6, filter modes, signed bias, Q/LCM/FST, clamp modes, automatic
bases and queued upload/framebuffer hazards. Each case checks nine interior
pixels, preventing a passing SIMD lane from masking a spatial error. The pinned
reference has a blue-fraction defect in two constant-LOD SIMD lanes: 16 inputs
show lane differences. A fixed source-verified lane1 supplies the anchors; native
pixels must remain uniform. See `fixtures/gs-mipmap-reference.json` for the scope
and limitation. Regenerate with an external runner using:

```sh
python3 scripts/gs_mipmap_reference.py --runner /absolute/path/pcsx2-gsrunner --workdir /new/output/directory
```

`gs_texfunc` and `gs_texfunc_gpu` check 128 exact RGBA cases with independently
calculated 8.7 interpolation and modulation anchors. The external replay verifies
RGB and alpha-test outcomes across three frames; stored alpha comes from numeric
anchors, not presentation PNG alpha. All four texture functions, TCC, flat and
Gouraud shading, both windings and an alpha-rejection boundary are covered.
`scripts/gs_texfunc_reference.py` uses the same runner/workdir arguments.
See `fixtures/gs-texfunc-reference.json`. Old sampling, area-scaled Q for LOD,
and truncated-color controls fail on both CPU and GPU. The full suite contains
63 groups; broader scene and physical-console qualification remain separate.


`fixtures/gs-additional-stadium-reference.json` records fourteen more independent
snapshot-initialized samples: exhibition 99.083–99.145%, older widescreen
99.711–99.739%. Together with the seven short-game samples, all 21 exceed 99%
within two RGB levels with reference mipmapping enabled. Each route covers only
eight captured fields and supplies native initial VRAM; whole-game and console
accuracy remain unproven. Capture bridges preserve ordinary native images/PCM.


`gs_address`, `gs_address_gpu` and `gs_address_gpu_direct` use 10,240 independent
address cases from actual PCSX2 v2.8.2 `GSLocalMemory::PixelAddress*` calls.
Eight formats, zero/odd widths, unaligned/wrapping bases, and coordinates through
y=256 cover the known stride and final-depth-XOR failures. Each backend checks
24,320 read channels and 10,240 uploads against an independently constructed
entire-VRAM image. Upload values are constant, so write ordering is outside this
coverage. The GPU paths exercise 302 and 0 decode dispatches respectively.
Separate old zero-stride and old depth-XOR controls fail on both backends.
The dense actual CPU-address probe also matches all 2,097,152 reference outputs.

`reference/gs_address_oracle.cpp` is the ROM-free fixture producer. Build it
against pinned external PCSX2 headers and its unmodified `GSTables.cpp` object,
then capture stdout to regenerate `gs_address_golden.hpp`. The fixture manifest
pins the header, table object, producer, gold and local build-command hashes.
See `fixtures/gs-address-audit.json` for scope and provenance. These tests are
component proxies and do not qualify console rendering accuracy.


`template_search` checks legacy observed bounds, explicit wider bounds, malformed
and overflowed metadata, duplicate declarations and preserving prior output on
failure. `ncaa_reader_templates` checks search-area validation and preparation;
`code_templates` verifies dispatch at unobserved placements near both EE RAM
bounds and rejects same-hash static instruction mutations. The full suite now
contains 64 groups. See `fixtures/ncaa-reader-search.json`.

`fixtures/gs-replay-reference.json` records seven paused-replay and seven photo
confirmation samples. The first replay sample remains included at 99.047% with
maximum error 255; the other replay samples reach 99.790–99.818%. Photo confirmation
reaches 99.860–99.999%. All 35 saved-route samples exceed 99% within two RGB levels,
but these short snapshot-initialized proxies do not qualify whole-game/console
accuracy. Compiled/interpreter replay/photo image and PCM parity is a separate
native-execution regression, not independent SPU2 accuracy evidence.
