# NCAA Football 11 implementation status

The current focus is smooth, stable gameplay and continuous audio in the
native and web players. The rendering fidelity and 720p asset work are tracked
in the existing plans. Existing offline-mode coverage remains regression
evidence. See the [fidelity gates](ncaa-football-11-fidelity.md),
[machine-readable baseline](ncaa-football-11-fidelity-baseline.json) and earlier
[audit and plan](ncaa-football-11.md).

## GS dithering and software raster timing

The software and WebGPU renderers apply the GS's signed 4×4 DIMX matrix to
16-bit framebuffer writes when DTHE is enabled. The guest pixel coordinates
select the RGB offset, which applies after blending and before clamping or
wrapping. The new tests cover both 16-bit layouts, matrix updates between
queued draws, and 24-bit and 32-bit control cases.
Both renderers also ignore destination-alpha tests on 24-bit framebuffers,
where the GS has no stored destination alpha bit to test.

The software renderer also tests destination alpha and depth before sampling
the texture. On the Apple M1, two matched headless kickoff trials per build
averaged 114.42 ms/field before that change and 108.74 afterward. The WebGPU
renderer averaged 22.74 ms/field on the earlier build and 22.89 on this build
over a longer kickoff sample, which leaves that segment above the 16.68 ms
NTSC field budget.

The final Chromium build's 720p comparison measured 48.82 fields/s on the
kickoff and 43.01 on the defensive drive, versus 50.32 and 42.47 on the earlier
build in the same test session. Both builds reported audio underruns.

## 480p output fallback

The browser's Display settings can cap output at 480p while keeping native
1× rendering and the game's widescreen format. The 720p default remains.
Two matched Chromium WebGPU runs per resolution on the Apple M1 averaged
52.24 fields/s at 720p and 52.16 at 480p for the kickoff route. The defensive
drive averaged 45.05 at 720p and 45.33 at 480p. Both resolutions continued to
show audio underruns. The runs capture the field ID attached to each render
submission so the final screenshot can wait for the exact replay field.
The desktop's `PS2_OUTPUT_HEIGHT=480` option produced an 854×480 drawable.
The first four statistics intervals of the kickoff averaged 30.60 fields/s at
480p and 30.59 at 720p in unfocused desktop windows.

## Kickoff return playability check

The desktop window defaults to its logical resolution. The NCAA browser
launcher caps the presentation buffer at 1280×720. The presentation shader
also skips samples whose interpolation weight is zero, and SDL waits for
60 ms of PCM before starting the audio device. The desktop can request its
full Retina drawable with `PS2_HIDPI=1`.

The Apple M1 route restores a widescreen Oregon–LSU kickoff return at field
9194 and advances to field 9900, through the first defensive play-call screen.
Both runtimes use internal 1× and stock art. The final 1280×720 frame in
Chromium matches the earlier build pixel for pixel. The desktop moves from
37.83 to 39.24 fields/s in the first four reported intervals, with the drawable
reduced from 2560×1440 to 1280×720. The updated desktop build at 2560×1440
measures 37.92 fields/s in those same early intervals.

Chromium measures 30–35 fields/s during the slow part of the return and
approaches 60 when play calling starts. In the matched Retina runs, reducing
the backing buffer helps the 95th-percentile frame callback gap slightly
(40.25 to 38.52 ms) and leaves observed audio starvation in the same range.
The 80, 120, and 160 ms audio targets still record 22–23 underrun transitions
on the candidate. A 128-thread texture decode trial gains about one field per
second over the 64-thread run, which is insufficient evidence to change the
default. Diagnostics and raw logs are in `build/playability`.

### Raster and audio follow-up

The field-9220 profile records about 19.6 ms of instrumented raster work,
4.4 ms of texture decoding, and 2.2 ms of palette loading per field. Most of
the raster time is in textured triangle batches. A fast path for bilinear
samples with a zero-weight axis preserved all 15 sampled game images but
raised completed-GPU time from 24.38–24.70 ms to 26.06 ms. It was dropped.
Grouping independent texture decode jobs reduced 54,831 dispatches to 10,654
on this route. Its timing overlapped the control. An opaque blend fast path
also overlapped the control. Both remain private experiments.

At 1× on Apple M1, the 8×8 tile experiment reduced fenced kickoff time from
23.91–24.37 ms to 23.00–23.11 ms. In matched native window runs, the early
interval rate was 39.91 fields/s with 16×16 and 46.04 with 8×8. Nine GPU and
texture checks passed at 8×8. Sixteen remains the default. In the separate
stadium replay, 8×8 ranged from 27.85 to 36.64 ms against 27.38 to 27.88 ms
with the original tile size. Browser kickoff runs at both tile sizes
produce the same final 1280×720 pixels.

The worklet now measures frames without fresh PCM after playback starts.
It can bridge an isolated short producer delay during the underrun fade
after at least 250 ms of steady PCM, when two output blocks are ready.
Repeated or longer gaps refill the full prebuffer. The synthetic regression
checks both branches and verifies steady stereo PCM stays exact.
In the headed Chromium kickoff comparison, both refill policies recorded 21
underruns. About 2.5 seconds of output lacked fresh PCM in each run. The
isolated-gap fix is in place and the sustained gameplay audio gate remains
open. Measurements are in `build/playability/raster-profile/tile-audio-summary.json`.

The rebuilt native and browser players also restore the defensive play-call
checkpoint, select the formation through controller input, and advance through
the snap into a pass in flight at field 10740. Headed Chromium reaches 42.29
fields/s across the 900-field measurement window and records 78 audio underruns.
The final 1280×720 frame and callback log are in
`build/playability/raster-profile/browser-defensive-drive`.

### Native-speed measurements

The gameplay cadence probe reports the slowest rolling 60-field window
alongside the mean, worklet underruns, and missing PCM. Native NTSC's
60000/1001 cadence corresponds to about 16.68 ms per field. The prior
720p browser results drop to 25.46 fields/s during the kickoff route and
32.36 during the defensive route, even when their overall means are higher.
Run `scripts/check_ncaa_display_probe.py --gameplay-cadence` against a browser
gameplay report to reproduce those measurements.

`PS2_DECODE_MIN_COVERAGE=50` is an optional renderer experiment. A texture with
an estimated clipped screen footprint below half its texel count stays on the
original direct sampling path. The kickoff range improves from 24.30–24.42 ms
to 23.24–23.60 ms per field, while decode dispatches fall from 54,831 to 1,428.
The defensive and separate stadium timing ranges overlap their controls.
The threshold stays at zero by default. Testing two pixels per GPU invocation
made the kickoff slower. Precomputing the texture format on the host and using
a separate shader for batches without framebuffer feedback provided no
repeatable gain. Raw results are in `build/playability/sixty`.

In the matched headed Chromium run, the stock kickoff route averaged
50.03 fields/s and the defensive route averaged 37.01. At 50% decode coverage
they averaged 49.23 and 35.54, with more reported audio underruns. The native
build produces identical output at all 15 sampled kickoff fields and at the
exact defensive capture field 10740. All nine targeted graphics checks pass
with the optional filter enabled. The browser timing evidence does not
support making it the default.

The browser defensive screenshots can capture different presentation fields
at the same emulated stop field. A repeat with decoding unchanged produced a
different image, and a repeat with the filter enabled matched the original
unfiltered image byte for byte. Timing and screenshot parity therefore use
separate evidence. The defensive pixel check uses the native exact-field
readback at 10740. The browser kickoff images also match pixel for pixel.

## Launcher recovery and deployment candidate audit

The launcher now stops input polling and stale FPS when the engine halts,
ignores late frame callbacks, and offers **Reload player** after play stops.
Synchronous launch errors, rejected JSPI execution and failures reported by the
engine script recover safely after the launch overlay has been removed. Recovery
retains the first error, disables unsafe file operations, and leaves existing
browser saves intact. Late save cleanup cannot re-enable imports after failure.
Enter still activates Play and toolbar buttons; it sends Start when the game
canvas has focus.

All **75 CTest groups pass**. After the final HTML-only fixes, the four affected
web groups pass again, and the staged HTML passes runtime-recovery and snapshot
validation. The new halt regression fails against the previous shell. The full
web build passed; the final shell uses that exact validated WASM unchanged
(`d865215e…`). No shader, guest timing, audio or quality change is included.

The unpublished ISO-only candidate is
`build/ncaa11-launcher-runtime-polish.tar.gz` (17,035,330 bytes; SHA-256
`c3fc9d1f5e3f7c2d0cf1c598fe654c2866e1a174c03cc32877fb049c0835830a`).
All nine manifest entries, gzip round trips and 14 archive files were verified.
Loopback HTTP checks confirm isolation headers, WASM MIME type, and 404s for
private ISO/ELF/card/state paths. The preload remains 161 bytes of boot metadata;
no ISO, BIOS, game assets or saves are shipped. The earlier qualified constant-STQ
release remains unchanged. Evidence:
`tests/fixtures/web-runtime-recovery-audit.json`.

Live verification of the new UI remains pending because the browser-control
tool is unavailable. Native speed throughout gameplay, physical-device audio
and the original 99% rendering gate remain open; this candidate does not claim
to meet those gates.

## Native-speed scheduling audit

Two scheduling corrections now pass native regressions and a live browser
timing-window check. The web render loop
now captures its wake epoch before checking disc requests, so a request arriving
between that check and an empty GS queue cannot sleep through the 50 ms timeout.
The regression returns immediately with the fix; its old-order control waits
255 ms and fails. GPU-complete timing probes now enqueue their device fence
through the VU/render path instead of using render-thread WebGPU handles from
the emulation worker. Its regression passes with the correction and fails when
linked against the previous runtime. All 74 CTest groups pass (109.73 seconds).
These changes do not alter guest timing, shaders, quality, audio samples or the
rendering comparison threshold. Browser speed improvement is not yet qualified.

The Mac was unlocked and the in-app browser successfully loaded the local ISO
and rendered menus and 3D gameplay. A snapshot-started baseline froze when its
GPU timing probe reached its start point; removing that probe let the same
snapshot advance beyond field 18,000. Reported gameplay rates varied, including
below native speed; builds overlapped part of that diagnostic run, so it is not
a controlled performance comparison. The rebuilt browser passes both GPU-complete timing boundaries: fields
4,500–7,200 average **19.28 ms/field**, and the game continues beyond field
8,000 without a worker error. Menus reach 60 FPS, while the coin-toss sequence
still falls to roughly 37–42 FPS. This is a single snapshot-started diagnostic,
not a controlled speed A/B or sustained-native-speed qualification. Details:
`tests/fixtures/native-speed-scheduling-audit.json`. The qualified constant-STQ
release package remains unchanged.
Physical-device audio and sustained native speed remain open. A separate
one-field GPU profile identifies raster work as the largest cost: 19.92 ms
out of 22.81 ms in the instrumented submission, with the largest triangle and
sprite batches accounting for 9.50 and 8.45 ms. Per-command profiling adds
passes/readback overhead and is not a live speed measurement.

## Raster tile experiment: original default retained

An 8×8 raster workgroup and matching CPU bin grid passed all 74 CTest groups
(81.53 seconds), all 15 GPU conformance checks and ten exact gameplay-image
comparisons. A native headless ABBA test improved from 18.475 to 17.455 ms/field
(5.52%), but the live browser comparison did not improve: **19.23 ms/field
with 16×16 versus 19.35 with 8×8** over fields 4,500–7,200. Both runs use the
same snapshot, scripted input, native 1×, widescreen and 80 ms audio buffering;
the physical canvas is identical and no build runs concurrently. The coin toss
still runs around 38 FPS. This is one initial A/B pair, not sustained-speed
qualification. The production shader and tile bins are restored to their
original 16×16 values. The unpublished 8×8 browser build remains private research.

This distinguishes the headless gain from the actual browser objective. Evidence: `tests/fixtures/native-speed-tile-audit.json`. The native-speed
goal and original 99% rendering gate remain open.

## Browser render-loop wall-time accounting

The opt-in `PS2_WEB_LOOP_PROFILE=1` diagnostic now separates disc servicing,
render work, presentation waits, UI notification, browser yields and empty-queue
waits. A live snapshot-started run preserves the original 16×16 renderer and
pacing. Its 194 recorded windows account for elapsed time within 7.42 ms per
window; no worker error occurs. Fields 4,500–7,200 average 20.00 ms/field in this
instrumented run, which is not a speed A/B.

Across coin-toss windows at fields 5,750–6,150, render work uses about 64.0% of
wall time and presentation waits 35.0%; browser yields use 1.0%. During the
field-8,100–8,500 gameplay windows, render work uses 45.9%, presentation waits
53.3% and yields 0.7%, at about 35.4 presents/second. This is wall time rather
than CPU utilization: render work includes driver calls and any nested GPU
waits. Disc service and UI notification are negligible in these windows. This
rules out changing the ordinary MessageChannel yield budget as the primary
fix. A subsequent bounded-GPU presentation experiment also failed to improve
the replay window; the original presentation policy is retained. Evidence:
`tests/fixtures/web-render-loop-audit.json`. Default playback is unchanged.

## Presentation pacing and shader audit

A new private checkpoint captures the stadium view at field 18,000. Using the
same browser binary, state, native resolution and 80 ms buffering, the original
presentation policy measures **22.99 ms/field** over fields 18,060–18,660. An
experimental limit of two GPU-completed presents, without the per-frame browser
animation wait, measures **23.49 ms/field**. It does not improve the replay;
waiting shifts into GPU completion. The window includes a later scene
transition. The experimental code is removed from production and preserved
privately. Evidence: `tests/fixtures/web-gpu-pacing-audit.json`.

The largest inspected batch at field 18,060 contains 12,531 triangles and no
other primitive kind. A private triangle/sprite pipeline specialization keeps
original batch membership, order and arithmetic; mixed batches retain the
generic shader. It passes all 15 GPU conformance checks and eleven exact
native gameplay-image comparisons. Preliminary native timing, including image
capture, is 17.78 → 16.97 ms/field. This is not an ABBA or live browser result,
and the candidate remains outside production.

## Slow stadium replay profile

The Mac slept during both repeated headless timing series, including the series
with an idle sleep assertion. Those elapsed times are invalid. Separate GPU
timestamp profiles cover fields 18,264–18,268, within the earlier browser
slowdown. Baseline raster work averaged **28.15–37.83 ms per field** across
two profiles. The largest triangle batch contained roughly 25,000–29,000
primitives and alone took about 8–10 ms in the first baseline profile.

A private prototype groups independent texture decodes that use the same
workgroup count. Across the five fields, decode dispatches dropped from
**1,515 to 367**. Average decode GPU time decreased in both profile comparisons,
from 2.13–2.52 ms to 1.28–1.59 ms per field. All 15 conformance checks pass
and eleven replay images match byte for byte. Total GPU time varied with
raster work, and per-dispatch timestamp instrumentation adds overhead. Both
experiments remain private pending a controlled browser comparison.
Evidence: `tests/fixtures/native-speed-stadium-profile.json`.

## Adaptive raster tiles on the stadium replay

GPU timestamp profiles at fields 18,264–18,268 show that finer tiles lower
the largest triangle batch from **8.85–9.18 ms** with 16×16 tiles to
**6.64–6.96 ms** with the finer grids alone. The 8×8 grid reduces the
number of pixel and primitive candidate pairs in that batch by 66% despite
adding bin entries. Applying 8×8 only to batches with at least 8,192
primitives lowers the total measured GPU work from 32.44–32.75 ms to
32.12 ms per field. A density rule with 8×4 tiles measures 32.67 ms.
The 8×8 grid applied throughout measures 30.56 ms in this scene, and the
earlier whole-window live browser trial did not improve.

The combined density and texture decode prototype takes fewer decode
dispatches and measures 41.15 ms total in its profile as raster time varies.
All three new variants match eleven reference captures byte for byte.
The profiles instrument individual GPU dispatches, and host sleep invalidates
elapsed playback measurements. The production renderer retains the 16×16
grid. Evidence: `tests/fixtures/native-speed-stadium-tiles.json`.

## Early triangle fragment tests

A private shader moved scissor, scan mask, destination alpha and depth tests
ahead of triangle color and texture interpolation. It used the same test
formulas, depth values and draw order. Eleven stadium replay images match byte
for byte. In an ABBA GPU timestamp comparison at fields 18,264–18,268,
the original raster averaged **28.14 and 37.01 ms per field**. The candidate
averaged **46.28 and 39.24 ms**, with the same dispatch counts. It was slower
on the largest batch in every sampled field. The original shader remains in
production. Evidence: `tests/fixtures/native-speed-stadium-early-depth.json`.

## Per-pixel render target caching

Two private shaders kept either depth alone or depth and 32-bit color in
per-pixel registers through an eligible raster dispatch. The host applied
format, address and texture alias checks before selecting the cached path.
Both paths ran on 65 of 95 raster batches in fields 18,264–18,268, including
the largest triangle batch in every field. All eleven gameplay captures
match byte for byte for each variant.

The largest batch averaged 8.63–8.76 ms in the depth-only controls and
8.79–9.16 ms with depth caching. In the color and depth comparison, the
largest batch averaged 8.64–8.80 ms in the controls and 9.03–9.50 ms with
caching. Timing across the full field varied more than the matched batches.
Neither approach qualified as a speedup, so the production shader stays on
the existing path. Evidence: `tests/fixtures/native-speed-stadium-render-target-cache.json`.

## Private browser build for texture decode batching

A single optimized browser build now accepts `PS2_BATCH_DECODE=0` or
`PS2_BATCH_DECODE=1` to select individual or batched texture decodes.
The matching native build reproduces all eleven reference images in both
modes. Over the 660-field replay, batching lowers decode dispatches from
111,627 to 19,900, a reduction of 82.17%.

The local benchmark server at `build/native-fps-raster/serve_decode_ab.py`
prints both URLs for the same binary and checkpoint. Its routes, isolation
headers, WASM MIME type and private file exclusions passed HTTP checks, and
the emitted launcher passed the runtime recovery test. The browser timing
window spans fields 18,060–18,660 at native resolution with 80 ms audio
buffering. Live browser timings are still pending. Evidence:
`tests/fixtures/web-decode-ab-readiness.json`.

## Bilinear coordinate reuse

The largest stadium batch uses bilinear filtering for every sampled triangle.
Roughly half its triangles use mip levels, which rules out a no-mip shader for
that batch. The general shader now computes the two wrapped coordinates per
axis once and shares them across the four taps. It also selects the decoded
or direct texture path once per sample. Texel conversion and blend rounding
are unchanged.

In an ABBA native GPU profile of fields 18,264–18,268, raster time averaged
**28.06 and 31.33 ms per field** in the controls and **24.50 and 24.49 ms**
with coordinate reuse. The largest batch averaged 8.58–8.69 ms in the
controls and 7.33 ms with the change. Eleven replay frames match byte for
byte, and all 15 targeted graphics tests pass after retrying one timeout.
Variants for restricted texture paths and packed channel interpolation
remain private because they did not show a consistent gain. Sustained web
playback speed remains unverified. Evidence:
`tests/fixtures/native-speed-stadium-bilinear.json`.

## Bilinear browser build and follow-up profile

The coordinate reuse change now has a private ISO-only browser bundle at
`build/native-fps-raster/deploy-bilinear-reuse`. The compiled launcher,
manifest hashes and gzip round trips pass verification. A loopback comparison
server offers the reviewed baseline and the candidate on the same origin
with the same stadium checkpoint and timing window. HTTP checks verified
both runtime hashes, isolation headers, WASM MIME types and private file
exclusions. Live browser timings are pending. Evidence:
`tests/fixtures/web-bilinear-readiness.json`.

A further private prototype shared GS page and swizzle index calculations
across direct bilinear taps. It matched all eleven replay images. The first
profile overlapped the web link and gave mixed results. With the link
finished, the ABBA repeat measured **37.80 and 34.09 ms** of raster work per
field in the current controls and **43.21 and 39.63 ms** with the address
reuse prototype. The browser bundle contains the committed coordinate
reuse without this later experiment.

## Grouped bilinear texel conversion

The direct bilinear path now chooses the pixel format and palette conversion
once for all four texels. It retains the original per-texel channel values
and bilinear rounding. The largest stadium batch averaged **7.48–7.52 ms**
in the controls and **6.53–6.55 ms** with grouped conversion. Full-field
raster timing overlapped across trials. These are instrumented native
GPU measurements.

All 15 graphics checks pass. Eleven images from the saved stadium replay
match byte for byte. A separate cold ISO boot runs the same 9,000-field
controller-to-exhibition route and matches all ten existing native images,
including fields 3,600 and 5,400. The run has no compiled dispatch misses
and uses a private card copy. This confirms parity with the existing
native captures. The independent rendering gate and live browser speed
remain open. Evidence: `tests/fixtures/native-speed-stadium-bilinear-conversion.json`.

## Mip sampling experiments

Two follow-up shaders preserve all eleven saved stadium images. Passing
the filter choice separately and returning early at level zero increases
raster time to 34.79–36.37 ms per field in the five-field GPU profile,
versus 23.02–32.43 ms in the controls. Reusing the base texture format
and recalculating only mip buffer location and pitch measures
29.04–29.95 ms, within the control range of 22.43–30.51 ms. Neither
variant qualifies for promotion. Evidence:
`tests/fixtures/native-speed-stadium-mip-sampling.json`.

## Raster bounds experiments

Two private variants preserve all eleven stadium replay images. One packs
the existing horizontal and vertical bounds checks into integer operations.
The other also uploads a contiguous bounds array and delays loading shader
state until after the bounds test. Six serial native profiles, ordered
control, compact, packed, packed, compact, control, show the same dispatch
counts. Raster time per field is **22.67–25.24 ms** in the controls,
**23.06–23.12 ms** with only the packed check and **23.66–23.75 ms**
with the compact array. Neither exceeds the faster control, and the compact
array adds upload bytes. Production retains the existing bounds path.
Evidence: `tests/fixtures/native-speed-stadium-raster-bounds.json`.

## Grouped conversion browser build and palette experiment

The grouped bilinear conversion has a verified private ISO-only bundle at
`build/native-fps-raster/deploy-bilinear-convert`. All nine manifest entries,
gzip round trips, emitted launcher recovery, WASM MIME type and isolation
headers passed verification. The loopback server excludes private disc,
card, executable and snapshot paths. Live browser timing is pending.

A separate shader prototype carries palette entries in the invocation that
owns them across consecutive CLUT loads, removing the internal barriers.
It matches 17,408 entries against the CPU reference across 34 sequences
and matches eleven saved stadium images and ten cold ISO replay images.
Palette time averages 1.93–2.11 ms per field in its two runs, versus
2.10–2.14 ms in the controls. Total GPU time increases in both runs, so
the prototype remains private. Evidence:
`tests/fixtures/web-bilinear-conversion-and-clut-audit.json`.

## Bilinear-only raster specialization

A private pipeline skips nearest-filter branches only when every textured
setup guarantees bilinear sampling. All 95 raster dispatches qualify in the
five sampled stadium fields, and all eleven replay captures match exactly.
The largest batch is slightly faster in the instrumented profile.

Two completed-GPU timing series cover fields 18,235–18,370 without image
capture. The control spans 27.02–30.79 ms per field and the candidate spans
26.78–29.91 ms. The first order favors the candidate, while the reverse order
favors the control. No sleep events occur during the runs. Both remain well
above the original NTSC budget of about 16.68 ms per field, and the specialist
pipeline remains private. Evidence:
`tests/fixtures/native-speed-stadium-linear-specialization.json`.

## Base mip decoding and submission policy

Three private prototypes decode only the base of eligible mipmapped textures.
The shared pool variants reduce decode dispatches from 1,515 to 526 over five
stadium fields because large bases displace other textures across the
submission. A separate 1 MiB pool preserves all 1,515 regular dispatches and
adds 65 mip-base decodes. All three variants match eleven replay captures.
The reserved pool's 25.74–26.85 ms per field in the first completed-GPU
timing series becomes 27.41–27.48 ms on repeat, close to the fastest
27.50 ms control. The pool is kept out of the runtime.

A separate same-binary test uses the current grouped-conversion shader.
Batched dispatches drop from 111,627 to 19,900 over 660 fields, and individual,
batched, and direct-only modes all match the eleven captures. Across the
135-field slowdown, batching saves about 0.3 ms per field in both comparisons.
Direct-only sampling takes 28.32–28.68 ms. These are native results, and the
browser dispatch savings still need live measurement. Evidence:
`tests/fixtures/native-speed-stadium-decode-policy.json`.

## Raster target address reuse

The raster shader computes framebuffer and depth addresses once per pixel
invocation. Those layouts are fixed by the host batch key. Fragment reads,
writes, blend formulas and draw order retain their existing behavior. The
in-place swizzle table check found that all interior bilinear footprints
use four separate words, so shared texel word loads were dropped as a candidate.

An ABBA comparison over the 135-field stadium slowdown reduces completed-GPU
native time from **29.28 ms to 24.93 ms per field** on average. The five-field
instrumented raster profile drops from 24.90–26.67 ms to 19.82–20.24 ms per
field. Eleven stadium captures and ten captures from the cold 9,000-field
ISO replay match byte for byte. All 15 graphics checks pass. A regression
also exercises layout changes at scales 1×, 2× and 3× and catches removal
of pitch from the batch key. Sustained native-speed browser playback
remains unverified. Evidence:
`tests/fixtures/native-speed-stadium-target-address-reuse.json`.

## Current GPU coordinate correction

A saved-view controller-screen study now compares the same original packets
through both GS models. After redraw, the second model agrees with native at
99.79–99.81%; clearing both initial color framebuffers produces identical full
model VRAM by the second VSync. This supports the precision/batching
investigation without replacing the original reference or the reset-started
99% gate. It adds no runtime/release change. Details and limitations:
`tests/fixtures/gs-controller-model-study.json`.

Constant S/T/Q GPU triangles now preserve their exact coordinate values. The
old GPU selected a neighboring texel when float interpolation erased the last
Q bit; CPU and independent PCSX2 agreed on the original texel. The expanded
576-case regression passes on both corrected backends, and the separate
32-anchor GIF-DMA atlas now has CPU/GPU parity across four fields. **All 74
CTest groups pass** after additional space resolved the earlier ENOSPC block.
A fresh 9,000-field capture preserves the complete 23.5 GB GS stream and ten
images exactly; 7,207,199 stereo frames and 2,681,625 audio reads match the
independent core. ABBA worker timings average **11.82071 ms/field before** and
**11.83317 after**, with no meaningful change established. Live speed/audio are
not qualified by those headless measurements.

The new unpublished ISO-only candidate is
`build/deploy-ncaa11-constant-stq/public`, archived as
`build/ncaa11-launcher-constant-stq.tar.gz`. Manifest/gzip/archive bytes, the
161-byte preload, isolation/MIME headers and game-file 404 checks pass. The
second GS model still disagrees on other Q boundaries and cannot establish
console correctness. The **99% rendering gate remains open**: the two failing
exhibition samples stay at 98.81975% and 98.06780%. Live ISO loading and rendering have since been checked in the in-app browser. See `tests/fixtures/gs-constant-stq-requalification.json`.

## Current offensive-play evidence

The reset audit now reaches the second quarter over 16,200 NTSC fields, with
strict compiled EE execution and zero misses. All **12,972,959 stereo frames,
4,860,411 reads and 26,164 DMAs** match the pinned audio core, including an IOP
clock beyond 2^33. The original/private cards are unchanged and the final-field
save is retained. These are independent emulator comparisons, not live/hardware
audio qualification. Raw new trace/PCM was streamed rather than retained; the
transport first reproduced the accepted retained 9,000-field audit exactly.

A headless completed-GPU worker probe measures **11.81 ms/field** over 600 fields
after warm-up from that save. Live window/browser/audio performance remains open.
A reproducible second GS model passes its 13 upstream probes and 36 precision
anchors; it helps investigate the depth-dependent text discrepancy but does not
close the two below-99% exhibition samples. No production change was accepted
from that model. Current runtime remains format 18, with the **final-field-save**
ISO-only package recorded in the fidelity document. See the
[latest evidence and reproduction commands](ncaa-football-11-fidelity.md#longer-offensive-play-audio-and-a-second-gs-model).
HD logos, uniforms and 720p menu upscales remain preparatory work.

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

## Native replay readers and current candidate

Replay exposed another placement of the same six generated readers. Strict EE
stopped at `0x01A94610` because template lookup ended at the largest previously
observed placement. Configuration now declares an explicit EE RAM search range;
the preparer and recompiler validate and preserve it independently of placement
observations. Runtime instruction checks stay intact. The old range reproduces
the halt with the current runtime and generated functions.

A 120-field paused replay and 1,200-field play/pause, camera and photo-input route
now complete in strict mode. Four images per route and 1,056,000 stereo PCM frames
match interpreter-only controls exactly. The paused audio is near-silent; the
longer route contains audible PCM. These controls share the audio backend and
do not establish independent audio accuracy. The photo input reaches the save
confirmation, with the card unchanged; it does not claim a photo was saved.
Reloading its version 14 checkpoint preserves the first following image at field
87421 and the next 6,400 stereo PCM frames.

Seven paused-replay reference samples reach **99.047–99.818%**, including the
first sample's maximum channel error 255. Seven photo-confirmation samples reach
**99.860–99.999%**. All **35 saved-route samples** now exceed 99% within two RGB
levels, alongside four unchanged cold samples. These short views use native
initial VRAM and do not qualify moving replay, weather, complete matches or
console accuracy. Old cold/stadium images and 1,120,832 common PCM frames remain
exact. See `tests/fixtures/ncaa-reader-search.json` and `gs-replay-reference.json`.

All **64 CTest groups pass**. Matched fenced headless ABBA means are **8.975 before /
8.974 after ms per field**, showing no meaningful lookup-range performance change.
The current unpublished ISO-only candidate is
`build/deploy-ncaa11-reader-search/public`, archive
`build/ncaa11-launcher-reader-search.tar.gz`. Built snapshot, manifest/gzip,
exact archive-file-set and deployment checks pass, with 161 metadata preload bytes
and state version 14. CUA rechecked the Mac: it remains locked, so live window,
input and speaker qualification remain open. Local report:
`games/ncaa11/reader-search-audit.json`.

Audit caveat: the runtime currently returns CLI status 0 for a missing-code halt.
Validation must check the actual stop reason and field count. Correcting this
status behavior remains separate work.

A further clock audit finds **60 Hz** in emulated VBlank and desktop pacing,
versus **59.94 Hz** in browser pacing and the reference's interlaced NTSC default.
At 800 PCM frames per field, browser production is nominally 47,952 stereo frames/s
for a 48,000 Hz sink, before any frontend compensation. This is a timing inference,
not a measured device underrun. Reconcile all three clocks with fractional
scheduling and legacy-state/reference validation next. See
`tests/fixtures/ncaa-field-cadence-audit.json`. Audio PCM parity does not establish
original-speed pacing when both paths share the same clock.

## Mip and address correction evidence

CPU and WebGPU now implement mip LOD selection, filtering, automatic bases and
memory hazards. Triangle LOD retains normalized Q independently of S/Q edge
weights, and texture modulation retains interpolated 8.7 color/alpha precision.
The earlier ST/Q input precision and screenshot-label corrections remain active.
Mixed-depth batch eligibility and general scanline precision still need coverage.

All **63 CTest groups pass**. Mip tests cover 792 scenes on CPU, GPU and direct
GPU reads; 128 texture-function cases pass per backend. Six old-behavior controls
fail. Independent synthetic anchors use a documented valid SIMD lane because
the pinned software reference has a constant-LOD blue-channel lane defect.
See `tests/fixtures/gs-mipmap-reference.json` and `gs-texfunc-reference.json`.

Four fresh independent cold-boot samples reach **100%, 99.955%, 99.930%, 99.930%**.
Seven snapshot-initialized stadium samples now reach **99.682–99.878%**, with
reference mipmapping enabled. Twelve internal CPU/GPU samples reach **99.978%**
or better, but sparse exhibition differences reach 163. The common 1,120,832
stereo PCM frames remain exact and isolated cards stay unchanged. These results
do not qualify whole-game or console rendering/audio accuracy.

Sequential fenced headless ABBA means are **7.298 before / 8.822 after ms/field**.
Correct mip rendering adds about 20.9% to this diagnostic. Direct mip reads avoid
stale base-level decode reuse; per-level decoded caching remains a performance
opportunity. Window, audio-device and pacing validation are still required.

Native/Web builds, built HTML snapshot validation and deployment checks pass.
The address-stage unpublished candidate is `build/deploy-ncaa11-address/public`,
archived as `build/ncaa11-launcher-address.tar.gz`. It preloads only 161 bytes of
metadata and keeps state version 14. Interactive validation awaits the unlocked
Mac. Broader execution/scene and hardware audio qualification remain open before
HD production. Detailed local evidence: `games/ncaa11/mipmap-audit.json`.

### Independent stadium validation

The first nonzero-VRAM replay exposed an exporter defect hidden by the cold
trace's zero initialization. Internal UV/FOG use 32 bits and obsolete GIFReg uses
64 bits; the old freeze inserted 16 extra bytes. The corrected v8 freeze is
4,194,752 bytes, with VRAM at byte 364, verified against pinned source types.
A saved nonzero pixel and destination blending now verify all 12,288 synthetic
output pixels and reject both eight- and sixteen-byte padding controls. Corrected
cold replays preserve all four nominal reference images exactly. The optional
independent STQ test still passes all 24 scenes. See `gs-freeze-reference.json`
under `tests/fixtures/`.

Seven aligned stadium samples now provide independent renderer evidence at
**99.682–99.878%**, improved from **84.965–85.241%** after mip and modulation fixes.
A fresh direct export matches the initial state and all **15,320 transfers** plus
eight register/VSync pairs in the corrected trace. The ordinary native runner
preserves eight images and 6,400 PCM frames exactly. The initial VRAM comes from
native, so this does not independently qualify preceding game execution. The
reference's ordinary mipmapping stays enabled for acceptance. Earlier runs with
mipmapping disabled remain diagnostic only; padded-freeze results are invalidated.
See `tests/fixtures/gs-stadium-reference.json`. Broader scene coverage and residual
pixel errors remain priorities; modern art and 720p production remain downstream.

Two additional independent saved-route captures provide another fourteen aligned
samples: exhibition **99.083–99.145%**, older widescreen **99.711–99.739%**.
All **21 stadium samples** now pass the numeric threshold within two RGB levels,
with reference mipmapping enabled. Each added bridge preserves eight ordinary
native images and 6,400 stereo PCM frames exactly. The captures span only eight
fields per route; complete matches, more scenes and physical-console references
remain open. See `tests/fixtures/gs-additional-stadium-reference.json`.

The physical-address correction now removes all **498,432** prior discrepancies:
all **2,097,152** dense CPU addresses match actual PCSX2 methods. Zero row stride
is preserved, depth XOR follows full base addition, and conservative memory bounds
include reordered pages and VRAM wrap. Another **10,240** independent cases check
CPU reads, decoded/direct GPU texture reads and entire-VRAM upload results.
Both zero-stride and depth-XOR old-code controls fail on CPU and GPU. This is
component evidence, not whole-game/hardware accuracy. Constant-value uploads do
not qualify ordering. See `tests/fixtures/gs-address-audit.json`.

Fresh GS streams for the three stadium routes and cold boot are byte-exact
against the accepted reference inputs. All checked images and **1,120,832** stereo
PCM frames remain exact. The current full regression suite has **63 groups**.
Isolated fenced ABBA means are **8.783 before / 8.986 after ms per field**, about
2.3% more time after the correction; live speed/audio remains unqualified.

The address-stage candidate superseded the earlier mip package:
`build/deploy-ncaa11-address/public`, archive `build/ncaa11-launcher-address.tar.gz`.
Built snapshot, manifest/gzip, exact archive file-set and deployment checks pass.
Preload is 161 bytes of metadata, state format stays version 14. The Mac was
rechecked and remains locked, so interactive window/speaker checks remain open.
Detailed local evidence: `games/ncaa11/gs-address-correction.json`.

### Previous constant-color correction

CPU and WebGPU now preserve each constant triangle RGBA component exactly;
rounding the barycentric weights previously darkened constant and flat colors.
The current 512-scene regression passes on each backend, including constant RGB
with a varying alpha gradient. Current-test controls linked with the old raster
and shader fail. All 53 CTest groups pass after an initial low-space temporary-card
write failure and verified build-space recovery; the failure log is preserved.

A fresh independent replay uses the corrected cold-boot trace. Six readback-
dependent image uploads change; all non-image register/control traffic and other
event types match. The stable title comparison improves **94.219% → 98.357%**,
reducing failing pixels from 16,574 to 4,710 at tolerance two. It still fails 99%,
with maximum channel error 14. Intermediate presentation/field parity remains
unresolved. Current nominal field 300/600/900/1200 agreements are 100%, 54.561%,
50.313% and 98.357%. No neighbor substitution or image transform is used.

The three saved stadium routes pass strict EE and twelve internal comparisons
reach 99.639% or better; these do not prove independent/console accuracy, and
exhibition local errors still reach 182. Cold/stadium audio matches 1,120,832
stereo frames over the common intervals; isolated cards stay unchanged. A new
matching title checkpoint and per-draw/texture captures preserve the residual
sampling problem in `build/reference-title-after-color/`. Threaded headless
means are 7.185 before and 7.210 ms/field; live FPS remains unqualified while
the Mac is locked. Manifest: `tests/fixtures/gs-constant-color-reference.json`.

Native/Web builds and the built HTML snapshot validator pass. The current
ISO-only package is `build/deploy-ncaa11-constant-color/public`, archived as
`build/ncaa11-launcher-constant-color.tar.gz`; its manifest, compression/archive,
headers, MIME and 404 checks pass. It remains unpublished and unqualified
interactively. The following independent-reference setup describes the preceding
baseline; the correction above supersedes its constant-color failure and metrics.

An independent PCSX2 GS dump runner now builds and executes surfaceless from
pinned v2.8.2 source. All 176 GS/replay source files match the source archive;
the sole runner-host patch corrects its obsolete no-audio setting to `Backend=Null`.
The GS core is unchanged. Three synthetic 64×64 frames match all 12,288 RGB
pixels, and a no-op runner is rejected rather than accepting missing output.

A private serial cold-boot bridge records 70,195 GIF transfers, 1,162 VSyncs and
13 FIFO reads from NCAA, starting with entirely zero VRAM. Its four native images
and PCM remain exact against the ordinary runner; the isolated card is unchanged.
An initial replay exposes missing CRT metadata: HLE `SetGsCrt` records NTSC but
leaves `SMODE1` zero, making PCSX2 choose a computer-display mode. A separate
replay supplies NTSC CMOD from the three traced mode-2 calls, with the original
capture and mismatch results retained. No image rescale/crop/color correction is
used. The PNG decoder agrees byte-for-byte with macOS CoreGraphics on a game
capture. Four nominal samples agree at **100%, 51.974%, 47.923%, and 94.219%**
for fields 300/600/900/1200. Intermediate field/display parity remains unresolved;
the stable title screen still fails 99% with maximum channel error 14 even after
supplying NTSC metadata. Adjacent frames are diagnostic only, not substituted to
obtain a pass. Manifest: `tests/fixtures/gs-full-frame-reference.json`.

A strengthened private depth-fixture check additionally finds constant RGBA
128 becoming 127 at pixel (11,9), despite correct constant depth. That prior check reproduced the
interpolation defect corrected above. The former ordinary test only required
nonzero color and missed it; the strengthened current test now checks exact
constant channels. `build/constant-color-negative.json` records the failure.

A matching title checkpoint and draw capture preserve that remaining failure
under `build/reference-title-repro/`. This establishes a useful independent
full-frame diagnostic, not console accuracy, broad scene coverage, audio
accuracy or achievement of the target. Gameplay/reference capture work remains.

The native developer runner now accepts `ps2run "NCAA Football 11 (USA).iso"`
and loads the `SYSTEM.CNF` BOOT2 executable directly in memory. No extracted
ELF is required at launch. ISO directory extents/records and complete reads are
checked; ELF headers, program tables and segments are validated before guest
memory changes. The existing extracted-ELF launch remains available.
All 52 CTest groups pass, including 29 new boot/loading checks. Matched strict
EE cold boots (1,200 fields) and a stadium reload (120 fields) preserve all
eight sampled images and 948,032 stereo PCM frames exactly between ELF and ISO
launches. The isolated card is unchanged. Cold-boot PCM initially varied with
the host clock; the accepted comparison fixes `time()` to Unix 1700000000 using
a private test interposer, verified separately. Normal runtime clocks are unchanged.
Private report: `games/ncaa11/disc-boot-comparison.json`. These are launch parity
checks, not independent rendering, device-audio or live-speed qualification.
Standalone desktop packaging and a native file picker remain open. The rebuilt
Web candidate is `build/deploy-ncaa11-disc-boot/public`, archived as
`build/ncaa11-launcher-disc-boot.tar.gz`. Its 161-byte preload, manifest, gzip,
archive and static HTTP checks pass; it remains unpublished and unqualified
interactively.

The earlier downloaded PCSX2 app bundle has no standalone GSRunner.
Official Qt 6.11.1 offscreen/minimal plugins now load far enough to expose a
build-feature incompatibility: they require a platform OpenGL virtual method
absent from the app's OpenGL-disabled QtGui. Those prebuilt-plugin help probes aborted before
emulation. The compatible source-built plugin and standalone runner above now
supersede that failed setup attempt. The original app bundle was preserved.

Native render/VU queue posts now notify the condition variable used by timed
macOS consumers. Previously they notified only the atomic/futex path, leaving
render and VU workers to their 4/50 ms polling timeouts. The new regression
fails on that old behavior; all 51 CTest groups pass with the correction.
Four isolated, GPU-complete threaded trials average 22.984 ms/field before
and 7.176 after over 600 measured fields each. These exclude presentation and
device audio and do not establish live FPS. Default worker settings are unchanged.
The full 54,905,162-byte threaded checkpoint and 96,000 stereo PCM frames are
identical before/after. A version-14 threaded reload also matches continuous
execution exactly, including its resumed audio. The normal runner retains its
four render captures, PCM and complete checkpoint. Native/Web builds and the
built snapshot validator pass. All 14 files in the Web package are byte-identical,
so the existing ISO-only candidate is retained. The Mac remains locked; an
unlock request is pending for live player/audio verification.

The six generated asset-reader functions now use a shared relocatable template.
A scan of 103 local snapshots finds the same 5,636 code bytes at three heap
placements. All three saved stadium routes pass with EE interpretation disabled;
matched runs preserve 12 images, 288,000 stereo PCM frames and all state except
dispatch bookkeeping and its CRC. Strict 1,800-field exhibition and widescreen
runs, cold boot, reload and five additional saved routes also pass. Disabling
templates restores the exhibition missing-code failure. This expands observed
native EE coverage without establishing whole-game or VU/IOP coverage.

All 50 CTest groups, native/Web builds and the built snapshot validator pass.
The earlier ISO-only candidate was `build/deploy-ncaa11-reader-templates/public`.
Matched headless trials average 9.455 ms/field after and 9.505 before, excluding
audio playback and presentation; the small difference does not establish a
speedup. The expanded 12-field renderer diagnostic has minimum CPU/GPU agreement
of 99.057%. Independent full-frame/console accuracy and live speed/audio remain
open. The Mac remains locked. A low-space checkpoint write failure was retained
as a failed probe; its retry passes after verified compression of build backups
and removal of redundant RAM dumps. User game inputs and saves were preserved.

ADSR now preserves fractional Q15 clock progress across live rate changes,
resets release timing on every key-off, and stops a silent sustain voice.
Independent emulator trajectories cover all attack/sustain rates, scheduled
register changes and long slow attacks: 12,304 PCM/ENVX cases on both cores,
plus 28 snapshot/export checks. A real version-13 synthetic save retains its
next 64 stereo frames after migration. New version-14 saves preserve the exact
clock; older saves remain readable. All 48 CTest groups pass (the browser
fixture-count assertion was updated and its group rerun). Native/Web builds,
the built snapshot validator, strict EE cold boot and snapshot reload pass.
Matched stadium and cold-boot PCM remain identical, with unchanged isolated
card and stadium captures. This does not qualify hardware PCM or live playback.

Signed texture coordinates now convert through 16.16 integers before nearest
sampling or the bilinear half-texel bias. Both renderers pass 41,488 sample
comparisons and two framebuffer-feedback checks per backend against independent
SIMD observations. The GPU hazard tracker flushes conservatively when conversion
or bias wraps. All 47 CTest groups and the rebuilt Web snapshot validator pass.

Five observed runtime-generated EE asset-reader entries now compile ahead of
time. A bounded code capture excludes adjacent mutable data while retaining
all code-window integrity checks. Strict EE runs pass cold boot (1,200 fields),
stadium play (1,800 fields) and snapshot reload (120 fields). A matched 120-field
run preserves four render captures and 96,000 stereo PCM frames exactly; state
differs only in module-dispatch bookkeeping. This establishes native EE coverage
for those routes; other modes and VU/IOP fallback remain separate gates. The
updated ISO-only candidate is `build/deploy-ncaa11-coordinates-readers/public`.
It passes static packaging checks but remains unpublished and needs interactive
qualification. Current evidence is recorded in the fidelity baseline.

Fog blending now keeps weights summing to 256 and retains seven fractional
bits of interpolated F. The former code darkened equal source/fog colors by
one and discarded fractional gradients. Each renderer passes 55,296 independent
SIMD comparisons across point/line/triangle and textured/untextured cases,
including preserved alpha. All 43 CTest groups pass; native/Web builds and the
built snapshot validator pass. Canonical stadium samples agree internally at
99.320% or better, with unchanged PCM and card. Independent full-frame and
console qualification remain open.

Both renderers also quantize bilinear texture weights to four fractional bits
and truncate after each interpolation stage. The previous floating filter
shared an error that internal CPU/GPU agreement could not reveal. All 46,080
samples on each of the CPU, decoded-GPU and direct-GPU paths match independently
executed PCSX2 SIMD observations. All 41 CTest groups pass. The four stadium
fields now agree internally at 99.184% or better; the matched audio and isolated
card remain unchanged. This component reference does not establish a complete
independent frame corpus or 99% console accuracy. Two isolated headless trials
per build average 9.525 ms/field before and 9.545 after; this small difference
does not establish a speed change or close the interactive performance gate.

Desktop input parity now includes both keyboard sticks, L3/R3, numpad right
stick controls, focus release and refresh after reset/state load. A dedicated
test uses an SDL virtual controller and actual SIO2 replies, including analog
trigger pressure, two ports and CLI script handoff after snapshot rebasing.
All 38 CTest groups pass and the native SDL player builds. Physical controllers
and the interactive desktop remain unverified; the Mac is still locked.
Window diagnostics now report emulated field rates, logical/drawable sizes and
audio queue errors/dropped frames. These counters do not prove gap-free playback.
The independent GS runner setup and its dependency/storage limitation are
recorded in the fidelity notes; no independent rendering percentage is claimed.

Shared per-core noise and PMON pitch modulation now work, including muted
modulators, chained/high-numbered voices and continued ADPCM address progression.
The 2,820-case suite agrees with 448 independent short emulator trajectories
and 64 long noise trajectories (131,072 samples each); these are proxy results,
not console captures. Version 13 snapshots preserve 208 bytes of LFSR/OutX
history. Older states clear unavailable history. Native and optimized Web
builds and the built snapshot validator pass. Matched 300-field game runs have
identical PCM and five render captures; a version-13 reload advances 120 more
fields, and a fresh 1,200-field boot retains the prior title/PCM exactly. The
observed game fixture has PMON/NON cleared, so it does not qualify audible game
use of these features. The isolated memory card remains unchanged.

Exponential SPU2 attenuation now floors signed fixed-point products instead of
truncating them toward zero. A scheduled regression fails on the prior code
with ENVX stuck at 4,095. The corrected runtime passes 28 release-PCM, decay and
volume-sweep cases across both cores, alongside the existing 12 mixing cases.
All 36 CTest groups pass; native and optimized Web builds succeed. The matched
300-field stadium test keeps its exact PCM and four render captures, so it does
not expose this envelope defect. Four-tap Gaussian interpolation now replaces
linear interpolation, with hardware ROM coefficients and block/loop history.
Eighteen new scheduled cases cover pitch/phase, key-on, both cores and snapshot
history. Version-9 snapshots retain that history; versions 2–8 remain loadable
with a possible brief audio transient near a block boundary. The matched
300-field replay changes PCM without clipping and retains all four render
captures byte-for-byte; the version-9 checkpoint resumes for another 120 fields.
Reverb is now implemented; further hardware timing/routing qualification remains open. Gaussian private
evidence is `audio-gaussian-field-comparison.json` and the
`audio-gaussian-after` / `audio-gaussian-reload` probe reports. Private evidence is
`audio-envelope-field-comparison.json` and the `audio-envelope-before/after`
probe reports.

SPU2 dry routing now honors per-voice channel masks and MMIX voice/input gates.
Core 0 feeds core 1 through AVOL, external gates and master gain; voice buses
saturate before later mixing/gain. Wet voice capture rings carry the selected
bus even with effects disabled. Fifty-eight new cases cover routing, DMA gain,
capture and snapshot restoration; the prior runtime fails channel isolation.
The stadium replay changes by at most three PCM units without clipping and
retains all four render captures; cold boot reaches the title screen at field
1,200. Its new checkpoint resumes for 120 fields with nonzero music and no
clipping. Cards are unchanged. Private evidence is
`audio-routing-field-comparison.json` and the `audio-routing-after` /
`audio-routing-coldboot` probes. Wet MMIX and reverb are now implemented;
independent hardware qualification remains open.

Master volume sweeps now advance per sample, voice sweeps continue without
key-on, and negative sweep phase/current-volume readback are implemented.
Ninety-six scheduled cases pass, including PCM, clock phase after a rate change,
read-only current-volume registers and old/new snapshots. Eighteen reference
trajectories were executed through independent PS2 emulator sweep methods and
match the pinned PCM checksums; this is proxy evidence rather than console
capture. Version 10 stores master gain and clocks; old voice counters migrate.
Old master sweep history was never saved and resumes from the old renderer's
full gain. The real version-9 stadium state advances to version 10 and resumes
another 120 fields. Its fixed-gain PCM and four render captures stay identical.
Evidence: `audio-master-sweep-field-comparison.json`,
`audio-master-sweep-before/after`, `audio-master-sweep-reload` and
`build/reference-sweep-conformance.json`. Independent hardware qualification of reverb/ADPCM timing remains open.

ADPCM playback now uses a word-fed FIFO instead of decoding two entire blocks
ahead. Short non-repeating samples no longer get silenced during that prefetch.
Loop/end timing, Gaussian startup, NAX and cross-core read IRQs follow the tested
independent reference model. Stopped voices continue address processing. The
1,526-case suite pins PCM and NAX/ENDX/LSA observations from 760 independently
executed reference trajectories. This is emulator proxy evidence, not console
capture. Version 11 preserves the FIFO; actual pre-FIFO version-8/10 component
fixtures retain their next 64 stereo samples through migration. Other older
states reconstruct their saved audible window and a word-aligned fetch position.
The matched 300-field stadium replay changes PCM without clipping and keeps
four identical render captures; the version-11 checkpoint resumes 120 fields.
Fresh boot reaches the same title image with nonzero audio and no clipping;
the isolated card is unchanged. A single sequential headless pair measures
9.50 ms/field after versus 9.27 before, without audio playback or a surface.
This does not close interactive speed. Evidence: `audio-fifo-field-comparison.json`,
`audio-fifo-before/after`, `audio-fifo-reload`, `audio-fifo-coldboot` and
`native-headless-fifo-timing.json`. Hardware qualification of remaining effect/decoder latency and bus behavior is open.

Reverb and wet MMIX routes are now implemented, with ten readable/writable
coefficients, 39-tap input/output FIRs, alternating half-rate processing,
circular effect RAM, signed return gain and effect IRQs. The 2,258-case suite
compares PCM and effect RAM against independently executed reference methods,
including enable transitions and snapshots. All 36 CTest groups pass. Version
12 stores effect state; older snapshots cannot recover coefficients/history
that the earlier runtime discarded. The version-11 stadium checkpoint resumes,
creates version 12 and reloads for 120 fields. Matched audio and four render
captures are unchanged. Cold boot reaches the same title with nonzero audio
and no clipping; its observed effect coefficients/output gain are zero, so it
does not establish audible effect fidelity. A single headless timing pair is
9.50 ms/field after versus 9.44 before, without presentation or audio playback.
The Mac remains locked on recheck. Evidence:
`audio-reverb-field-comparison.json`, `audio-reverb-before/after`,
`audio-reverb-reload`, `audio-reverb-coldboot`,
`native-headless-reverb-timing.json` and
`tests/fixtures/spu2-reverb-reference.json`. Hardware accuracy remains unproven.

The current local native executable now includes the existing SDL frontend,
using a project-local official SDL2 2.32.10 framework. It opens a 48 kHz stereo
device and presents through WebGPU. New `PS2_WINDOW_STATS` diagnostics expose
emulated-field counts, interval duration, presented frames and audio queue. The
bounded 1,800-field window run completes but measures only about 41.98 fields/s
after warm-up with ten sampled empty queues. The desktop is locked, preventing
visual verification; speed is not passing and must be retested unlocked before
attributing the slowdown. Private evidence: `native-window-fidelity-audit.json`
and `build/native-window-fidelity.log`. A separate headless trial measures
9.37 ms/field across 600 stadium fields, about 106.7 fields/s, without window
presentation or audio playback. Its separate per-pass GPU trace points mainly
to raster work. This narrows the investigation but does not validate interactive
speed; evidence is `native-headless-fidelity-timing.json`.

Four fresh CPU/GPU stadium comparisons retain 2,342 / 2,312 / 2,394 / 2,314
pixels above RGB tolerance two, out of 286,720 each. The worst sample agrees at
99.165%, but this is an internal diagnostic, not proof of 99% console accuracy.
Independent reference coverage remains missing. The updated Web release candidate
under `build/deploy-ncaa11-envelope` passes static headers/asset checks; interactive
browser validation of this candidate remains open. The prior verified release
package is retained.

## HD asset plan and initial inventory

The [HD plan](ncaa-football-11-hd-plan.md) follows the requested direction:
upscale the original images/textures and update school logos, uniforms and
conference logos. The visual baseline is proposed as 2026; conference membership
versus logos-only is a separate pending preference.

A read-only fingerprint/index pass covers all 81 disc files, 60 TERF containers,
30,044 directory slots and 28,627 nonempty records, with no indexing errors.
Signature probes find 3,932 uncompressed MMAP records, 155 DMF records, 18 FNTS
records and 148 database records. These are not counts of decoded textures,
unique models or schools. Compression methods 1 and 5 account for 431 and 6,808
records; their decoders, nested assets and school/conference/slot mappings remain
open. Three QKL files yield 74 source-file references; preload aliases remain
unresolved. HSH1 metadata in `UIS_CRSC.DAT` is bounded and retained in the index.

The reproducible audit script writes the full per-record tracker locally to
`build/hd-audit-ncaa11/assets.csv` and preserves annotations for matching source
identity/hash pairs. [Tracked container/work/source registries](hd/README.md)
record the coverage limits and next tasks. Native image payloads are not added
to the source repository. No HD asset replacements or renderer changes have
been implemented in that planning pass. All 29 CTest groups passed then, including the
new bounded-index/annotation regression; these do not establish HD rendering.
Offline-mode fixtures remain regression coverage; fidelity is the current priority.

## ISO-only deployment preparation

The NCAA Web build no longer preloads the game's executable. It ships 161 bytes
of boot/fingerprint metadata instead of the previous 5.5 MB ELF preload. On Play,
the launcher finds the root boot executable in the selected ISO, reads it in
bounded 256 KB chunks, verifies the build's SHA-256, and stages it in the browser
filesystem. Wrong-game discs, missing executables, modified executables and
unsupported revisions are rejected before emulation starts. A failed attempt
keeps the picker available; selecting a valid disc clears the previous error.
Snapshot game checks use the metadata CRC before the executable is staged.

The public launcher opens directly to Choose ISO and hides server-disc and
remote-invite controls. It requires no BIOS, extracted ELF, supplied card,
compiler, account or write API. An explicit `?disc=disc.iso` retains hosted-disc
development support. Early file selection remains intact during runtime startup.

`scripts/package_web.py` copies an explicit asset allowlist into `public/` and
refuses preload data beyond the expected metadata. Private saves, snapshots,
ISOs, extracted executables and compiler intermediates are excluded. The release
includes an asset checksum manifest, precompressed runtime files, hosting headers,
a Nginx template, license and a local preview server. HTTPS and isolation headers
are required on a public host; the uncompressed Wasm is 33,481,618 bytes, so host
asset-size limits matter. `scripts/check_web_deployment.py` checks the deployed
headers, MIME types, small preload and real 404s for absent game/backend routes.
See [deployment instructions](deployment.md).

Actual Chrome testing serves only the packaged public folder on a fresh origin,
with neither server ISO nor bundled ELF. Wrong-game rejection, altered-ELF hash
rejection, recovery/reselection and cold boot pass. The game reaches field 2504
using 166 local reads of at most 262,144 bytes. Seven player-asset requests,
no disc/executable requests, no uploads, no browser exceptions and no halt are
recorded. The reconstructed ELF matches the compiler input SHA-256 exactly.
Private evidence is `iso-only-release-audit.json` and `iso-only-release-boot.png`.
A first harness incorrectly assumed an unformatted card already had a disk file;
the corrected harness allows the native new-card state and passes a fresh run.

A new visitor selects a favorite team and uses the game's normal Format prompt;
no memory-card upload is needed. Format and the first settings save become durable
through normal IndexedDB storage. The game's own Visual Settings already show
Widescreen (16:9 TV) on this fresh, unseeded card, alongside the player's default
16:9 presentation. This establishes the native widescreen default for new users
without distributing the earlier audit card. A fresh page reload restores the
exact first-save card SHA-256
`ec66e43004bf275f1541d62a185a17ff3ca1883f4c5362ebc0f61219fa886cc5`
from IndexedDB, with no card import or startup snapshot. Reselecting only the
ISO boots to the LSU main menu without another favorite-team or format prompt;
the card remains byte-identical. Evidence is `iso-only-cold-save-audit.json` and
`iso-only-cold-save-main.png`. All 28 CTest groups and the built/minified snapshot
regression pass. Full offline mode coverage and
sustained speed/audio gates remain open; packaging does not close those gates.

## Rendering, sound and speed audit

The software renderer keeps perspective texture ratios in double precision and
uses unnormalized triangle edge weights, avoiding a winding-dependent texel
selection error at exact boundaries. The GPU shader now also cancels the common
area factor before perspective division. Twelve independent rational-coordinate
checks cover both windings, subpixel offsets and positions below/at/above the
boundary on each renderer. Both old implementations fail their respective
boundary case; both corrected renderers pass. All 32 exploratory textured
triangle comparisons (perspective/fixed coordinates, filtering, fog, subpixel
positions and winding) also agree within a per-channel tolerance of two.

A subsequent isolated replay identifies most of the apparent stadium GPU
mismatch as a second software-reference error. Interpolating constant integer
depth using separately rounded float weights can produce a value just below the
original depth. Truncation then rejects coplanar grass-overlay pixels that should
pass a greater-or-equal depth test. Interpolating depth differences preserves a
constant depth exactly. Thirty-two independent synthetic cases cover depths 1,
8, 0xFFFFFF and 0xFFFFFFFF, both depth comparisons, subpixel shifts and windings;
the old renderer fails and the corrected renderer passes.

The same four live stadium fields now compare as follows (286,720 pixels each,
RGB difference greater than two counted). Input snapshot, card and rendered
field numbers match; these are accuracy comparisons, not speed measurements.

| Sample | Before depth correction | After depth correction |
| --- | ---: | ---: |
| 1 | 17,410 | 2,342 |
| 2 | 16,902 | 2,312 |
| 3 | 19,512 | 2,394 |
| 4 | 15,738 | 2,314 |

The GPU perspective change alone barely changes those stadium counts. Replaying
21 captured grass/overlay primitives independently from identical VRAM and CLUT
inputs isolates the depth issue; the corrected references agree within tolerance.
Private evidence is `render-grass-depth-corrected/report.json` under `probes`,
`render-gpu-raw-edges/report.json`, and local `grass-replay*.log` diagnostics.
Temporary game-specific capture instrumentation is removed. Remaining renderer
differences and console accuracy still need investigation; matching references
alone does not establish hardware accuracy, mipmapping or minification fidelity.

The SPU2 master-volume multiply now uses a 64-bit intermediate. Previously,
several loud ADPCM voices could overflow before saturation and invert the PCM:
one regression emits -16,403 instead of +32,767 in the left channel. Twelve
scheduled stereo cases now pass across quiet/loud mixes, positive/negative
samples and signed master gains. This fixes a concrete distortion bug; linear
voice interpolation and missing reverb still limit sound fidelity. A paired
300-field real-game run produces identical 48 kHz stereo PCM before and after
(240,000 frames, no clipped samples), so this fixture does not trigger the
synthetic overflow bug. It does not explain the browser starvation events.
Private evidence is `audio-mix-field-comparison.json` and the paired native
probe reports; both finish their requested interval without card changes.

Settings now include 80, 120 and 160 ms sound-buffer choices. The default stays
80 ms. Larger choices also raise the low-buffer catch-up threshold, allowing
more headroom while adding sound delay. Prelaunch changes retain the selected
ISO; a live change asks before reload and cancellation restores the old choice.
Actual browser checks pass for these behaviors and the settings panel stays
within all four previously tested viewport sizes. The original native-widescreen
card and quick slot retain their exact hashes. Private evidence is
`audio-settings-audit.json` and `audio-settings-*.png`.

Two sequential, same-build 120-second browser runs use the same frozen CPU
exhibition, matching card, 4:3/native resolution and forcibly neutral input.
The first nine samples are excluded, leaving approximately 110 seconds:

| Sound buffer | Emulated fields/sec | Audio starvation transitions | Intervals below 55 fields/sec | Median queued audio |
| --- | ---: | ---: | ---: | ---: |
| 80 ms | 58.00 | 54 | 24 | 72.0 ms |
| 120 ms | 58.66 | 37 | 11 | 110.7 ms |

Both runs have no browser exceptions, emulation halts or card writes. These
single-machine sequential measurements support offering extra buffering, but
neither establishes steady native speed or gap-free sound. Earlier neutral
runs also favored 120 ms, with substantial run-to-run variation; one trial with
a held gameplay key is excluded. Starvation transitions count gaps, not their
total duration. Private reports are `render-audio-perf-release80.json` and
`render-audio-perf-release120.json`; the probe now records the actual runtime
buffer target and offers `--neutral-input` to prevent accidental gameplay input.

A subsequent 120-second browser run of the updated shader uses the same frozen
fixture and neutral-input method at 80 ms buffering. After warm-up it averages
59.41 fields/sec (minimum sampled interval 46.72), with 16 starvation transitions,
no exceptions/halts and no card writes. This is a release smoke check, not a
controlled demonstration that the shader improves speed: earlier runs vary
substantially. Sustained native speed and gap-free sound remain unproven. Private
evidence is `grass-rendering-web-neutral80.json`. The ready widescreen launcher,
original card and original quick slot are restored and hash-verified.

Native and optimized Web builds succeed. All 27 CTest groups pass, including
CPU/GPU perspective, constant-depth, SPU2 mix and existing GPU scene tests. The
built/minified HTML snapshot regression also passes. Remaining priorities are
the smaller stadium renderer differences, sustained speed and audio gaps, sound
fidelity, and the offline-mode/control/save gates recorded below.

## Launcher and settings audit

The launcher now offers a local ISO picker and drag/drop alongside automatic
hosted-disc detection. A missing server disc no longer leaves an unresolved
runtime dependency. Metadata checks cover ISO9660 structure, declared volume
size, bounded directory/config reads and the PS2 boot entry matching this build.
ZIP/CHD and other compressed formats, wrong-game discs and truncated metadata
are rejected before Play. These checks do not fingerprint every disc asset.

Local disc data uses the existing 256 KB cache reads through `File.slice`;
the whole ISO is never copied into Wasm memory. Local selection also disables
uploading discovered VU programs/entry points. Hosted reads require valid HTTP
Range responses and exact byte counts, with oversized/short responses rejected.
Browser reloads require selecting local files again; the launcher explains this.

Settings have labeled Display, Controls, Quick saves, Memory card and Diagnostics
groups, focus indicators, a close button and Escape handling. Prelaunch display
changes retain the chosen ISO; live changes ask before reloading and restore
the selector when canceled. Imports/exports wait for runtime initialization.
Startup failure shows a reload action and cannot be cleared by choosing a new
disc. Open settings reposition after resize; dropping a file outside the picker
cannot navigate away from the player. Widescreen still uses the game's own
Visual Settings in addition to the player's screen format.

All 23 CTest groups pass, including GPU tests, with a new launcher regression
covering bounded reads, boot matching, failure/cancel/race handling and display
settings. The updated abort case additionally checks that another ISO cannot
revive an aborted engine. Actual browser cold boot from a local ISO works while
the hosted ISO URL is missing, with no server-disc GET or discovered-code upload.
The release browser audit makes 142 local reads of at most 262,144 bytes,
including an offset of 2,200,961,024, and reaches field 2407 without a halt.
Selecting an ISO before runtime initialization is preserved. Malformed drops,
wrong-game selection, canceled live reload, missing-disc recovery, aborted-engine
reselection and Escape closing all pass. Layouts fit 1280×720, 390×844,
844×390 and 568×320; an open panel also stays on-screen after resizing to
568×320. The original card and quick-save hashes remain unchanged. Private
evidence is `launcher-audit.json` and `launcher-*.png`; the browser is left at
the ready launcher with the hosted NCAA disc selected. The built/minified
snapshot-handler regression also passes against this release artifact.
This launcher validation does not establish full offline-mode coverage.

## Working evidence

Verified on November 14–15, 2026, with Apple Clang 21 and the local USA disc
`SLUS_219.32`. Native GPU tests use the Apple M1 adapter. The isolated browser
tests use Chrome 157.0.8103.52 with Emscripten 6.0.11.

Quick saves since version 8 pair machine state with the captured
memory card and host display shape. File checksums and the executable fingerprint
are checked before restoration. The browser keeps a separate recovery card
before a confirmed rollback; invalid imports preserve the existing quick-save
slot. Versions 2–7 still load with the current card and display shape.
The native game resumes the older widescreen checkpoint, creates a paired
snapshot, and restores that snapshot over a separate test card successfully.
The 22-group synthetic suite reports 20 passes and two GPU skips in the sandbox,
including rollback cancellation, failed recovery writes, staged card commit
failure and startup snapshot validation. Live browser validation also passes:
the older widescreen snapshot starts, a new 54,899,882-byte paired snapshot
rewinds from field 37119 to 36967 and continues, and a damaged import leaves its
slot digest and timestamp unchanged. A native-created version-8 snapshot restores
the widescreen card over a separate test card after confirmation; the prior
card's recovery copy matches SHA-256 `62b8cd32…a34015`, the restored card matches
`e4a84503…b1454`, and its IndexedDB revision is durable. The user's original
version-7 quick-save digest `862670d0…540457` remains unchanged; QA uses a
separate slot. Evidence: private `state-v8-browser-roundtrip.json` and PNGs.
These checks do not establish full mode coverage or sustained gameplay speed.

This live check exposed a build-only validator failure: HTML minification emitted
literal NULs for escaped zero bytes in snapshot tags, and the browser replaced
those with U+FFFD. Numeric padding checks fix the built page. The optional
`test_web_state.mjs --built-html` regression applies HTML NUL normalization;
it fails the previous artifact and passes the rebuilt page for versions 7 and 8.
A fresh browser reload reads the restored `e4a84503…b1454` card from IndexedDB
without import, starts the native-created snapshot, and advances through field
37925 without a halt or JavaScript exception. The 15-second paused-menu sample
has no worklet starvation; it is not a live-stadium speed/audio result.
The corrected native-widescreen scene also passes the final layout audit at
1280×720, 390×844, 844×390 and 568×320, with no offscreen touch controls or menu.
Evidence: `state-v8-browser-cold-reload.{json,png}` and
`wide-final-layout-audit.json` in the private game directory.

- Native boot reaches the favorite-team setup and the offline main menu.
- The game formats a new memory card successfully and creates a profile. Card
  persistence failure/retry is also covered by a synthetic test.
- Play Now reaches team selection, loads LSU's stadium against Tulane, proceeds
  through the coin toss and kickoff, and reaches defensive play selection with
  the game clock running. A full human-controlled exhibition has not yet been
  verified.
- A separate Arkansas–LSU exhibition uses one-minute quarters selected through
  My NCAA settings. With the controller centered for CPU-versus-CPU play, the
  rendered game completes all four quarters, reaches the end-game menu and
  loads final statistics and the quarter-by-quarter box score: Arkansas wins
  7–0, then exits cleanly to the main menu. This verifies match flow, not
  complete human controls.
- The rebuilt browser player also completes a four-quarter CPU-versus-CPU
  Arkansas–LSU exhibition, ending 7–3, loading final statistics and the
  quarter-by-quarter box score, then exiting normally to the main menu. Its
  1,351-second observer records fields 19320–87641 with no JavaScript exceptions
  or emulation halt; heap growth stabilizes at 307 MB. Fifteen sampled audio
  queues are empty, including startup, so sustained audio remains open.
- Dynasty reaches the preseason and in-season hubs. The game writes a 2,163 KB
  `Dyn1` save, and a fresh process boots and reports “Load successful” for it.
  The loaded save returns to the Dynasty hub. Simulation completes LSU's
  regular season at 7–5 (4–4 conference), updates scores and standings, and
  returns control at championship week. Advancing that week issues a Gator Bowl
  invitation against Penn State. The all-bowls simulation completes, reports
  season record notifications, and records LSU's 21–35 bowl loss and 7–6 final
  record. Advancing reaches the offseason hub at 2010 Week 23, with an
  Off-Season Schedule entry and the national championship report. Offseason
  activities are exercised below; the next-season calendar reaches the 2011
  Preview hub after advancing the new preseason. Saving the rollover to Dyn1
  on a separate card, cold-booting the game and loading that file returns to
  the 2011 Preview hub successfully.
- Offseason school budgets accept an edited 34% recruiting / 35% training /
  31% discipline split. Graduating players are listed, Recruiting Central
  loads pipeline states and prospects, and a one-hour pitch marks Pat
  McDougal as targeted while reducing the weekly budget from 175 to 174 hours.
  Simulating all five weeks reaches Signing Day. Finalizing recruiting loads
  Position Changes, where Tommy Weber can be moved from QB (80 overall) to HB
  (52 overall); he appears in LSU's HB roster afterward. Scouting and detailed
  signing outcomes still need verification.
- Dynasty's spring game loads Gold versus Purple LSU squads, runs a play,
  records a tackle and reaches the next defensive play selection (4:52, second
  and 15). Exiting and finishing scrimmaging reaches Training Results, spring
  MVP selection and roster cuts. Ratings improve (for example LG #74 gains
  six points); two backup cuts reduce LSU's roster from 72 to 70.
  The cut calculation completes both uninterrupted and after restoring its
  loading checkpoint. QB #12 can be promoted above QB #9, and the order remains
  changed after leaving and reopening the depth chart.
- Family Play loads its simplified-control guide, kicks off, runs plays and
  advances from first down to second down. Manual replay opens, playback and
  camera movement work, and L3 captures a photo that the game saves successfully
  as a 104 KB file on a separate test card. A fresh process loads `PHOTO1` from
  that card and displays the captured image correctly in Photo Album.
  A subsequent native continuation on isolated `family-completion.ps2` completes
  all four three-minute quarters: Arkansas wins 13–7, with quarter scores
  0/0/7/6 versus LSU's 0/7/0/0. It exercises Family play calling, punts,
  possession changes, halftime, touchdowns, a blocked Arkansas extra point and
  kickoff returns. Final game stats show LSU with nine first downs, 165 total
  yards and 11/12 passing for 150 yards and one touchdown. The end menu, final
  stats, scoring summary, user stats and confirmed main-menu exit all work.
  Prof1 receives six Campus Challenge points for 80% pass completion with at
  least five attempts. Saving writes Prof1; a snapshot-free boot explicitly
  loads it, replaces the default slot and retains its A+ passing/overall C
  report card. Pennant Collection shows 161 credits and zero pennants.
  The saved card SHA-256 is
  `d40f617de7acfc30e0cb2d1102cf05ff0f28520ec77bff07227424db67b64b47`;
  read-only FAT inspection finds only the new Prof1 file and its icons, with
  no prior files changed or removed. Private `family-completion-audit.json`
  links the probe chain, frame intervals, runner/card hashes and limitations.
  Timed Cross/Circle/Square inputs are retained, but specific successful manual
  catching/tackling/spin/dive outcomes remain open: User Stats identifies
  Prof1 as LSU and records zero user catches in eight chances and zero user
  tackles in fifteen chances. This is native match-flow and profile-persistence
  evidence, not a full browser Family match or proof of every simplified move.
- Road to Glory creates the default quarterback and reaches the August calendar
  with Summer Camp available. The quarterback camp lists 40 Yard Dash, Pocket
  Presence, Pass Skeleton, Passing Distance and Option Attack. The sprint
  records a 6.39-second run after waiting for its “Go” signal; subsequent input
  progresses into Pocket Presence. That timed drill registers correct receiver
  (+25), wrong receiver (−10) and sack (−25) events, ends at zero time, returns
  to the camp list with the first two drills marked complete, and opens Pass
  Skeleton's instructions. Pass Skeleton subsequently completes all ten reps,
  finishes with 925 points, returns to camp with the first three drills marked
  complete and four total camp points earned, and opens Passing Distance. That
  drill accepts sprint/throw input, records scratches for crossing the foul
  line and distance/accuracy points for legal throws, then returns to camp
  with four drills complete and six total points earned. Option Attack
  subsequently completes all ten reps: rushing yards, a well-timed pitch,
  touchdowns and fumbles update scores. All five camp entries are marked
  complete, Finish returns to the August calendar, and a future-date
  simulation confirmation opens. The mandatory Add Ratings event accepts all
  six points: Speed and Awareness rise from 52 to 62, the remaining balance
  reaches zero and the tendency changes to Scrambler. Confirming the changes
  and choosing Vanderbilt's scholarship reaches the Year 1 Starter dorm hub.
  The game saves a 2,163 KB `Glory1` file successfully. A fresh process with no
  runtime snapshot boots from that card, lists and loads `Glory1`, returns to
  the Vanderbilt dorm and opens the August calendar.
  A browser run then selects the Conferences and Teams major and saves the
  changed `Glory1` normally. Its card SHA-256 changes from `8a2d3e2b…ff7e6c2`
  to `1576e583…963263`. A fresh browser page with no snapshot, card import or
  forced flush loads exactly that new hash from IndexedDB, boots the game and
  reloads the career into the August calendar without exceptions or a halt.
  The 52-second cold-load probe advances from field 56 to 3171. Further major,
  study/practice events, played college games and season transitions remain open.
  Standalone Option Attack separately completes ten reps at −90, returns to
  Game Modes and restarts at ten reps/zero; this is distinct from camp.
- The browser-exported college card cold-loads natively into Vanderbilt's
  August calendar. August 23 Practice loads the career's QB #1, accepts a
  snap and R1 receiver-button input on Ace–Curl Flats against 4-3–Crash Gold,
  records four yards/seven practice points and resets for another rep.
  Confirmed Quit marks practice complete and the normal changed-file save
  updates the card from `1576e583…963263` to `3c1ea620…bf957`.
  The evening menu lists Study, Meet with Tutor, Position Drills and Social
  Activity. Study displays a conference flash card and answer; dismissing it
  advances to August 24. Classes advances to practice selection. Normal
  calendar simulation reaches August 28 and the Northwestern game event;
  Prof1 remains assigned to Vanderbilt with Family Play off. The stadium,
  coin toss and role-simulation screen load. Returning on field offers the
  coach's Inside Draw; a manual snap gains three yards. A later, correctly
  timed snap/R1 input records WR #81's dropped pass. The passing-assist settings
  were not captured for these career runs, so they do not establish unassisted
  passing. Two further quarterback
  possession windows and normal off-field simulation reach the first
  quarter's 1:14 mark, Northwestern leading 7–0, ready for Vanderbilt's next
  possession. A third possession and Sim Until On Field then cross the
  quarter break; Vanderbilt's defense intercepts and the game returns QB #1
  to possession at Q2 4:37, still trailing 0–7. The game subsequently
  completes all four quarters, Northwestern winning 14–3. QB #1's final
  depth-chart entry shows an in-game concussion marked Will Return; backup
  QB #10 plays the later simulated possessions. Individual passing stats
  record QB #1 at 2/6 for 14 yards and QB #10 at 12/18 for 106 yards.
  Game Stats, Box Score and the zero-bonus-point result load; confirmed exit
  advances the calendar to August 30 and normal Save Changed updates Glory1.
  That card changes from `3c1ea620…bf957` to
  `cb7c374f3b02f9a1cabf0b1d62edee81270294093e4c29dc1adca4d2d7e7879a`.
  This is a played career game followed by normal injury/substitution
  simulation, not four quarters of manually controlled quarterback play.
  The browser imports that saved card, boots without a machine snapshot and
  loads Glory1 into August 30. A second fresh page with neither card import
  nor snapshot loads the exact same card hash from IndexedDB and restores
  August 30 again. Evidence: `browser-rtg-postgame-boot`, `-loaded`,
  `-idb-boot` and `-idb-loaded`. Further games, academic features and season
  transitions remain open. Browser college practice then loads formation and
  play selection, selects QB #1, accepts snap/R1 input and reaches the
  receiver/tackle sequence. Confirmed Quit returns to the career's normal
  Save Changed prompt; accepting it returns to August 30 and changes the
  card to `62b8cd32bb9ebd8c44971c1d356eb60c33651ca5b843565f939d438542a34015`.
  `browser-rtg-college-save-observed` records no errors/halts over eight
  seconds and exports a byte-identical `rtg-college-browser.ps2`. Another
  fresh no-import/no-snapshot page loads exactly that new hash from IndexedDB,
  reloads Glory1 and opens August 30's day menu: Classes and Practice are
  greyed out, with Evening Activity next. `browser-rtg-practice-durable-boot`
  and `-loaded` record this game-save/restart round trip without a forced
  flush. The latest career card is the browser export, not the older native
  postgame card; preserve both for their respective checkpoints.
- A browser boot probe progresses through setup at approximately 60 fields/s
  after startup. A separate stadium checkpoint advances from field 9600 to
  10590 over a 25-second probe without exceptions or a halt. Stadium output is
  approximately 38–48 fields/s in this initial test, with intermittent empty
  audio queues. This is incomplete performance validation.
- A later browser build includes 116 AOT VU programs. Its 20-second stadium
  probe advances from field 9600 to 10622, with approximately 52–55 fields/s
  during steady play and no exceptions. These runs are not a controlled A/B
  comparison; audio queues still intermittently empty.
- The post-regular-season Dynasty checkpoint also runs in the browser for 15
  seconds, advancing from field 40643 to 41485 at about 60 fields/s, without
  exceptions or a halt. Sampled audio queues stay between 78 and 92 ms. This is
  menu/checkpoint evidence, not a browser season-completion test.
- Browser profile persistence passes a game-save/fresh-boot round trip. The
  game writes a changed card through its normal save path; the next page loads
  the exact SHA-256 from IndexedDB without importing a card or forcing a flush,
  and the saved one-minute setting is visible in-game. This was repeated after
  rebuilding with the storage retry/serialization fix.
- The rebuilt browser player kicks off from the Points Pursuit checkpoint
  using real keyboard G/T events and, separately, a full down/up touch-stick
  gesture at 844×390. Both 20-second probes progress without exceptions, update
  return-yard scoring and leave kickoff. These functional runs shared the GPU
  with native tests and are not controlled performance measurements.
- Two-stick touch controls fit without clipping at 390×844, 844×390, 390×600,
  568×320 and 480×600. Short portrait screens use a smaller layout. A partial
  85% touch sweep did not kick; a full stick sweep did, matching the game's
  full-range input requirement.
- After the input-publication and controller-synchronization fixes, native
  kickoff and separate 20-second browser keyboard/touch kickoff probes still
  work from the older version-7 checkpoint. Keyboard play reaches first down
  with return scoring; touch play reaches the post-return penalty decision.
  Neither browser probe reports exceptions or an emulation halt. Startup and
  some live-play audio queues remain low, so this does not close performance.
  The final rebuilt controller path also passes a fresh focused-page browser
  probe (fields 12542–13645): kickoff, return scoring and first down, no
  exceptions/halt and no empty sampled audio queues over 20 seconds. Focus
  emulation is explicit in its report; this short run does not establish
  sustained audio or physical focus behavior.
- Mascot Challenge's Passing JV sequence records 8 completions in 10 attempts
  against the first opponent and automatically advances to another mascot
  opponent with the attempt counter reset. Complete challenge progression and
  persisted unlocks remain open.
- Scrimmage completes both five-minute offensive halves with CPU-controlled
  teams. Possession switches from Arkansas to LSU between halves; sacks,
  first downs and other scoring events produce a final LSU 23–11 result.
  Final Game Stats load, Exit Game asks for confirmation, and accepting returns
  to Game Modes with an Arkansas victory-patch notification. Prof1 is marked
  changed, saves successfully through My NCAA → Load/Save, and a fresh process
  with no runtime snapshot boots that card and displays Arkansas's patch with
  “1/12 SEC Patches Earned” and “1/120 Total Patches Earned.” A full
  player-controlled Scrimmage remains open.
- Grudge Match from that final menu asks to restart the game. Accepting
  restarts Scrimmage at 0–0 with a fresh five-minute offensive half; the first
  incomplete pass advances to second down at 4:58. This establishes its rematch
  behavior for Scrimmage, not a separate full rematch or every parent mode.
- Browser Normal practice accepts offensive and defensive play selection,
  renders both squads, hands off to HB #34, records a tackle and resets to the
  same formation. Its 18-second input probe reports no exceptions or halt.
- Browser Kickoff practice accepts the keyboard right-stick down/up motion,
  kicks to WR #8, runs the return and resets to the kicker for another rep.
  Its 22-second probe reports no exceptions or halt.
- Browser Pass Skeleton completes a pass to TE #19 and resets with the
  substituted QB #12. Its 20-second probe reports no exceptions or halt.
  That older checkpoint retains its assisted passing settings; fully manual
  Normal passing with Auto Throw off is verified separately in Offense Only.
- The rebuilt browser's keyboard-P1/gamepad-P2 option passes a check against
  the actual Wasm exports: independent buttons/sticks, 40% trigger pressure,
  disconnect and neutral reconnect. A virtual second controller moves to
  Arkansas and readies while Prof1 remains on LSU. Both players confirm their
  coin-toss choices and independently select kickoff/return plays; keyboard
  player one kicks using the right stick. The return ends at Arkansas's 34
  with the clock at 0:58, and both offensive/defensive play menus return.
  This is simulated-device evidence; physical gamepads remain open. The
  subsequent full-match check is recorded below.
- Continuing that two-player Rivalry match verifies controlled Arkansas
  rushing, the first-to-second-quarter transition and a player-two punt that
  changes possession to LSU's 20. LSU's profile can be switched to Normal
  passing with Auto Throw off; a confirmed snap and manual receiver throw
  produces an Arkansas interception. Player two's No Huddle and Spike Ball
  commands work; the spike stops the clock at 0:15 on fourth and three at
  LSU's 25. A 42-yard field-goal attempt records No Good and gives LSU the
  ball with 0:12 left. Keyboard-controlled LSU then runs a play and the first
  half ends 0–0. The automatic Pause–Halftime menu opens with third-quarter
  time at 1:00. A digest-checked IndexedDB quick-save round trip and matching
  exported card pass at that point with both ports connected. The quick slot
  has since advanced to the final result. Accurate field-goal timing remains
  unverified.
- The second half accepts a player-two kickoff and keyboard return, a
  player-one punt and a player-two timeout. Both players complete timeout
  coaching selections and dismiss opponent-tendency and statistical cards.
  A read-only machine snapshot confirms both SIO2 pads negotiated pressure
  mode (`0x79`). In the fourth quarter, a direct quarterback retreat with a
  separate post-snap sprint press produces a safety: LSU leads 2–0 at 0:54,
  and the game correctly offers a free punt from Arkansas's 20.
- That browser two-player Rivalry match now completes all four one-minute
  quarters, ending LSU 2–0. The free punt and keyboard return finish, two
  manually snapped quarterback runs end inbounds, and the normal game clock
  expires. The Golden Boot presentation, both users' report cards, Game Stats,
  User Stats and Box Score load. The box records the fourth-quarter safety by
  RE #89 at 0:54. A digest-checked IndexedDB state preserves the final Box
  Score with both ports connected. This uses keyboard player one and a virtual
  gamepad for player two; it does not establish physical-controller behavior
  or exhaustive manual control coverage.
- Confirming Exit Game returns to Game Modes, awards the Arkansas victory
  patch and prompts to save changed files. Accepting saves normally and
  returns to the menu. The exported 8,650,752-byte card changes from SHA-256
  `9bb456c9…932aa3` before the result to `5a78fe27…056368` after the save.
  A fresh browser page, without a runtime snapshot or card import, loads that
  exact new hash from IndexedDB. My Shrine displays the Arkansas patch and
  counts of 1/12 SEC patches and 1/120 total patches. This verifies the
  browser-earned reward's normal save/fresh-load/display round trip.
  Trophy Case's Rivalry Trophies tab also displays the Golden Boot with
  “Won on 11/15/26” after that fresh boot. Opening View Trophy restores the
  correct date and Arkansas 0–LSU 2 result text. The enlarged view initially
  exposed stale GS readback bytes that corrupted its surface colors. After
  the readback fix, a fresh browser boot displays the trophy correctly and
  right-stick rotation retains correct textures. Both 131,072-byte indexed
  textures and both 1,024-byte palettes match the native reference exactly;
  the pre-fix comparison had 132,640 differing bytes in those regions.
- The readback-fixed browser also passes a separate 25-second Points Pursuit
  stadium check: keyboard right-stick input kicks, the return awards 48 points
  and play reaches first down at 4:57. Samples advance from field 12557 to
  13981, with a median 60 fields/s, no exceptions/halt and no empty sampled
  audio queues (minimum 28.7 ms). This short run is not a controlled A/B
  comparison or sustained performance validation. The earned rivalry card
  is restored afterward and its full SHA-256 checked against the export.
- Browser quick-save/load also succeeds during that two-controller match.
  The normal IndexedDB path stores a 46,249,105-byte state; loading rewinds
  field 86212 to 86112, resumes to 86187 and retains both live ports without a
  halt. This is a single round trip, not a long-session memory test.
- Native Mascot Matchup completes four one-minute quarters with CPU-controlled
  Virginia Tech and LSU mascot squads, ending LSU 7–0. Final Game Stats and
  Box Score load; the box records a 67-yard touchdown pass in the first
  quarter and scoreless remaining quarters. Confirming Exit Game returns to
  Game Modes with Mascot Matchup selected. The 72,000-field probe completes
  without a halt. The following Load/Save inspection lists both profiles and
  all other data as unchanged after this CPU-only match; player controls and
  user-earned profile results remain open.
- Standalone Spring Drills' Varsity Kick Return completes all ten reps and
  displays Prof1's 290-point attempt on its leaderboard, then opens End of
  Drill and exits to Game Modes after confirmation. A separate timed
  stick/sprint window produces a 19-yard, 190-point return; the neutral-input
  comparison produces two yards and 20 points. Most reps in the completion
  run use neutral input, so this is not a claim of ten fully manual returns.
  The save list remains unchanged after the 290-point attempt. Explicitly
  saving Prof1 succeeds, but a fresh attempt shows zero after boot; a saved
  high-score record has not been established. An explicit saved-profile load,
  including name-collision confirmation and replacement of the default slot,
  succeeds; a new attempt still shows zero. The 290-point attempt was below
  the displayed top-ten cutoff, so this does not establish a lost qualifying
  record. Restart returns to the guide, then starts with ten reps and zero
  points; the next completed return records one yard and ten points.
- Direct Spring Drills menu inventory establishes sixteen entries, rather
  than the previously assumed smaller set. Offense lists Option Attack,
  Oklahoma, Pass Skeleton, Rushing Attack, Pocket Presence, Passing Distance,
  WR/RB Catching and Route Running. Defense lists Chase and Tackle, Defending
  the Option, DB Cover, Oklahoma, Pass Skeleton and Rush the QB. Special Teams
  lists Kick Return and Punt Return. The offense/defense variants require
  separate control checks; Road to Glory camp completion does not prove all
  standalone variants.
- Varsity Chase and Tackle assigns Prof1 to defense and completes all ten
  reps. A button/dive attempt finishes at −50, below the preset top-ten
  cutoff of 600; teammate tackles, no-gain bonuses and touchdown penalties
  change scoring. After fixing script composition, a separate mixed-stick
  probe verifies MLB #11 movement while right-stick input is scheduled.
  End of Drill and confirmed Quit return to Game Modes. Successful Big Hit,
  strip-ball and player switching remain unverified. A separate neutral
  comparison also finishes all ten reps, at 250 points, below the same cutoff;
  it does not prove manual tackling success or a qualifying-record save.
- Seventeen CPU/audio/input/storage CTest groups pass, including scripted
  input composition, queued GS readback, SIO2 input/snapshot, SIF RPC, card
  persistence,
  repeated-text-section and browser audio tests. The separate VU generator
  check passes ten native and ten Wasm cases.
- An eighteenth CTest group compares GPU and CPU rasterization across 32 scenes
  covering depth rejection, destination alpha and all alpha-failure policies
  in four framebuffer formats. It passes on the M1; it explicitly skips when
  the sandbox cannot access an adapter.
- The repeated-text fixture fails against the original archive's ELF loader
  (one discovered instruction) and passes with the fix (five instructions).

## Implemented changes

| Change | Evidence |
| --- | --- |
| Retain discovery bounds across repeated nonempty `.text` sections | `tests/elf_text_ranges.py` covers three sections, section order, an empty section, VU exclusion and BSS exclusion |
| Implement manual `GetNextRequest` and `ExecRequest` RPC paths and sleeping-driver wakeup | `tests/sif_manual_rpc_test.cpp` links real synthetic IRX imports and checks a yielding handler, EE reply, caller return and wakeup credit; the game advances past the original splash-screen sound wait |
| Stage card and snapshot writes before replacement; retry failed cards and flush on orderly exit | `tests/card_persistence_test.cpp` and the existing snapshot test; snapshot layout remains version 7 |
| Buffer browser audio startup/recovery and fade transitions | `scripts/test_web_audio.mjs` executes the actual embedded worklet, including stereo and 32-bit counter wrap |
| Release browser controls on focus loss and suppress input in the toolbar menu | `scripts/test_web_input.mjs` checks shipped handlers with keyboard and two virtual pads, pressure, selection, disconnect, blur, visibility and menu events; physical-device validation remains pending |
| Expose the right analog stick and stick clicks to keyboard/touch players | Right-stick keyboard keys T/G/R/Y and numpad 8/2/4/6, L3/R3 on 3/4, a second touch stick and touch L3/R3; input tests cover both touch sticks together and release. Needed for NCAA's down/up kicking motion |
| Publish keyboard/touch changes immediately and sample gamepads independently of rendered frames | The input regression reproduces a lost press before the fix; shipped handlers now publish both edges without a render callback. The animation-loop test verifies gamepad refresh, including unchanged controls after a backend reset or snapshot load |
| Preserve scripted startup input while refreshing live controls | The regression reproduces neutral live packets overwriting an active URL script. Player one now stays under script control through the last release, player two stays live, and held physical controls take over immediately afterward; invalid entries do not extend the wait |
| Compose native scripted stick/button holds with explicit axes and release script ownership | `tests/scripted_input_test.cpp` boots a synthetic guest and polls real SIO2 replies at vblank: independent left/right holds, explicit component override, final release and subsequent live input. The original code fails those checks; the fix passes. Real mixed-stick Chase and Tackle/Oklahoma windows are rechecked after rebuilding |
| Allow keyboard/touch player one with a single gamepad assigned to player two | The controller selector adds “Keys/touch P1, pad P2”; both the shipped-handler test and actual browser/Wasm check pass separate buttons, sticks, pressure and disconnect/reconnect. A virtual second player joins Arkansas, selects the coin toss and return play, and reaches live play; physical-device validation remains open |
| Synchronize controller fields across host and emulation threads | Atomic access to buttons, axes, pressure and connection state; snapshots copy shared fields while retaining version-7 layout. `tests/sio2_input_test.cpp` checks real SIO2 replies, saved field offsets, restoring controls and current port connections, plus concurrent host updates during reset/save/load. The SIO2 source and test also pass with ThreadSanitizer enabled |
| Return current VRAM bytes for render-thread readback | Removed the coordinate-only cache that returned old transfer bytes after VRAM changed. `tests/gs_readback_test.cpp` fails against the old path and passes repeated GIF upload/readback through a real render queue without a GPU; a fresh browser boot then renders the Golden Boot correctly, rotates it and matches native texture/palette bytes |
| Serialize browser card writes, retain callbacks and retry failed persistence | `scripts/test_web_card.mjs` reproduces the original reload-on-failure bug and covers failure/exception retries, debounce callback retention, writes during an in-flight flush and waiting for the latest durable revision before reloading |
| Add a reusable CDP smoke-test probe | `scripts/web_probe.mjs` was used for the browser boot and stadium checks; captures remain private under `games/ncaa11` |
| Make browser startup failures diagnosable and avoid hidden-page GPU-check stalls | Failed startup now retains logs, asset timings and a screenshot. Each test connection explicitly emulates active focus, recorded in its report; Chrome can reset session emulation on disconnect. Physical focus validation remains separate |
| Record repeatable native gameplay probes | `scripts/native_probe.py` validates ISO/card paths, records the exact input command, frame interval, adapter and fallback entries, and retains a checkpoint, log and frames; tested against real recruiting progression and a deliberately invalid disc argument |
| Keep long-running validation artifacts reusable | The native probe transparently expands archived gzip checkpoints, records their source, rejects corrupt gzip before launch and protects archived output directories. Two batches totaling 130 inactive checkpoints were compressed and SHA-256 checked, reducing their stored size by 3,177 MiB. A restored Mascot checkpoint resumes real gameplay successfully |
| Preserve browser-written test cards for cross-build checks | The browser probe's read-only `--export-card` checks size/hash and refuses overwrite; the exported Road to Glory card matches the fresh-page IndexedDB hash exactly |
| Identify the build and card used for a native probe | New reports include runner/ELF SHA-256 and card hashes before/after execution; checked against the actual rebuilt runner and local boot executable |

The persistence helper is adapted from the MIT-licensed DMC fork, with its
origin recorded in `runtime/include/ps2/file.hpp`. Other reference choices are
documented in the audit.

## Offline completion matrix

The main menu and Game Modes submenu were inspected directly. No row is
complete until its game flow, controls, result/exit and relevant save/load
behavior have been verified. Additional submenus still need inventory.

| Mode or feature | Current evidence | Required next verification |
| --- | --- | --- |
| Play Now | Human defensive selection/live play; native (7–0) and browser (7–3) CPU-versus-CPU matches complete four quarters, end menu, final stats, box score and main-menu return | Full human controls, manual replay and another match |
| Family Play | Native four-quarter Arkansas 13–7 LSU match with scripted Family inputs; halftime, blocked extra point, final stats/box score/user stats, confirmed exit; Prof1 save and fresh-load report card/credits; manual replay and saved replay photo | Successful manual catching, tackling, spin and dive; full browser match and profile-save repetition |
| Grudge Match | Scrimmage end-menu restart confirmation; accepted rematch resets score/half and runs the first play | Full rematch/result/return and other parent modes |
| Mascot Challenge | Full Passing JV in native (25/30) and browser (20/30); Level Passed, 33% and Varsity unlock; normal saves and fresh native/browser profile loads preserve progress, scores and unlock | Varsity/All-American, other three skills, restart and two-player behavior |
| Road to Glory | Camp/ratings/enrollment; native game finishes NU 14–3 after manual plays and injury substitution; stats/exit/August 30 save; browser load and college practice; normal browser save preserves completed practice through a fresh no-import IndexedDB career reload | Full browser college match, further games, remaining academic/evening features, progression and season transitions |
| Dynasty Mode | 2010/2011 cold-boot save/load; season/bowls simulated; full offseason through depth-chart edit and rollover | Detailed recruiting/coach-management features and played season games |
| Spring Drills | All sixteen standalone variants reach results/end menus and pass confirmed exit/restart checks; browser DB Cover and native checks for the others. Passing Distance has five attempts, Pocket Presence a timer, and the other variants ten reps | Successful manual control outcomes, qualifying-record save/load checks and broader browser repetition; see detail table |
| Points Pursuit | Native four-quarter Alabama 138–111 LSU match; manual three-yard run awards six points; right-stick kickoff/punt, penalties, replay, final stats/box score/user stats and confirmed exit; Prof1 earns 111 points, saves and cold-loads into native and packaged-browser My Shrine | Multiplier event and successful manual defensive bonuses; full browser match and profile-save repetition |
| Rivalry Game | Browser Arkansas–LSU two-player match completes four quarters, LSU 2–0; manual plays, punt, No Huddle, spike, missed field goal, timeout coaching, safety/free punt; report cards, final team/user stats and box score; confirmed exit; Arkansas patch and dated Golden Boot save/fresh-browser-load verified; enlarged trophy and rotation render correctly after GS readback fix | Broader manual controls, physical controllers and another rivalry/team combination |
| Scrimmage | Both CPU-controlled halves complete LSU 23–11; offensive/defensive scoring, final stats, confirmed exit; awarded Arkansas patch saves in Prof1 and displays after a snapshot-free cold boot | Full player controls and substitutions |
| Practice | All four types play/reset in native and browser builds; native ball re-spotting, QB substitution and exit. Browser Offense Only verifies manual Normal passing with Auto Throw off; browser Normal runs a handoff/tackle/reset, Kickoff kicks/returns/resets and Pass Skeleton catches/resets with QB #12 | Defensive controls, formation-specific substitution edits and further manual-passing coverage |
| Mascot Matchup | Virginia Tech–LSU selection; CPU-controlled match completes all four quarters, LSU wins 7–0; final stats, box score and confirmed exit to Game Modes | Player controls and user-profile results |
| Game Features, My NCAA and EA Sports Extras | All seven Game Features entries inventoried; edited HB #24 saves as RosFBS1 and cold-loads with fields intact; custom school saves as GNU and fresh native load reports success; My Shrine entries inventoried; photo/patch/Golden Boot and edited-sign persistence verified | Loaded-school use in games, remaining editor/roster actions, My NCAA/Extras screens, unlocks and browser editor persistence |
| Local multiplayer | Actual browser/Wasm routing, pressure and disconnect/reconnect pass with keys P1 and one virtual pad P2; separate choices and live controls on both sides complete a four-quarter Rivalry match; quick save/load and matching-card export work | Physical gamepads, broader manual controls and inventory of any multitap-dependent features |

## Mascot Challenge progression and persistence audit

The isolated `mascot-completion.ps2` route completes Passing Junior Varsity
against all three opponents. The recorded attempts finish **8/10, 9/10 and
8/10**. The final result says Level Passed; the challenge menu reports **33%**,
Best Scores lists **Prof1 / LSU / 25/30**, and Select Difficulty advances to the
newly available **Varsity** choice. All-American remains unavailable at this
stage. This is one complete difficulty of Passing, not completion of all four
skill categories or the entire Mascot Challenge feature.

The first opponent's successful route continues from the earlier
`mascot-passing-retry` checkpoint. A Triangle-only sequence against the second
opponent fails at 1/10; receiver button prompts vary, so that sequence often
waits on a missing target. Repeating the five passing-button inputs while play
is active completes the remaining opponents. Exact simultaneous button masks
and timing are in the probe reports; this is not evidence of a single-button
passing shortcut. `passing-third-result` contains the final 8/10, Level Passed
and 33% screens. The additional `passing-next` input sequence reaches the
return-to-main confirmation; it is not another completed difficulty.

Returning to the main menu through its confirmation and accepting the game's
save prompt changes the isolated card from
`07246c47a38fce73ded9df761df08653b75d39a560600ef51dac082826ba21ba` to
`5b765f37a93f21ff90bcdf57060bf567d0f349f5a5201186741bc7094186d175`.
A fresh native process with no machine snapshot explicitly loads Prof1,
reenters Mascot Challenge and verifies the same 33%, 25/30 leaderboard entry
and selectable Varsity. The saved card fingerprint stays unchanged during
this inspection.

Private native evidence is under `games/ncaa11/probes/mascot-completion-*`:
`second-opponent`, `second-passing-pulses`, `passing-continuation`,
`passing-third-result`, `jv-best-scores`, `jv-unlock`, `jv-return-confirm`,
`jv-return-yes`, `jv-save`, `coldboot`, `cold-profile-and-entry`,
`cold-challenge-verified`, `cold-challenge-settled`, `cold-menu`,
`cold-best-scores` and `cold-unlock-verified`. The initial camera tour needs
Continue input before the challenge menu; its earlier camera shots do not
establish saved progression. Reports retain exact inputs, card/ELF/runner hashes,
frame intervals and checkpoints.

The packaged Web/Wasm launcher independently completes Passing Junior Varsity
from the normal menus and instructions, with no imported gameplay snapshot.
The browser run reaches Level Passed with 7/10 against the final opponent;
Best Scores records **Prof1 / LSU / 20/30**, the menu shows **33%**, and Varsity
becomes selectable. Recorded keyboard passing-button pulses and intermediate
screens cover the live attempts and opponent transitions.

The browser uses isolated origin `http://127.0.0.1:8624/`, initially with the
previous Points Pursuit test card `c4e83532…ae8966`. Returning through the normal
confirmation and accepting Save changes that browser card to
`75fb7ad41f62cab09b6591c6f0d77314515a213de4e071029511cd67a45b456d`.
The save-complete capture confirms `cardRevision = cardStored = 2`, no storage
failure and the restored main menu. A fresh page reload reads that exact card
from IndexedDB, with neither a staged executable nor a selected disc. Selecting
the local ISO cold-boots the game; explicitly loading Prof1 and reopening the
challenge restores **33%, 20/30 and selectable Varsity**. No card or machine
snapshot is reimported during these reload checks. A read-only card export
retains the same bytes as private `mascot-browser-completion.ps2`.

The initial cold-boot script assumes Prof1 is the selected profile, but this
card boots with Prof2 active. Its third Down wraps past Load Profile; it enters
Play Now instead and is not score-persistence evidence. The corrected route
uses two Down inputs from Prof2, checks Load Profile and its success dialog,
and selects Prof1 before entering Mascot Challenge. The observer used for the
card export also exits to `about:blank` because `--keep-open` was omitted;
subsequent fresh-boot visual checks supply the actual progression evidence.
The probe documentation now states this exit behavior explicitly.

Browser evidence: `games/ncaa11/mascot-browser-jv-{first,second,finish}.{png,json}`,
`mascot-browser-jv-finish.at-3011.png` (Level Passed),
`mascot-browser-best-scores`, `mascot-browser-unlock`,
`mascot-browser-save-complete`, `mascot-browser-cold-reopened-audit.json`,
`mascot-browser-cold-progress-verified-v2`, `mascot-browser-cold-best-verified`
and `mascot-browser-cold-unlock-verified` (the last three have PNG/JSON pairs).
The final corrected reload audit records no runtime exceptions, halt, storage
failure, ISO/executable network requests or uploads. Its input-sequence flag
alone is not treated as visual proof; the later captures verify the saved values.

The final browser passing-input segment advances **5,473 emulated fields in
91.224 seconds (59.995 fields/s)**. Audio is running before/after, reports zero
underruns in that interval and renders 4,368,000 sample frames, 4,365,037 of them
non-silent. It includes gameplay, the result and menus, so it does not establish
stadium-match performance or close the existing sustained speed/audio gates.
Higher Passing difficulties, the other skill categories and two-player challenge
behavior remain open.

## Points Pursuit completion and persistence audit

The isolated `points-mode-audit.ps2` route uses the game's normal one-minute
quarter setting, Prof1 controlling LSU and Alabama controlled by the CPU.
It completes all four quarters with Alabama winning **138–111**. The final box
score reports Alabama 30/21/79/8 and LSU 0/46/65/0 by quarter. The dedicated
Points Pursuit result panel reports LSU 59 offensive + 52 defensive points and
Alabama 59 offensive + 79 defensive points; Prof1 is awarded 111 Points.

A manual three-yard LSU run adds six points. Right-stick kickoff and punt input
work. Penalties, timeouts/coaching, instant replay, halftime stats, final Game
Stats, Box Score and User Stats are navigable. Final User Stats report zero
manual tackles from eight chances, zero sacks from one chance and zero picks
from one chance. Those results do not prove successful manual defensive bonuses
or multiplier activation. Repeated snap-button input on defense caused early
jumps; the later CPU-offense sequence uses neutral input instead.

The end-game menu returns through the normal exit confirmation and offers to
save changed game files. Accepting saves Prof1 and returns to Game Modes. The
isolated card changes from
`bdb95cd0bce91605469a31a77257c66111736f6f7cf289d3733a3b1c21f19d55` to
`c4e83532e78153e04d1ef51238db8e499a883407121cb56f28d46bb91dae8966`.
A fresh native boot with no machine snapshot explicitly loads Prof1 through
Load Profile, accepts the name collision and replaces the active profile slot.
My NCAA → My Shrine → Points Pursuit then shows **LSU 111 points, Freshman**,
compared with the recorded zero-point baseline. The card fingerprint remains
unchanged throughout cold loading and inspection.

Private evidence is under `games/ncaa11/probes/points-audit-*`, including
`level-before`, `q2-manual-offense`, `q3-return`, `q3-pass`, `q3-sequence`,
`q3-punt`, `q4-start`, `q4-defense`, `final-result`, `points-award`, `end-menu`,
`final-menu`, `final-team-stats`, `final-box-user`, `final-exit-confirm`,
`final-exit-yes`, `final-save-prompt`, `final-save-complete`, `result-coldboot`
and `result-cold-points-verified`. Each successful probe records its exact
inputs, frame interval, runner/ELF/card hashes and losslessly compressed
checkpoint. `result-cold-my-ncaa` accidentally reopens the load-location screen;
`result-cold-my-ncaa-corrected` supplies the verified route to My NCAA. The
attempt to reuse the older `exit-confirm` output was rejected before starting;
its existing report/checkpoint were preserved.

The packaged browser launcher is checked separately on isolated origin
`http://127.0.0.1:8624/`. Its normal card importer persists the saved card and
reloads the page. A locally selected ISO then cold-boots without an imported
machine snapshot. The normal Load Profile route loads Prof1; My Shrine shows
**LSU 111 points, Freshman**, with the exact saved `c4e83532…ae8966` card
fingerprint, no halt and no card-storage failure at field 10,745. The initial
cold-boot audit records 14 GET requests, no ISO/executable requests or uploads,
and no runtime exceptions. This verifies loading a native-created result in the
Web/Wasm build; it does not establish a browser-played full match or a newly
written browser result save.

Private browser evidence: `games/ncaa11/points-browser-cold-audit.json`,
`points-browser-cold-main.png`, `points-browser-cold-loaded.png` and
`points-browser-cold-points-verified.{png,json}`. The first scripted Shrine route
enters Trophy Case because several navigation inputs arrive during its camera
animation. Its `routeCompleted` field records completion of the input sequence,
not visual verification. The later observed route returns to the overview and
advances through Report Card and Pennants to Points Pursuit, with longer waits;
the `-verified` image supplies the actual point-total evidence.

This closes the native match/result/exit/profile-persistence route. Multiplier
activation, successful manual defensive bonuses and full browser repetition
remain open; the mode is not marked fully verified.

## Game Features coverage

The seven Game Features entries are Playbooks/Audibles, Create-a-School,
Create-a-Player, Create-a-Sign, FBS Rosters, FCS Rosters and Historic Rosters.
These editors and roster screens are distinct from Dynasty's roster
management and require their own checks.

Create-a-Player traverses Information, Appearance, Equipment and Ratings.
The test creates LSU HB #24, redshirt freshman, left handed, 6 ft 3 in,
221 lb, medium skin and a clear visor. Speed and strength are edited to 58
and overall is 40. Create and Save writes a 510 KB `RosFBS1` file; the card
changes from `e243f8c2…5746e` to
`74fb7cedab5aa668527d87bbd0165c5b1958700ef0f2521bc88675491dba53cf`.
A fresh native boot with no snapshot loads that file successfully through
My NCAA → Load/Save and returns to FBS Rosters. Its LSU HB list contains #24
with the edited ratings. Information, Equipment and Appearance screens
confirm the saved year/hand, clear visor and physical fields. The game labels
the default-name creation HB #24; custom text-name entry remains untested.

Evidence is under private `games/ncaa11/probes/features-create-player-*`,
`features-created-player-save-entry`, `features-roster-created-hb` and
`features-coldload-*`. The first `features-coldload-player-verified` route
incorrectly entered My Shrine and is not player-verification evidence.
`features-coldload-player-route-fixed` corrects the four-level load-menu
return and selects the loaded HB #24; `-info`, `-equipment` and `-appearance`
inspect it directly. All cold-load card reports retain the saved card hash.
Create-a-School traverses School Information, Stadium Information and Uniform
Information, including playbook selection and rendered home/away models.
Create and Save writes a 49 KB `GNU` school file. Its isolated card changes
from `74fb7ced…53cf` to
`0084bd24f8956d01a5b2d61ce9e7a9c3ccfaf321c43fddbc0923d2c074c6bff5`.
The native cold boot lists that file in the School category. Browser
`browser-school-cold-boot` imports the saved card and boots without a machine
snapshot; its live-keyboard route reaches the file list. One 35-ms R1 tap
advances FBS to FCS, but later short taps skip the desired School category;
the browser's successful load in `browser-school-load-gnu` is actually
Settings, not GNU, and must not be counted as school loading. Native
no-input checks preserve their FBS/Historic/Settings categories, so those
runs do not establish a snapshot category-reset bug. Replaying the exact
recorded native tab sequence (R1 offsets 60/300, both twelve fields, Cross
480) selects GNU and reports “Load successful” in
`features-school-exact-load`. The subsequent `-coldload-editor` displays
existing Generic University entries for editing. School team selection/use
and browser loading remain open. `features-school-coldload-fields` opens the
loaded team's information, stadium and uniforms; its home helmet retains
the edited Single Stripe style instead of the initial Single Stripe/Logo.
`browser-after-school-restored` restores
the original winning rivalry card with exact SHA-256
`5a78fe278eb21cd47e8bcce4be087741b4e44eeaa60dc56a4d26f81b76056368`
and the corrected trophy page after these isolated tests.
Remaining editor operations,
deletion/capacity limits, other roster types and browser save/load remain open.

Create-a-Sign opens a rendered three-row preview and on-screen keyboard.
The test clears the first generic row, enters a single K, commits it and
accepts Save Profile. The isolated card changes from `74fb7ced…53cf` to
`37c18057ec28f5d0fca0f197f1d2f5a1fea966004b58373a7d75f3ac0b241143`.
A fresh native boot explicitly loads Prof1, confirms its name collision,
replaces the active slot and reopens Create-a-Sign; the K row is retained.
Evidence: `features-sign-entry`, `features-sign-text-keyboard`,
`features-sign-text-corrected`, `features-sign-save-yes`,
`features-sign-coldboot-profile` and `features-sign-coldload-preview`.
The earlier `features-sign-text-ok` name describes the attempted text, not
its actual value; the verified saved row is K. Other sign types, colors,
alignment, stadium display and browser persistence remain open.

## Standalone Spring Drills coverage

These are the sixteen entries observed in the Spring Drills menus. Road to
Glory camp checks are recorded separately and do not close these variants.
The listed attempts use Varsity difficulty and LSU squads unless stated
otherwise. Completing an attempt does not establish every optional control
or a qualifying high-score save.

| Entry | Role | Current standalone evidence |
| --- | --- | --- |
| Option Attack | Offense | Ten manual snap/run/pitch-input reps reach result at −90, below Varsity cutoff 1,200; confirmed exit to Game Modes and restart to ten reps/zero; successful individual moves and qualifying record remain open |
| Oklahoma | Offense | Ten reps finish with three touchdowns using forward sprint plus spin/stiff-arm/right-stick windows; End of Drill, confirmed exit to Game Modes and restart to ten reps/zero touchdowns; High Scores disabled; individual move outcomes remain open |
| Pass Skeleton | Offense | Prof1 offensive assignment confirmed; ten manually snapped/thrown reps reach result at 1,015 points; timing/strength awards and incompletion penalty observed; below actual Varsity cutoff 2,815; confirmed exit returns to Game Modes and restart resets to ten reps/zero points; qualifying-record persistence remains open |
| Rushing Attack | Offense | Ten reps reach result at 200 points, below Varsity cutoff 5,660; confirmed exit to Game Modes and restart to ten reps/zero points; individual move outcomes and qualifying-record persistence remain open |
| Pocket Presence | Offense | Full neutral timer expires and displays −375 result; sack −25, wrong receiver −10, no receiver open −10 and out-of-pocket −25 penalties observed in separate runs; avoidance-input attempt reaches End of Drill early; confirmed exit and restart; successful receiver/avoidance actions and qualifying record (cutoff 915) remain open |
| Passing Distance | Offense | All five manually sprinted/thrown attempts finish at 3,859, below Varsity cutoff 5,433; accuracy bonuses register; earlier scratch/scoring comparison finishes at 242; confirmed exit and restart to five reps/zero; qualifying record remains open |
| WR/RB Catching | Offense | Ten movement/call/catch-input reps reach result at −500, below Varsity cutoff 2,205; confirmed exit to Game Modes and restart to ten reps/zero; successful catches/yards and qualifying record remain open |
| Route Running | Offense | Ten diagonal movement/call/catch-input reps reach result at −1,050, below Varsity cutoff 3,675; timed throw +75, incorrect-route, incompletion −100 and interception −200 events observed; confirmed exit to Game Modes and restart to ten reps/zero; successful route/catch and qualifying record remain open |
| Chase and Tackle | Defense | Ten reps finish at −50 with button/dive windows; neutral comparison finishes at 250; mixed-stick movement rechecked after composition fix; result, confirmed exit and restart to ten reps/zero points verified; qualifying record and remaining controls open |
| Defending the Option | Defense | Ten reps finish at 600 with inputs, versus 50 neutral; Circle switches MLB #11 to ROLB #22; tackle and user-tackle scoring; confirmed exit and restart to ten reps/zero points; further control outcomes and qualifying record remain open |
| DB Cover | Defense | Browser completes ten reps at −1750; keyboard movement/strafe and swat/jump attempts; incompletion +100, completion −50 and touchdown −200 recorded; three continuous observers total 100 seconds with no exception/halt; confirmed exit and restart to ten reps/zero points verified |
| Oklahoma | Defense | Ten reps finish with six stops using block-shedding/dive windows; mixed-stick movement rechecked after composition fix; End of Drill, confirmed exit and restart to ten reps/zero points; High Scores disabled in its end menu |
| Pass Skeleton | Defense | Ten reps finish at −200 neutral and −300 with player-switch/jump windows; pass-tip +100 and incompletion +100 events; confirmed exit and restart to ten reps/zero points; successful user catch and qualifying record remain open |
| Rush the QB | Defense | Guide and defensive controller assignment verified; all ten timed reps complete at −1000 with failed-tackle penalties; confirmed exit and restart; movement/shove/rip attempts made, but a successful user sack remains unverified |
| Kick Return | Special Teams | Ten reps finish at 290; manual 19-yard/190-point return; restart resets, result and exit verified; qualifying-record persistence remains open |
| Punt Return | Special Teams | Full automatic ten-rep attempt finishes at −200, below Varsity cutoff 1,180; return yards, fumble −200 and no-yards events register; confirmed exit and restart to ten reps/zero followed by a four-yard/40-point return; manual control outcomes and qualifying record remain open |

Latest offensive evidence: `probes/spring-offense-skeleton-complete`,
`probes/spring-offense-oklahoma-run` and `probes/spring-rushing-attack-run`
under private `games/ncaa11/`. Their reports identify runner SHA-256
`163b4bd474f39f68945ac047b09aa4e6d2587d1505cf46dc2e5ca929eda7ddca`
and the original ELF fingerprint. All three return normally at the requested
frame limit with unchanged cards. The passing result image establishes
completion; the runner's `passed` flag alone does not. Sending a move button
does not establish that the corresponding move succeeded.

`spring-offense-skeleton-exit` follows the end menu's Quit confirmation back
to Game Modes. A separate-card `spring-offense-skeleton-restart` opens the
guide and starts a fresh field with ten reps, six seconds and zero points;
frames 18150/18300 show the reset directly.

`spring-offense-oklahoma-ten-reps` and `spring-rushing-attack-ten-reps`
use ten start/run windows separated by 900 fields. Both reach end screens
without a halt and retain unchanged cards. Oklahoma frames 18300/18600 show
three touchdowns with one rep left, followed by the end menu at 19200;
the final rep does not add a touchdown. Rushing Attack displays its 200-point
result below the ten stored records. Their `-exit` and `-restart` probes
confirm Game Modes return and fresh ten-rep/zero-score fields on isolated
restart cards. Oklahoma's last held stick also changes its end-menu selection
to Quit, so its exit/restart scripts explicitly account for that visible state.

Pocket Presence's `-first` reaches 47.31 seconds/−50. Its `-neutral`
continuation shows 0.31 seconds/−350 at frame 13500 and the −375 result at
13800. Its `-complete` receiver/avoidance-input window instead reaches an
out-of-pocket penalty and early End of Drill with time still remaining; a
later High Scores view reports zero, so that attempt does not establish a
durable score. The `-exit` and `-restart` probes confirm the normal menu paths.
The restarted attempt begins with zero score but, unlike rep-based drills,
its clock runs immediately; by the last capture sacks have reduced it to −50.

`spring-wr-rb-catching-attempt` and `spring-route-running-attempt` start
from their ready fields, with ten 900-field movement/call/catch-input windows.
Their result images show −500 and −1,050 respectively. Separate `-exit` and
`-restart` probes show Game Modes and fresh ten-rep/zero-score fields. These
attempts establish complete game flow, not successful receiver technique.
`spring-passing-distance-attempt` reaches two remaining reps after repeated
scratches; shorter four/five-tap run-ups initially leave five reps. A second
Circle press after the short run-up also leaves five, so a two-press throwing
requirement has not been established. Release timing remains under test.

The distance `-finish` continuation completes both remaining attempts and
shows a 242-point result. Its `-scoring` replay captures every fifteen fields:
the final throw releases at approximately frame 17145, lands and updates the
score to 242, then displays “Accuracy Bonus 100” at 17205. Scratch messages
from earlier attempts remain visible underneath. The successful input window
keeps tapping Cross while sending Circle at offsets 84 and 144; the latter
overlaps a Cross tap. The shorter tests stopped tapping before Circle, so
their failure does not prove a broken throw control. `-exit` returns to Game
Modes; `-restart` shows five reps/zero. Fresh ready-field reproduction in
`spring-passing-distance-combined` scores 823, displays “Accuracy Bonus 323”
and leaves four reps. That verifies the combined sprint/throw action outside
the earlier scratch sequence. `-manual-five` continues its four remaining
reps with the same input window and finishes the five-throw attempt at 3,859.
A field capture shows zero reps, 3,617 points and an accuracy bonus of 450;
the final leaderboard then records 3,859 points. The attempt remains below
the 5,433 cutoff. This is manual sprint/throw evidence, not a qualifying-record
save.

`spring-option-attack-attempt` uses alternating keep/pitch-input windows and
finishes at −90. Its `-exit` and `-restart` show Game Modes and ten reps/zero.
`spring-punt-return-attempt` follows the first automatic return through nine
completed reps; `-finish` continues that checkpoint through its final
result at −200. Its `-restart` frame 21300 shows ten reps/zero before the
automatic punt, and frame 21900 shows the new four-yard/40-point return;
`-exit` returns to Game Modes. This is automatic return-flow evidence, not
proof of manually controlled punt-return moves.

Storage housekeeping on November 15 preserves 86 older root snapshots as
verified gzip archives, saving 2,354 MiB. The manifest is
`games/ncaa11/root-state-archive-20261115-085200.json`; each entry records its
expanded SHA-256. Browser-linked states and documented raw-state paths were
excluded. Additional completed PPM captures were converted to PNG only after
byte-identical PPM round-trip verification; manifests are retained alongside
the earlier frame archives. The original disc and all memory cards remain.

Ten older, browser-unlinked probe checkpoints are additionally archived in
`checkpoint-archive-20261115-092447.json`, saving 241 MiB with expanded-hash
verification. Documentation may retain their original `.state` spelling;
the native probe automatically resolves the corresponding `.state.gz`.
Browser symlink targets remain raw. The later completed-frame archive
`frame-archive-20261115-092442.jsonl` saves another 302.5 MiB with the same
verified PNG round trip.

`state-repack-20261115-095642.jsonl` recompresses 200 inactive gzip snapshots
at level six, saving 176 MiB. Every replacement is verified against the old
archive's expanded SHA-256 before atomic replacement; the journal records
both compressed-file hashes and sizes. Snapshot contents and existing
expanded-hash fingerprints remain unchanged. Later frame archive
`frame-archive-20261115-095644.jsonl` saves another 113.6 MiB.

## Remaining technical work

Stadium loading calls code outside the boot ELF. The first observed addresses
are `0x01A87C08` and `0x01A88B44`; further callbacks appear during live play.
Points Pursuit also reaches heap callbacks around `0x01A43F38` and
`0x01A44E74`, so a fixed address range from one exhibition is insufficient.
Mascot Matchup reaches another group around `0x018E9A48`, `0x018EA860`
and `0x018EA984` during stadium loading and live play.
Road to Glory's college game/role simulation reaches `0x01A6B298`,
`0x01A6B3BC`, `0x01A6C1D4`, `0x01A6C314` and `0x01A6C4AC`, called from
`0x005458C4`. Its probes record these additional interpreter entries without
a halt; they are not evidence of complete static coverage.
Headless native runs currently need `PS2_INTERP=1` to continue through them.
Browser builds already enable that fallback. These calls must remain correct
across different teams, rosters and modes; their capture/recompilation needs
investigation before claiming comprehensive static coverage.

Seventy-four recorded VU images currently produce 116 AOT programs including
jump targets. Both the native and current browser builds include that first
batch; later discoveries must be collected and rebuilt.

Browser stadium performance, sustained audio, remaining mode-specific saves
and behavior, long sessions, and complete human-controlled matches remain
open. Synthetic tests and a progressing frame
counter do not establish these.

The enlarged Golden Boot exposed a render-thread GS readback bug. Reads at
identical transfer coordinates reused old bytes even after VRAM changed;
NCAA uses that storage for textures and palettes, not only frame images.
The coordinate-only byte cache and its asynchronous refresh path have been
removed. Readback now waits for the ordered render queue to supply current
pixels. The independent asynchronous GPU source-prefetch mechanism remains.
The synthetic queued-GIF regression fails against the old path and passes the
fix. Native and browser builds are rebuilt; all sixteen non-GPU test groups
pass and all 32 M1 GPU/reference scenes pass separately.

A snapshot-free Chrome boot with the saved rivalry card now renders the
Golden Boot correctly, including right-stick rotation. Its two texture and
two palette regions match the native reference byte for byte. Private evidence
is `browser-readback-fixed-cold`, `browser-readback-fixed-golden-boot`,
`browser-readback-fixed-trophy-rotated`, `trophy-browser-fixed.state` and
`trophy-fixed-vram-comparison.json` under `games/ncaa11`. Earlier bad/good
states remain available for diagnosis. Loading an already corrupted guest
state does not reconstruct its old texture buffers; verification uses a fresh
boot. Sustained browser performance with accurate readback remains open.

The earlier capture texture-RGB comparison was not valid texture evidence:
primary GPU mode does not update the software CLUT used by that diagnostic,
and the compared indexed-texture dumps were black. The corrected comparison
uses actual GPU VRAM bytes from machine snapshots. This diagnostic limitation
remains in the capture tool.

Native scripted input composition also needed correction. Any `--axis`
schedule previously recentered all four axes every field, erasing left-stick
commands from `--press` even outside the explicit-axis hold, and continued
erasing live axes after the script ended. Explicit axes now override their
own components over the scheduled left-stick base, publish the final release
and relinquish control afterward. The regression reproduces both failures
through actual SIO2 replies and passes the fix; native and Wasm builds are
rebuilt and a fresh browser smoke test retains the earned rivalry card.

Earlier native runs combining `--press` movement and `--axis` right-stick
commands establish their observed game flow, buttons and scoring, but do not
prove the requested left-stick movement. This affects the old mixed-stick
Chase and Tackle, option-defense and Oklahoma windows. Their movement claims
are superseded by `spring-chase-mixed-sticks-fixed` and
`spring-oklahoma-mixed-sticks-fixed`; successful hit/strip outcomes remain
open. Button-only and browser live-input checks do not use that faulty
composition path. New native reports record runner/ELF and before/after card
hashes so subsequent checks identify their build and data.

A further 1,251 inactive PPM test captures were losslessly converted to PNG,
freeing 744.4 MiB. Each PNG was re-encoded to PPM and checked against the
original file SHA-256 before the PPM was removed; affected report paths were
updated. The private manifest is
`games/ncaa11/frame-archive-20261115-074445.jsonl`. This preserves screenshot
evidence while keeping space available for the remaining modes.

## Local build and test environment

The Apple tools are now configured at `/Library/Developer/CommandLineTools`.
CMake 3.31.6, Ninja 1.11.1, Bash 5.2, wgpu-native v29.0.1.1 and the pinned
Emscripten SDK were installed inside this project. `tools/bin` contains local
tool links. The original source archive and disc remain unchanged.

From the repository root:

```bash
export PATH="$PWD/tools/bin:$PWD/tools/bash/bin:$PATH"
cmake --build build/audit-tests --parallel 4
ctest --test-dir build/audit-tests --output-on-failure
python3 scripts/test_vu_codegen.py
node scripts/test_web_audio.mjs

bash scripts/build_web.sh ncaa11
python3 scripts/serve.py build/web-ncaa11 games/ncaa11/disc.iso --game games/ncaa11
```

The local server listens only on `127.0.0.1:8620`. The first build and native
GPU tests needed execution outside the agent sandbox: that sandbox cannot bind
a listening socket or access the Metal adapter. Browser test output and all
disc-derived files stay under the ignored `games/`, `generated/` and `build/`
directories.

For menu automation, tapping Triangle can toggle a navigation menu rather
than leave the screen. Holding Triangle exits settings and opens Save Changes.
From the Game Modes main-menu list, a short Triangle tap returns to the parent
main menu; a long hold did not leave it there in the reward-save route.
Quarter length can be set before a game (one minute was confirmed); it is
locked once the match has started. Keep these ordinary game controls in the
test sequence instead of patching game memory to shorten a match.

Practice pause navigation skips disabled entries: Re-Spot Ball is disabled in
Kickoff. A traced six-field input probe confirms all five Down presses and the
Cross press reach SIO2; that route enters Settings rather than Practice Type.
Use four Down presses for Practice Type in that situation. The inspected
original practice profile has Quick passing and Auto Throw enabled, so a
completed pass alone does not verify fully manual quarterback controls. A
separate profile now has Normal passing and Auto Throw off. The game explains
that Normal mode requires the user to bring up receiver icons: Cross snaps,
a second Cross brings up icons, then the receiver button throws. Browser
milestone captures verify this sequence, the catch, post-catch movement and
reset. Full human-controlled matches remain open.

The game's controller-help tabs identify defensive Square before the snap as
Audible, Cross as Jump the Snap and Triangle as Coverage Audible/Cancel. A
defensive Square intended as a live-play dive opened Select Audible when the
offensive snap had not yet happened; Triangle cancels it. Keep live-play
commands after a confirmed snap instead of treating an early ignored press
as a runtime input failure.

## Private checkpoints

Snapshots do not include the memory-card bytes. Use the matching card and keep
these local. CLI frame/input offsets on resume are relative to the snapshot.

| Snapshot | Saved field | Matching card | Situation |
| --- | --- | --- | --- |
| `games/ncaa11/offline-menu.state` | 6120 | `format.ps2` | Main menu, Play Now selected |
| `games/ncaa11/modes-menu.state` | 6420 | `modes.ps2` | Game Modes, Road to Glory selected |
| `games/ncaa11/team-select.state` | 6660 | `exhibition.ps2` | Tulane versus LSU selection |
| `games/ncaa11/field.state` | 9600 | `exhibition.ps2` | Coin toss |
| `games/ncaa11/kickoff.state` | 11340 | `exhibition.ps2` | Kickoff formation |
| `games/ncaa11/drive.state` | 13680 | `exhibition.ps2` | Defensive play selection |
| `games/ncaa11/dynasty-afterseason.state` | 41160 | `dynasty.ps2` | Week 17 hub after regular-season simulation |
| `games/ncaa11/dynasty-bowlweek.state` | 46320 | `dynasty.ps2` | Gator Bowl invitation |
| `games/ncaa11/dynasty-offseasonhub.state` | 56700 | `dynasty.ps2` | Offseason hub, 2010 Week 23 |
| `games/ncaa11/rtg-pocket-results.state` | 23820 | `rtg.ps2` | Pass Skeleton instructions after first two camp drills |
| `games/ncaa11/probes/rtg-pass-skeleton-snaps/checkpoint.state` | 38100 | `rtg.ps2` | Passing Distance, five reps remaining, after completing Pass Skeleton |
| `games/ncaa11/probes/rtg-coldload-glory/checkpoint.state` | 5940 | `rtg.ps2` | Fresh-process loaded Glory1, August calendar after Vanderbilt enrollment |
| `games/ncaa11/probes/rtg-college-second-quarter/checkpoint.state.gz` | 53820 | `rtg-college.ps2` | Vanderbilt vs Northwestern, Q2 4:37, NU leads 7–0; role simulation ready to return QB #1 to game |
| `games/ncaa11/probes/rtg-college-postgame-save/checkpoint.state.gz` | 68880 | `rtg-college-postgame.ps2` | Saved August 30 calendar after NU's 14–3 win; browser fresh-load verified |
| `games/ncaa11/probes/features-sign-coldload-preview/checkpoint.state.gz` | 8280 | `features-sign-coldload.ps2` | Fresh-loaded Prof1's generic sign retaining edited K row |
| `games/ncaa11/probes/features-coldload-player-info/checkpoint.state.gz` | 9600 | `features-coldload.ps2` | Fresh-loaded RosFBS1, edited LSU HB #24's information |
| `games/ncaa11/probes/features-school-coldload-fields/checkpoint.state.gz` | 8460 | `features-school-coldload.ps2` | Fresh-loaded GNU school's saved uniform editor |
| `games/ncaa11/probes/practice-sub-new-play/checkpoint.state` | 38760 | `practice.ps2` | Pass Skeleton field with substituted QB #12 |
| `games/ncaa11/probes/exhibition-exit/checkpoint.state` | 77880 | `shortgame.ps2` | Main menu after completed four-quarter exhibition |
| `games/ncaa11/probes/points-kickoff/checkpoint.state` | 12540 | `points.ps2` | Kickoff, ready for right-stick motion |
| `games/ncaa11/probes/spring-game-field/checkpoint.state` | 106860 | `dynasty.ps2` | Gold/Purple spring scrimmage, defensive selection |
| `games/ncaa11/probes/family-setup/checkpoint.state` | 78720 | `family.ps2` | Family Play team selection |
| `games/ncaa11/probes/photo-album-view/checkpoint.state` | 8700 | `family-photo.ps2` | Fresh-boot loaded photo displayed in the album |
| `games/ncaa11/probes/dynasty-2011/checkpoint.state` | 159000 | `dynasty-nextseason.ps2` | 2011 Preview hub after a complete offseason |
| `games/ncaa11/probes/mascot-pass-results/checkpoint.state` | 17700 | `mascot.ps2` | Passing JV failure result returned to challenge selection |
| `games/ncaa11/probes/rivalry-controller/checkpoint.state.gz` | 80460 | `rivalry.ps2` | Arkansas–LSU controller selection, Prof1 on LSU |
| `games/ncaa11/probes/scrimmage-two-halves/checkpoint.state.gz` | 69240 | `scrimmage.ps2` | Final Scrimmage menu after LSU's 23–11 win |
| `games/ncaa11/probes/scrimmage-cold-sec-patch/checkpoint.state.gz` | 9420 | `scrimmage.ps2` | Cold-booted Prof1's earned Arkansas victory patch |
| `games/ncaa11/probes/mascot-matchup-four-quarters/checkpoint.state.gz` | 159480 | `mascot-matchup.ps2` | End-game menu after LSU Mascot's 7–0 win |
| `games/ncaa11/probes/spring-chase-tackle-guide/checkpoint.state.gz` | 10620 | `drills.ps2` | Chase and Tackle guide, Prof1 assigned to defense |
| `games/ncaa11/probes/spring-chase-tackle-qualifying/checkpoint.state.gz` | 14760 | `drills.ps2` | Completed neutral comparison, score 250; below qualifying cutoff |
| Isolated Chrome IndexedDB quick slot | About 133443 | `rivalry-browser-frontier.ps2` | Completed two-player Rivalry, LSU 2–0, final Box Score |

For example, after building the native runner:

```bash
PS2_INTERP=1 build/native-ncaa11/ps2run games/ncaa11/disc/SLUS_219.32 \
  --disc games/ncaa11/disc.iso --ntsc --memcard games/ncaa11/exhibition.ps2 \
  --load-state games/ncaa11/drive.state --run 600 \
  --press 60:cross --misses games/ncaa11/field-misses.txt
```

The browser probe requires an isolated Chrome CDP profile. Its `--card URL`
option loads the matching local card before starting a checkpoint; it returns
the test tab to `about:blank` afterward unless `--keep-open` is supplied. The
existing `build/web-ncaa11/field.state` and `field.ps2` are private copies for
this test, not distributable site assets.

The multiplayer frontier is in `build/chrome-ncaa11` under quick-slot key
`/|http://127.0.0.1:8620/disc.iso`; `games/ncaa11/browser-local-frontier.json`
records its digest and matching card hash. Trophy inspection uses
`?aspect=4:3&pad=keys&state=trophy-browser-fixed.state`. If restoring after a
reload, import the matching card and connect player two before loading the
quick save. Prof1 on LSU now has Player Lock off, Normal passing and Auto Throw
off; Arkansas's virtual controller uses the profile None. Physical-controller
validation is still separate.

## Audio, controls, speed and storage follow-up — November 15

The current focus is audio recovery, controller support, original game speed
and loading/saving. No physical gamepads are available; virtual-pad checks
cannot establish device compatibility or physical vibration behavior.

Audio suspension reproduced a real stall in the previous browser build:
`browser-audio-suspend-before.json` records only one field in three seconds
while the AudioContext was suspended. The pacing loop now observes the device's
active flag while waiting for PCM consumption and falls back to clock pacing.
Pointer/keyboard interaction and returning to a visible tab retry audio output;
recovery discards stale queued PCM and resets the worklet fade. The SPU2 PCM
path and steady sample values are unchanged. Worklet diagnostics count rendered
and non-silent frames and starvation transitions; the browser probe records
them alongside AudioContext state and sampling timestamps.

`browser-audio-speed-save-focus.json` records approximately 59.99 fields/s
with sound, 59.80 during five seconds of deliberately suspended sound and
60.60 in the five-second recovery interval, which includes prebuffer catch-up.
Recovered output is non-silent and the starvation counter does not increase
over this recovery check. This is a paused-stadium functional measurement;
it does not establish live-play performance or subjective sound fidelity.

An explicitly selected controller now retains its player-one seat when it
disconnects. The remaining pad stays on player two instead of silently taking
over player one; reconnecting the selected pad restores its assignment.
Synthetic tests exercise this behavior, both sticks, analog pressure, keyboard,
touch, focus loss and scripted-input handoff.

Browser startup now holds its run dependency and retries a failed IndexedDB
card read. It cannot silently boot with an empty card after such a failure.
Mount failure also holds startup and displays recovery instructions. Pending
card writes flush immediately when the page becomes hidden; leaving with
uncommitted bytes invokes the browser's normal pending-change protection.
That protection cannot guarantee a write after force-quit. Tests cover retry,
serialization, read failure and successful recovery, plus pending/durable
navigation behavior.

The rebuilt browser captures, hashes, stores and reloads a 46,249,113-byte
quick save, rewinds from field 184428 to 184305 and resumes to 184369. This
uses a separate QA IndexedDB slot; the existing multiplayer quick slot is
preserved. The six relevant CTest groups pass: web_audio, web_input, web_card,
sio2_input, scripted_input and card_persistence.

The unfinished Vanderbilt–LSU career match is preserved paused in
`rtg-lsu-browser-paused-focus.state`, SHA-256
`3acc284a7c22ac78bd937cc199ba6e75be55e25a093844073cf27ea19b677987`.
Its matching card is `rtg-browser-lsu-session.ps2`, SHA-256
`62b8cd32bb9ebd8c44971c1d356eb60c33651ca5b843565f939d438542a34015`.
The card alone predates that live match. Normal passing/Auto Throw off were
verified in this match, but the attempted passes did not establish successful
unassisted passing. The preceding 1,271-sample observer has no exceptions or
halt, but mostly menu/pause time makes it unsuitable as a live-play benchmark.

A separate 120-second live CPU exhibition benchmark now measures timestamps
and actual emulated fields, not only presentation callbacks. From the frozen
`shortgame-field.state.gz` fixture (expanded SHA-256
`59647c9eb2aadce60bd4780541800c473eb7e2df527ee3ed6e0c18393d0ab34f`),
`browser-focus-live-speed.json` averages 57.92 fields/s after excluding the
first nine samples. Median one-second speed is 59.99, but eighteen intervals
fall below 55 and the worklet records fifty starvation transitions (forty-nine
after warm-up). No exceptions or halt occur. No sampled queue is empty,
showing why occasional queue-depth sampling previously missed audio starvation.

Removing display-refresh waits whenever PCM fell below 60 ms did not improve
this same fixture: 57.70 fields/s, nineteen intervals below 55, fifty-five total
starvation transitions (forty-eight after warm-up). The minimum interval also
worsens from 40.23 to 33.15 fields/s. That experiment is reverted; its private
`browser-focus-live-speed-pacing` evidence and before/after summary JSON remain
for diagnosis. These are single runs, not statistically controlled estimates.
The final build retains the original display-wait policy with the independently
verified audio-suspension fix. Full-speed live play and sustained audio remain
open; further work needs worker/GPU profiling rather than assuming more
presentation catch-up will solve the stalls.

`browser-focus-pad-seat.json` verifies explicit-pad assignment, disconnect
and reconnect in the actual browser using virtual devices. The independent QA
quick save survives a page reload, and a copy with one modified byte is rejected
before loading (`browser-focus-save-durable.json`). Its original valid record
is restored afterward. The original multiplayer quick slot is untouched.
The kept-open career page uses `?aspect=4:3&pad=keys&state=rtg-lsu-focus.state`
with the matching `62b8cd32…4015` card; it is paused, not a completed LSU match.

Final verification after reverting the display-wait experiment:
`browser-focus-final-restored.json` cold-loads the exact `62b8cd32…4015`
card from IndexedDB without importing it and restores the paused career with
no exceptions or halt. `browser-focus-final-audio.json` advances 300 fields
in 5.002 seconds with sound, 299 in 5.000 seconds while deliberately suspended,
and 303 in 5.004 seconds during recovery. Output is non-silent, the worklet
reports zero starvation transitions in this paused-game check, and card
revisions remain fully stored. Source and final browser-build SHA-256 values
are recorded in `audio-controls-save-build.json`. The final successful build
log is `build/ncaa11-audio-controls-save-final-build.log`.

## Timing observation and profiling follow-up

Further speed investigation found that `frame_count()` and `frames_run()`
read the emulation thread's ordinary `g_frames` value concurrently. They now
read an atomic published count, updated at vblank and after successful state
load; the serialized counter and snapshot format remain unchanged. This fixes
an actual C++ data race, not a demonstrated cause of the 58-field/s slowdown.
The new `frame_counter` regression checks concurrent bounded/monotonic reads,
vblank callbacks and rewind to a frame-zero checkpoint. ThreadSanitizer
reports the original readers racing `vblank()` in an isolated old-reader
build (`build/frame-counter-tsan-old-run.log`); the fixed test passes without
that report (`build/frame-counter-tsan-run.log`).

`scripts/profile_web.mjs` captures Chrome CPU profiles and explicitly reports
unavailable targets. A paused-stadium main-thread sample is about 81% idle;
a separate ten-second live-stadium main-thread sample is about 73% idle, with
vertex assembly about 8.5%, GIF processing 4.5% and writeBuffer 3.2%. These are
main-thread self samples, not emulation-worker or GPU utilization. The busy
worker targets time out on Profiler.enable through both direct and flattened
CDP attachment; their absence cannot be interpreted as idle workers. Private
profiles and explicit failure records are under `games/ncaa11/profiles/`.

The existing GPU profiler produced an empty file despite a timestamp-capable
adapter and the configured frame window. Inspection found that it excluded
submissions carrying a surface presentation, omitting compute work bundled
with those submissions. The diagnostic path now profiles that compute work,
then retains the normal surface blit, and flushes timing rows to the file.
No profiling option means the normal submission path remains in use. All 32
M1 GPU/reference scenes pass both with profiling disabled and enabled; the
instrumented native capture contains timing rows. Browser verification of the
presenting path follows the rebuild. GPU timestamps and CPU sampling alter
execution timing and are diagnostic captures, not new speed benchmarks.

The full rebuilt synthetic suite now has eighteen passing non-GPU groups,
including frame_counter, and a nineteenth GPU group explicitly skipped in the
sandbox. Separate M1 GPU/reference runs are recorded in
`build/gpu-profiler-reference{,-instrumented}.log`.

The rebuilt presenting path now exports 154,669 bytes of browser GPU timing
rows where the older capture was empty. `browser-gpu-profile-fixed.json`
records the 30-second live fixture without exceptions or halt. The capture
`profiles/live-gpu-window-fixed.txt` covers 59 fields in the configured
20000–20060 window. Its summary attributes about 9.41 ms per field to the
instrumented compute passes: raster 7.27 ms, decode 1.26 ms, CLUT loads 0.44 ms,
uploads 0.41 ms and display conversion 0.04 ms. Rasterization is therefore the
largest measured GPU component in this window; the capture does not establish
that it alone causes the live-play slowdown. Timestamps are quantized and
profiling adds passes/waits, so these numbers are diagnostic, not a normal
frame-budget benchmark. The summary is
`profiles/live-gpu-window-fixed-summary.txt`; source/native/Wasm hashes are
recorded in `timing-profile-build.json`.

Final rebuild checks restore the older version-7 career checkpoint in both
runtimes. Native `probes/timing-native-resume/report.json` advances the requested
300 fields, captures a new checkpoint and retains the card's exact hash. Its
`passed` flag covers this bounded paused-game resume only. The browser restores
the same paused career, and a second fresh page loads the exact saved card from
IndexedDB without another import (`browser-timing-final-persistence.json`),
with no exceptions or halt. The career remains paused; the all-offline-modes
goal and the sustained live-play speed/audio gates remain incomplete.

## Raster setup-order experiment

A bounds-check-first shader experiment attempted to avoid loading a primitive's
25-word setup for tile pixels outside its bounding rectangle. Four new GPU /
software-reference scenes exercise small disjoint sprites within one tile,
consecutive shared setups and changing framebuffer masks across all four
framebuffer/depth formats. All 36 scenes pass with both the changed and
restored shader. The four native gameplay runs also produce the same sampled
image hash at field 19800 and leave their copied cards unchanged.

The speed comparison uses the same snapshot, fields 19320–20420, and GPU
profiling window 20000–20300. The browser is blanked during the isolated runs.
Raster cost changes from 7.736 to 7.586 ms per field in the first pair, but
from 7.537 to 7.562 in the repeated pair. That does not establish a repeatable
improvement, so the shader change is reverted. The expanded reference tests
remain. `profiles/raster-bounds-comparison.json` records the four runs, runner
hashes, timing components and image/card checks. The earlier non-isolated
`native-raster-before` run overlapped browser GPU work and is excluded.

The restored shader matches `build/web-ncaa11/gs_wgsl.cpp` exactly; the existing
browser build therefore already contains the restored shader. The native
runner is rebuilt, its 36 GPU/reference scenes pass, and
`browser-raster-trial-restored.json` reopens the paused career with the exact
saved card without importing it. This experiment is diagnostic progress, not
a verified speed gain or completion of another offline mode.

## Texture pre-decoding investigation

New `gs_texture` reference scenes exercise nine direct/indexed texture formats,
all four wrap/clamp modes, nearest/bilinear filtering, and texture sizes 1×1,
8×4, 64×32 and 1024×512. One hundred sprites per scene cross the 64-primitive
pre-decoding threshold, and edge coordinates cover partial workgroups and
multi-row dispatches. All 288 scenes match every software-reference VRAM byte
with decoding enabled or disabled. Enabled runs report 216 decode dispatches;
the remaining clamp cases correctly use the direct sampling fallback.

The isolated native game fixture measures about 9.75 ms of raster work with
pre-decoding disabled, versus 7.59 ms of raster plus 1.59 ms of decoding with
it enabled. That single comparison favors retaining pre-decoding, rather than
removing its measured cost and shifting more work into rasterization.
Decode workgroup-size experiments now keep dispatch counts and shader row
indexing synchronized through the DECODE_THREADS pipeline constant. Sizes
64, 128 and 256 each pass the same 288 reference scenes. Performance comparison
is still pending; no faster default is established yet.

## Native widescreen default and player polish

The player uses 16:9 by default and reports the PS2 widescreen console setting.
The local saved player preference is now 16:9, with no aspect override needed
in the kept-open URL. The game's own Visual Settings → Screen Format is also
configured to **Widescreen (16:9 TV)**; presentation shape alone is insufficient.

The audit caught a real settings-selection pitfall: the first Save Changes
created `Sett2`, while cold boot still used the original standard-format
`Sett1`. That intermediate card and failed new-match verification are retained
as evidence, not counted as a successful native-widescreen default. Loading
`Sett1` explicitly, changing only Screen Format and saving back into that file
fixes the cold-load result. The temporary audit-created `Sett2` is then deleted
through the game's file menu (successful deletion confirmed); backups remain.

`widescreen-clean.ps2`, SHA-256
`e4a8450372a91ba39d704248923303e0fbd9d4db492713af19330e0a6b7b1454`,
is the final saved card. Read-only FAT/directory inspection compares all live
files with the original career card: no files are added or removed, and only
`/BASLUS-21932SSett1/BASLUS-21932SSett1` changes. The profile and career file
payloads and icons retain their exact hashes (`wide-card-files-clean.json`).
A fresh page loads that exact card from IndexedDB without another import.
`browser-wide-corrected-visual.png` verifies native widescreen after restart;
`browser-wide-match-native-confirmed.png` verifies the locked widescreen row
inside a fresh Tulane–LSU exhibition, not merely the browser's 16:9 selector.

The rebuilt player identifies NCAA Football 11 on its launch screen and browser
title, labels the launch action Play, hides statistics by default while keeping
the menu toggle, and uses a single toolbar row. Quick save / Quick load labels
separate snapshot actions from in-game memory-card saves. The screen selector
lists widescreen first and explains matching the game's Visual Settings.
Existing gamepad, touch and keyboard mappings are retained. The browser audio,
input and storage tests pass. The full suite has eighteen non-GPU passes and
two explicit GPU skips in the sandbox; separate M1 runs pass 36 depth/mask
scenes and all 288 texture scenes for each 64/128/256 decode workgroup variant
and for direct sampling. These rendering checks do not prove full mode coverage.

Initial player layout inspection finds no off-screen controls or menu bounds
at 1280×720, 390×844, 844×390 and 568×320. Screen captures and geometry reports
remain private under `wide-layout-*`; those initial layout captures predate the
corrected game setting, so native widescreen is established by the later
in-game verification above. The earlier career snapshot and multiplayer quick
slot are preserved; older snapshots retain the game settings captured in them.

The final preview remains paused in a fresh native-widescreen Tulane–LSU
exhibition. Its private checkpoint is `widescreen-field.state`, SHA-256
`19d256bd8936bc3e84cb7784fbe50194ab2dcca439f298a550748c1e0c477103`,
with the matching `widescreen-clean.ps2` card above. It is separate from the
earlier Road to Glory checkpoint and does not replace the browser quick slot.
The source repository retains the lightweight NCAA entry-address seed list;
game data, cards, snapshots, generated code, builds and toolchains stay local.
