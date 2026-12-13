## 720p performance and playback

Open **Menu → Stats** during local play. Turn on **Show performance
stats** for live rates in the bottom bar. The first rate counts distinct
browser updates. The second counts submissions. The summary keeps up to ten
one-second intervals. Submitted counts game fields sent to the browser.
Refresh counts distinct updates seen by browser animation callbacks, which
can differ from physical screen refresh. Slowest second counts distinct
updates in the least active rolling second, including dips across reporting
boundaries. The 59+ line counts full seconds with at least 59 distinct
updates, starting at the beginning of the displayed window. The longest
interval is measured between consecutive observed updates. After two seconds
the rolling percentage measures how often a trailing second contained at
least 59 distinct updates, including windows across reporting boundaries.
Pauses are excluded. Audio gaps count underruns. The percentage measures missing
samples during playback. The time spent refilling is part of the missing
time and includes only periods with samples already queued. The display keeps the
last reading while paused and starts a new window after resuming.

The 2026 player uses 8×8 tiles for ordinary rendering and one-pixel tiles
for dense player geometry at 1× internal resolution. The output remains
1280×720. Both playback modes preserve the generated audio samples. The
60 Hz setting plays 48,048 stereo frames per second, which raises playback
speed and pitch by 0.1% compared with the original 48,000. Automatic sound
buffering now reduces the catch-up threshold in stages during a temporary
drain, including after quick-load monitoring ends.
To compare the previous tile settings, add
`?PS2_RASTER_TILE=16&PS2_DENSE_TILE=1` to the launcher address. Use
`&` instead of `?` when the address already has query parameters.

### Audio buffering and recovery

Fresh installations of Campus 2026 use **Automatic**. A normal launch starts
with a 120 ms target and raises it to 160 ms when two separate reports within
30 seconds each record a new underrun and at least 10 ms of missing audio.
It ignores the first two seconds, pauses and hidden tabs. The higher target
lasts until the next launch or a manual change. Existing fixed preferences
remain in effect.

Choose **Menu → Audio → Sound buffering** during play to change the target
without reloading the ISO. A higher target can reduce sound gaps at the
cost of more delay. The worklet applies the new startup threshold after a
pause. Changes during continuous playback leave the queued samples intact.

The fixed 80 ms option keeps its original 60 ms startup and refill behavior.
At 120, 160 and 200 ms, initial playback now waits for about 100, 140
and 171 ms of queued stereo samples respectively. The last value is
capped at half of the shared ring. The larger reserve can delay the first
sound after startup or resume. The existing 60 ms recovery threshold
and short crossfade for an isolated late block remain in place.

During testing, an experimental two-field refill reduced missing audio
from 0.86% to 0.67% on one 3,600-field run. The gap count rose from five
to eleven. Two subsequent 900-field runs reached 57.59 and 58.56 browser
updates/s with 2.12% and 1.84% missing audio. The previous build reached
59.01 with 1.34% missing audio. At 80 ms, the trial reached 46.13 and
59.28 browser updates/s, versus 59.34 in the control. The release omits
the two-field refill. Run `node scripts/test_web_audio.mjs` to check
startup thresholds, device reset, repeated shortages, sample continuity
and counter wrap.

The Quality build with the 160 ms buffer and all three custom artwork
groups at 1280×720 produced the following results on M1 Chrome WebGPU.

| Fields | Submitted/s | Browser updates/s | Worst second | Missing audio |
| --- | ---: | ---: | ---: | ---: |
| 900 | 59.41 | 59.14 | 46 | 0.93% |
| 3,600 | 59.50 | 58.97 | 44 | 0.74% |

The short run matched Bowls and the long run matched Bracket at the
final image, CPU cycle count and generated PCM digest. These are web
regression checks. The measurements still show intermittent slowdowns.

### Palette build

The GPU now caches the live and reference palettes separately while
matching indexed custom artwork. Each aligned four-pixel group needs
one lookup in the GS address table. All four colors must still match.
The native test checks all 6,144 aligned groups across the 4-bit and
8-bit page layouts. Eight artwork tests and two additional scale runs
passed. GPU profiling now finishes its asynchronous timestamp readback
before acquiring a canvas texture. This fixed a destroyed-texture error
seen in both earlier profiling runs.

On Apple M1 Chrome WebGPU with the Campus Uniforms pack, fields
10050–10073 averaged 2.024 ms for texture matching with the previous
shader, 1.989 ms with shared address calculations, 1.597 ms with cached
palettes and 1.542 ms with both. The four profiling runs matched all
eight sampled canvas fields, the final screenshot, EE cycles and the
generated waveform over the 900-field replay. GPU timestamp collection
and canvas readback make these runs unsuitable for measuring frame rate.

The following runs used the compiled builds at 1280×720 with all three
artwork groups, a 160 ms buffer and no GPU timing or canvas sampling.
Refresh counts distinct fields observed by browser animation callbacks.
Missing audio includes time waiting for the playback buffer to refill.

| Build and run | Fields | Submitted/s | Refresh/s | Worst second | Missing audio |
| --- | ---: | ---: | ---: | ---: | ---: |
| Campus Uniforms, initial | 3600 | 58.88 | 58.23 | 42 | 1.85% |
| Palette, initial | 3600 | 58.17 | 57.62 | 27 | 3.21% |
| Palette, short drive | 900 | 60.19 | 59.93 | 58 | 0.00% |
| Palette, repeat | 3600 | 59.51 | 58.94 | 42 | 0.86% |
| Campus Uniforms, repeat | 3600 | 59.07 | 58.34 | 37 | 1.59% |

The first long Palette run stalled for 135 ms at field 9940. The
repeat stalled for 87 ms at field 9935. The late stretch from 13100
to 13350 averaged 17.85 ms per field in the Palette repeat and
18.66 ms in the earlier build's repeat. The two long runs per build
do not establish a sustained speed gain. The replay endpoints matched
the previous build in pixels, EE cycles and generated audio, including
all 2,912,512 stereo frames in each long replay. These comparisons
do not verify original console parity or continuous audio playback.

### Browser presentation

If the audio buffer runs low, the render loop occasionally submits a
field before the browser confirms the previous refresh. The old callback
could then release the wait for a newer submission. A serial number now
pairs each notification with the submission that requested it. Restoring
a quick save can reuse a game field number without reusing that serial.

The test in `scripts/test_web_present.mjs` reproduces the premature
release on the previous implementation. It checks delayed notifications,
reused field numbers, two callbacks in a refresh, and simultaneous waiters.
It passes with the new implementation.

The following 720p Tulane at LSU runs used the 160 ms audio option on
Apple M1 with Chrome WebGPU and all three artwork groups enabled.
Each replay starts at reset and runs for 16,200 fields. The gameplay
column covers fields 7200–16200, excluding the early menus. Missed
fields are submissions absent from the browser refresh observations in
that interval. The worst second counts distinct updates in a rolling
one-second window during gameplay.

| Build | Whole replay updates/s | Gameplay updates/s | Missed gameplay fields | Worst second | Missing audio overall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Clock | 57.92 | 57.05 | 359 | 20 | 1.12% |
| Presentation trial | 59.36 | 58.88 | 96 | 40 | 0.38% |
| Presentation release | 59.24 | 58.93 | 102 | 44 | 0.35% |

The packaged build submitted 59.76 fields/s. The browser observed
16,060 of the 16,200 fields. The 1.87-second startup stall in the
Clock run did not recur, so differences across the full replay may
include startup and cache effects. The release still reported 25
underruns totaling 949 ms, including 885 ms waiting for the audio
buffer to refill. Sustained 59 FPS and continuous playback remain open.

Both new runs matched all 12,972,959 generated stereo frames in the
independent SPU2 audit, the native 79,705,866,242-cycle endpoint and
the DMA, GIF and VIF counters. The final screenshot was identical to
the Clock capture. The checks do not establish physical console parity.
The four-pixel test build used 80 ms by default.

The 3,600-field saved-game replay matched all 15 sampled canvas hashes,
the final screenshot, the stereo WAV digest and the EE cycle count.
With default 80 ms audio, the 2,400-field menu test averaged 59.36
observed updates/s and matched the reference audio and native endpoint.
Its missing audio measured 0.97%. The 900-field drive immediately after
it averaged 57.02 updates/s with 4.62% missing audio. A separate series
of 80 ms drive tests ran in the order Clock, Presentation, Presentation,
Clock. Observed rates were 58.95, 58.89, 59.01 and 56.39 updates/s.
Missing audio measured 1.59%, 1.88%, 3.07% and 5.33%. Results varied
across runs. The short tests do not establish a consistent speed gain.

### Clock build — US startup timing and audio from reset

The US game now starts with 60000/1001 fields per second before its first
CRT mode request. This applies to executable checksum 561156036. Explicit
video timing overrides, later CRT mode changes and saved timing remain
in effect. Previously the game started in PAL mode and reached the menu
32,278,122 EE cycles late, about 109 ms. A saved-game replay could not
expose this startup error.

With all 2026 artwork groups active, the browser generated exactly the
same raw stereo PCM as the pinned PCSX2 SPU2 reference in two tests.
One ran from reset through the main menu for 2,400 fields and generated
1,921,919 stereo frames. The other covered 16,200 fields of Tulane at
LSU through fourth-and-18 in the second quarter and generated 12,972,959
stereo frames. Both comparisons include the final 31 pending frames.
The new capture option `PS2_DUMP_AUDIO_TAIL=1` writes these into a WAV
without draining the device buffer or changing the mixer.

The 16,200-field run stopped at 79,705,866,242 EE cycles in both the
web build and the current native NTSC run. That is two cycles earlier
than the older native audio audit. The DMA, GIF and VIF totals match
both native runs. These checks use independent audio processing on
previously recorded game events and a native build of this project for
execution timing. They do not measure original console output.

| Replay | Buffer | Submitted fields/s | Browser updates/s | Fewest updates in one second | Missing audio |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reset to menu | 80 ms | 60.04 | 59.94 | 58 | 0.00% |
| Reset to menu | 160 ms | 60.15 | 59.90 | 57 | 0.00% |
| Reset through second quarter | 160 ms | 59.29 | 57.92 | 0 | 1.12% |
| Oregon at LSU, 900 fields from save | 80 ms | 59.47 | 59.47 | 51 | 0.72% |

The full run had a 1.87-second stall after field 41 and 21 reported
underruns totaling 3.05 seconds. Fields 7200–16200 alone averaged
57.05 observed updates/s. The device can miss playback even with
correct generated PCM. A separate 3,600-field saved-game comparison
matched all 15 canvas samples, generated audio and EE cycles from the
previous web renderer.

The menu's reference endpoint is 11,808,276,482 EE cycles. The 160 ms
run and a repeat 80 ms run matched. The first 80 ms run finished two
cycles later and failed the strict check. The three menu screenshots
and PCM streams were identical. The repeat averaged 59.93 browser
updates/s, with 58 in the slowest second and no reported audio gaps.

### Shared texture sampling

The WebGPU shader now uses a single sampling path for ordinary textures,
verified HD images and their lower-resolution levels. A second sample is
only needed when the original filter requests trilinear interpolation with
a nonzero fractional weight. This reduces duplicated shader code while
keeping the existing coordinate, alpha and rounding rules.

The local PCSX2 v2.8.2 software renderer regenerated 264 reference cases.
They reproduced the checked-in texture filtering values. Across sprites
and two triangle layouts the GPU tests compared 792 cases using the
existing two-unit per-channel tolerance. The maximum channel error was
two on WebGPU and one on the CPU. All 48 native graphics tests passed.

### Four-pixel artwork checks

The matcher now checks four neighboring indexed pixels together, sharing
the page address calculation. Each pixel still uses its own live palette
lookup. The new tests change individual nibbles and bytes in the final
packed word and verify that even a single wrong pixel rejects the custom
image. They also check a 256×128 texture across GS page boundaries with
a different palette order. All eight artwork test configurations passed,
including 1×, 2× and 3× internal resolution.

### Raster coverage

The raster shader compares the two packed 11-bit coordinates against the
scissored rectangle with two unsigned differences. Each half has room
for a sign bit. A borrow between halves can only occur when the horizontal
coordinate already misses. The three triangle edge tests run together
while retaining each edge's original inclusion bit.

All 50 native graphics tests passed, including clipping to one pixel at
(2047, 2047), fractional sprite positions and triangle boundaries at 1×,
2× and 3× scale. Nine additional coverage runs used 8×8 tiles at the
same three scales. The independent texture filtering tests retained a
maximum per-channel error of two on GPU and one on CPU.

With 160 ms audio, the candidate shader and prior shader were tested
in the same browser harness, in that order. The candidate averaged
58.68 browser updates/s versus 58.28 over 3,600 fields. Missing audio
was 1.24% versus 1.58%. The slowest 60 fields ran at 42.13 versus
43.92 fields/s. From fields 13100 to 13350, submitted speed averaged
56.97 versus 55.99 fields/s. Each figure is from one run. The small
differences could reflect run-to-run variation.

The packaged coverage build matched the Disc build at all 15 sampled
720p fields between 9880 and 13440, including 9935, 9941, 13160 and
13220. The final screenshot, 66,158,626,412 EE cycles and generated
2,912,512 stereo frames also matched. Three synthetic verification
tests passed. They include a changed intermediate field with an identical
final screenshot. This comparison cannot establish original-console parity.

Separate runs of the packaged build gave the following results.

| Fields | Audio buffer | Submitted fields/s | Browser updates/s | Slowest 60 fields/s | Missing audio |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 3,600 | 80 ms | 58.43 | 58.31 | 41.95 | 2.62% |
| 3,600 | 160 ms | 58.46 | 57.82 | 44.27 | 2.68% |
| 900 | 80 ms | 58.94 | 58.81 | 54.25 | 1.55% |
| 900 | 160 ms | 60.00 | 59.40 | 57.00 | 0.00% |

The default 80 ms run also checked stock, logos-only and full artwork
against each other. Cycles and generated audio matched, with 60,687
logo pixels and 13,784 uniform pixels changing inside the audited regions.
The longer runs do not demonstrate a consistent performance gain.

### Local disc read-ahead

With `?PS2_DISC_PREDICT=1`, the 2026 launcher remembers the last 2,048 requested chunk numbers in
browser local storage, separately for normal launches and quick-save
starts. On a later launch it can read up to eight likely upcoming chunks
in parallel and retain up to 32 chunks (8 MiB). All bytes come from the
currently selected ISO. A failed speculative read falls back to a fresh
request. No disc bytes or file paths are saved by this feature. With
storage unavailable or no previous history, playback uses ordinary reads.

Prediction is off by default. The experimental
`?PS2_LOCAL_DISC=1` uses synchronous FileReaderSync on the emulation
worker where available, with fallback to the browser reader. It is off
by default. Direct reads took 299 ms during fields 9840–10000 versus
220 ms using the fallback in a separate run.

With disc logging enabled, a logos-only drive followed by a fully
customized drive in the same browser session spent 225 ms and 71 ms
respectively waiting for disc data during those fields. Both issued
26 chunk requests. The second drive averaged 59.20 browser updates/s,
with 56.29 submitted fields/s in its slowest 60-field window and 1.16%
missing audio. Artwork, cache state and timing differed between runs.
A forced browser shutdown lost the history in testing. The first launch
and new sequences of reads can still stall.

The 3,600-field repeat with prediction and 80 ms audio averaged 57.66
submitted fields/s and 57.28 browser updates/s with 3.88% missing
audio. A snapshot test ran during part of that measurement. A separate
160 ms replay with no concurrent test averaged 58.60 submitted fields/s
and 57.95 browser updates/s with 2.61% missing audio. Its slowest window
was 41.22 fields/s at 9906–9966. The following 900 fields from a fresh
restore averaged 60.13 submitted fields/s and 59.53 browser updates/s
with no missing samples and a slowest window of 57.35 fields/s.
Both replays at both settings matched the four-pixel build in final
pixels, emulated cycles and generated stereo audio. The results do not
establish a sustained speedup.

The final package with both experimental switches off, 80 ms audio
and a fresh browser cache averaged 57.88 submitted fields/s and 57.81
browser updates/s over 900 fields. Its slowest window reached 40.30
fields/s with 3.99% missing audio across the run. The endpoint matched
the baseline pixels, audio and cycle count.

### Local replay results

Headless Chrome on Apple M1, WebGPU, widescreen, all three artwork groups
and sound enabled. Each result represents one run per configuration. The
3,600-field replay includes additional plays and transitions. In both
8×8 configurations the longer replay ran first. The shorter replay
ran with warmed caches. The original 900-field baseline included
render-loop logging.

| Replay | Submitted fields/s | Browser updates/s | Slowest 60 fields/s | Missing audio |
| --- | ---: | ---: | ---: | ---: |
| 900 fields, original tiles | 45.43 | 44.72 | 35.18 | 23.91% |
| 900 fields, 8×8 tiles | 52.19 | 51.32 | 48.81 | 12.47% |
| 900 fields, 8×8 and shared sampling | 59.53 | 59.53 | 57.23 | 0.37% |
| 900 fields, four-pixel checks | 59.40 | 59.27 | 55.93 | 0.82% |
| 3,600 fields, original tiles | 46.93 | 44.97 | 35.15 | 21.81% |
| 3,600 fields, 8×8 tiles | 51.18 | 50.62 | 40.02 | 14.73% |
| 3,600 fields, 8×8 and shared sampling | 57.73 | 55.58 | 41.99 | 3.72% |
| 3,600 fields, four-pixel checks | 58.80 | 58.40 | 40.53 | 2.11% |
| 3,600 fields, four-pixel checks with 160 ms audio | 59.03 | 58.21 | 44.06 | 1.83% |

The four-pixel test build used 80 ms by default. In the 3,600-field replay with
four-pixel checks, the default produced 24 underruns and 1.31 seconds of
missing audio. The slowest window covered fields 9904–9964. Late in the
replay, fields 13100–13350 improved from 50.37 to 55.05 submitted fields/s.
The 160 ms run reached 59 on average and still had playback gaps. The
browser observed fewer distinct updates than in the 80 ms run. Results
vary with system load. These single runs cannot isolate the effect of
buffering from other differences between runs.

The replays start timing at field 9840. At fields 10740 and 13440, the
previous and updated builds matched in final RGB pixels, EE cycle count,
generated stereo sample count and WAV SHA-256. This checks the web build
against its predecessor at two endpoints. It leaves original-console parity,
sustained 59 FPS and gap-free playback unverified.

### Artwork comparison

A separate 900-field replay of the shared sampling build compared the stock web renderer, custom
logos with original equipment, and the full 2026 pack in that order.
They averaged 58.12, 59.92 and 59.05 submitted fields/s respectively.
The logos-only run had no missing audio. The other two runs had 3.90%
and 1.70% missing audio. Cache state and system load can affect the order.

All three produced identical cycle counts and generated stereo audio.
The logo changes affected 60,687 pixels in the midfield, end zone and
banner regions. Uniform changes affected 13,784 pixels in the player
and sideline regions. The check includes six small additional areas for
pants visible in the preceding performance build. A one-pixel change
on the field outside the allowed regions failed the check.

The four-pixel build repeated this comparison with a 160 ms buffer.
Stock, logos-only and full uniforms averaged 60.37, 60.12 and 59.94 submitted
fields/s respectively. The endpoint cycle count, waveform digest and
artwork pixel counts matched the shared sampling build. None of these
three short runs reported missing audio. The full uniform run reached
59.41 browser updates/s with a slowest 60-field window of 57.06 fields/s.

### Repeating the checks

For regression checks, run `scripts/probe_web_chalkboard.mjs` with
`PLAYABILITY_PCM_DIGEST=1` for the season-drive and season-minute scenarios.
With the two capture directories, run
`python3 scripts/check_ncaa_display_probe.py NEW --season-baseline OLD` and
`python3 scripts/check_ncaa_display_probe.py NEW --gameplay-cadence`.
Use a separate profiling run with `PLAYABILITY_GPU_FIELDS=10120,10136` for
per-dispatch timings. Timestamp readbacks affect the measured speed.

To compare intermediate frames, repeat both captures with
`PLAYABILITY_CHECK_PIXELS=1` and `PLAYABILITY_PCM_DIGEST=1`, then use
the same `--season-baseline` comparison. This hashes the full RGBA
canvas for eight short-replay fields or fifteen long-replay fields.
Use separate runs for speed measurements because canvas readbacks stall
the GPU queue.

For cold runs, use a private test server and an isolated browser profile.
Place the original audit card as `reference-card.ps2` only in the private
test directory. Its checksum is checked before launching. Run
`scripts/probe_web_chalkboard.mjs` with `season-reset` or `season-offense`
and check the output with `scripts/check_ncaa_display_probe.py DIR --reset-audio`.
The strict check requires the native EE endpoint and command counters
as well as the independent PCM digest. Use `--gameplay-cadence` separately
to review refresh and audio delivery. Never publish the test directory.

### Play Now with the 2026 roster

A local ISO cold boot on Apple M1 in headless Chrome loaded 8,156 player
assignments, then both 68-player lineups in Arkansas at LSU. One minute
of offense at 1280 × 720 averaged 59.98 submitted fields per second.
A separate 60.012-second sample including a point after touchdown and
kickoff recorded 3,575 browser animation callbacks with a changed field
counter (59.57/s), 59.82 submitted fields/s, and a 40.21 ms maximum
interval between fresh callbacks. The canvas stayed at 1280 × 720 with
the custom jerseys and field artwork enabled. Internal rendering was 1×.
These counters do not measure physical display scanout or unique game poses.

With the Play Now build’s 80 ms buffer, the nearest audio diagnostic intervals
recorded two underruns and 5,376 missing frames in 2,832,000 output
frames (0.19%). This sample establishes neither uninterrupted audio nor
a minimum refresh rate across all games and machines.

### Live sound controls

The same local 3,600-field Oregon at LSU replay ran in Chrome on Apple M1
at 1280 × 720, 1× internal resolution and all three artwork groups. The
fixed targets used the Play Now build. Automatic used the new build with
the same input sequence and a fresh browser profile. The final repeat includes
the updated settings panel. Browser caching and machine load can affect individual runs.

| Target | Submitted/s | Browser updates/s | Worst second | Underruns | Missing sound |
| --- | ---: | ---: | ---: | ---: | ---: |
| 80 ms | 58.70 | 58.27 | 45 | 26 | 2.14% |
| 120 ms | 59.48 | 59.02 | 44 | 8 | 0.78% |
| 160 ms | 59.56 | 59.05 | 44 | 8 | 0.71% |
| Automatic | 59.42 | 58.99 | 44 | 9 | 0.91% |
| Automatic, final repeat | 59.47 | 59.09 | 45 | 9 | 0.84% |

All five runs ended at field 13,440 with 66,158,626,412 EE cycles, the
same final RGB image and a matching digest over 2,912,512 stereo frames.
The digest checks generated audio before device playback. The missing
sound column measures reported playback gaps, including refill waits.
These tests do not certify sustained performance or original console parity.

### Power Four build

Headless Chrome on Apple M1 replayed Oregon at LSU for 3,600 fields with
1280 × 720 output, 1× internal resolution and the 4,076-entry artwork pack.

| Buffer | Submitted/s | Browser updates/s | Worst second | Underruns | Missing sound | Waiting for refill |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Automatic | 59.43 | 58.97 | 44 | 8 | 0.85% | 464 ms |
| 200 ms | 59.37 | 58.65 | 44 | 9 | 0.96% | 512 ms |

One run per configuration. Each matched the previous build's final pixels,
EE cycle count and generated audio digest. Automatic remains the default.
Its 521 ms of reported missing sound included 464 ms spent waiting for
the ring to refill. Larger startup buffers alone did not eliminate those
gaps. Neither run sustained 59 visible updates in every second.

### Refresh pacing and lineup reads

With low sound reserves, the renderer could skip a browser acknowledgement
every ninth submission. During the heavy part of Oregon at LSU, the browser
missed 22 of 245 fields in the earlier Power Four run. The new build waits
when the time from the previous presentation decision is at least 8 ms.
It keeps the existing queue, GPU and spacing checks for lighter work.

The season launcher also reads the US disc's player faces and two menu
archives in three local reads during startup. Up to 8.25 MiB stays in memory
for that file. No disc data is saved. A short, pending or failed read falls
back to normal loading. To disable this cache, use `?PS2_LINEUP_CACHE=0`.
In a traced run, the cached portrait and menu requests during fields
9840–10000 took 0.02–0.15 ms each. Concurrent speech requests still took
up to 22 ms. This is not a measurement of total loading time.

Apple M1, headless Chrome, 1280 × 720, all artwork enabled, automatic sound.
Each run covers 3,600 fields. The late column counts missing browser
observations during fields 13060–13304. The trial includes timing logs.

| Run | Refresh/s | Slowest second | Late misses | Audio gaps | Missing audio |
| --- | ---: | ---: | ---: | ---: | ---: |
| Power Four | 58.97 | 44 | 22 | 8 | 0.85% |
| Refresh trial | 59.25 | 48 | 0 | 10 | 0.97% |
| Release | 58.98 | 48 | 2 | 17 | 1.43% |
| Repeat | 58.82 | 44 | 2 | 22 | 1.71% |
| Third run | 58.98 | 49 | 0 | 22 | 1.43% |
| 100 ms control | 58.47 | 43 | 26 | 20 | 1.50% |

The 100 ms control uses the same package with
`PLAYABILITY_CATCHUP_MS=100` in the replay harness. This effectively
removes the new 8 ms restriction during normal play. The harness checks
the configured value in the browser. The third run used the default
because an earlier test harness reset its query string before launch.

The final image, EE cycle count and generated PCM digest matched the
Power Four build. These endpoint comparisons cannot establish original
console parity. Short slowdowns and sound gaps remain.

### Sustained refresh and transition checks

Apple M1, headless Chrome WebGPU, Oregon at LSU, 1280×720 with all three
artwork groups and automatic sound. Each timing run covers 3,600 fields.
The target column counts non-overlapping full seconds with at least 59
distinct updates. The slowest column covers rolling one-second windows.
P99 is the 99th percentile of complete intervals between distinct observed
fields. Partial seconds count toward the average. Browser callbacks do
not measure physical display output.

| Run | Updates/s | At target | Slowest | P99 (ms) | Longest (ms) | Missing PCM (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Earlier release | 58.98 | 51/60 | 48 | 20.98 | 81.92 | 869.33 |
| Earlier repeat | 58.82 | 49/61 | 44 | 21.76 | 64.96 | 1043.33 |
| 3 ms trial | 59.67 | 57/60 | 47 | 18.57 | 67.43 | 158.67 |
| 3 ms package | 59.74 | 56/60 | 52 | 18.60 | 67.83 | 3.33 |
| 3 ms repeat | 59.72 | 56/60 | 51 | 18.56 | 49.66 | 66.00 |
| 6 ms control | 59.77 | 57/60 | 53 | 18.51 | 51.41 | 0.00 |
| Pulse | 59.73 | 56/60 | 52 | 18.58 | 83.58 | 58.00 |

The 3 ms trial gave the browser more frequent opportunities to run
callbacks while processing draw commands. The same-session 6 ms control
matched or exceeded its average and recorded no missing audio, so the
release keeps the existing 6 ms setting. The slowest window still falls
below the target. A separate CPU trace of the 3 ms trial showed 186 ms
between fields 9934 and 9941. The emulation worker spent much of the
first two intervals running compiled game code. It spent most of fields
9939–9941 waiting. These samples do not identify what caused the wait.

For a local drive trace, set `PLAYABILITY_CPU_TRACE=1` when running
the season-drive or season-minute probe. Run the cadence check on the
result directory, then run `python3 scripts/summarize_web_cpu_trace.py
<directory>/season-drive-cpu.json.gz --slowest` with the corresponding
scenario filename. Use `--first 9934 --last 9941` for the transition.
Keep profiling and canvas readbacks separate from timing runs.

The pixel probe now hashes the mounted artwork after capturing the
screen. Compare against a run with the same pack. Matching group flags
alone can hide differences between uniform releases. Older reports
without a digest can still be compared but leave artwork identity
unverified.

The separate Pulse and Field captures matched the mounted artwork digest,
15 canvas samples from fields 9880–13440, the final screenshot, all
2,912,512 generated stereo frames and the endpoint of 66,158,626,412 EE
cycles. The agreement verifies this replay against the previous package.
It cannot establish original hardware parity or gap-free device output.

### Stadium announcements in Play Now

The opt-in announcer uses the active game’s team and player records,
quarter and scores. Selected play calls come from the English score
ticker. It samples twice a second and waits for two consistent readings.
It does no polling in Off mode. The overlay and local speech run in the
browser. They do not write to the player database. Captured SPU2 waveforms
exclude the browser voice.

In a fresh Tulane at LSU game, the browser announced Trace Johnson and
Sam Leavitt, three Jones runs of six yards, one yard and no gain, then
the second quarter. Chrome on macOS reported start and end events for
all five calls with the local Samantha voice. This checks delivery events.
It does not measure perceived volume, pronunciation or mixing with the
disc commentary. The replay ended 0–0. Score changes have synthetic tests only.

A separate Oregon at LSU save with unnamed players announced the two
quarterbacks by number, then a ten-yard completion from No. 9 to No. 10.
The 15 sampled canvas images, final screenshot, mounted artwork, generated
game audio and final EE cycle count matched the Pulse replay. Use
`NCAA_STADIUM_SAVED` with the season-minute report to test these calls.

Each run starts from reset and lasts 16,200 fields with all three custom
artwork groups, 720p and automatic audio. Gameplay covers fields
7200–16200. Audio gaps cover the entire replay.

| Roster | Gameplay updates/s | Seconds at 59+ | Slowest | Missing audio |
| --- | ---: | ---: | ---: | ---: |
| 2026 | 59.92 | 147/150 | 55 | 0.00 ms |
| Disc | 59.61 | 142/150 | 43 | 275.33 ms |

The original roster matched the pinned reference for 79,705,866,242 EE
cycles, DMA, GIF and VIF counts and all 12,972,959 generated stereo
frames. Device playback still had gaps. These full-game tests preceded
the change to read number-only labels for unnamed runners and tacklers.

Two runs with the 2026 roster produced identical game audio, graphics
command counts and final screenshots. Their endpoints differed by one
EE cycle. The 2026 run differs from the original-roster audio reference,
so these results do not establish parity. The runs include observation
tools, and performance varies by device and game situation.

For a repeatable check, run the season-offense probe with
`PLAYABILITY_ANNOUNCER=voice` on a machine with a local English voice,
or use `PLAYABILITY_ANNOUNCER=captions`. Set `NCAA_STADIUM_REPLAY` to
the report directory and run `node --test tests/ncaa_stadium_replay_test.mjs`.
With `scripts/probe_ncaa_season.py`, the default `season-offense` run also
reads the native matchup after timing ends. It verifies Tulane at LSU
and compares all 136 in-game spellings, jersey numbers and positions
with the 2026 opening roster. The browser report stores these rows under
`openingMatch`. This check only applies to a fresh 2026 lineup.
For the original roster comparison, use `PLAYABILITY_STOCK_ROSTER=1`
with the probe. The audio reference check still requires the exact
original counters, cycles and sample stream.

### Speech reads and GPU timing

The Rhythm build preloads 7.5 MiB of frequently requested speech from the
selected US ISO alongside the 8.25 MiB lineup cache. It keeps no clips on
disk. If a block is missing, incomplete or still loading, the normal reader
handles the request. Use `?PS2_SPEECH_CACHE=0` to disable the extra reads.
Disabling the lineup cache disables both.

On the Apple M1 in headless Chrome at 1280×720, seven speech requests at
fields 9939–9940 took 3.7–22.9 ms each before the change and 0.01–0.66 ms
each with preloading. These are request durations, which can overlap.
The stalls at 9935–9936 happened before these requests. They persisted
with warm speech data.

The GPU estimate now adds each completed timestamp once. While a query
is outstanding, unmeasured compute passes use a moving average for passes
with or without display output. A short pass no longer reduces the time
attributed to earlier work. This estimate informs the audio catch-up
decision. It excludes the final canvas render pass. It is not a hardware
utilization measurement. In the 900-field drive, the estimate stayed
monotonic across 901 samples including both endpoints.

For the season-drive probe, set `PLAYABILITY_FIELD_COSTS=1` and
`PLAYABILITY_TRACE_DISC=1` to capture counters and local read timings.
Set `PLAYABILITY_SPEECH_CACHE=0` for a control. The report pairs each
fieldCosts row with the corresponding frameTimes entry. GPU and idle
times are cumulative milliseconds. Queued audio is instantaneous.

A separate 3,600-field Oregon at LSU run with all artwork and automatic
sound averaged 59.75 distinct browser updates/s. It met 59 in 57 of 60
full seconds. The lowest rolling second had 53 updates. One audio
underrun cost 48.67 ms, including 48 ms waiting for refill. The final
image, 66,158,626,412 EE cycles and 2,912,512 generated stereo frames
matched the Power replay. These measurements cover one saved drive.

A separate readback run matched the Pulse artwork digest and all 15
sampled canvas images, including fields 9935 and 9941. Its final image,
cycle count and generated audio also matched. The readback run is excluded
from the timing results.


### Quick-load audio reserve

With **Automatic**, starting from a quick save or loading one while
paused temporarily sets the target to 200 ms. This can add up to 80 ms
of sound delay. The worklet still caps its initial fill at half the
ring, about 171 ms. Once the queue reaches 160 ms, the player returns
to the previous target as soon as a slowdown drains the extra audio.
If gameplay remains smooth, after 300 fields the player starts lowering
the target 1 ms every 12 fields. A 120 ms target returns in about 21
seconds of uninterrupted NTSC play. A manual choice cancels the reserve.
The player leaves fixed settings and unpaused in-game loads alone.

Two restored Oregon at LSU drives per setting on Apple M1 Chrome, 720p,
all three artwork groups. Each run covers fields 9840–10740. These are
fresh browser sessions with field counters enabled. A gap measures missing
device playback, even if the underlying generated PCM is identical.

| Setting | Refresh/s | Slowest second | Missing audio (ms) |
| --- | --- | --- | --- |
| Previous automatic | 59.54 / 59.6 | 52 / 53 | 64.67 / 46.67 |
| Fixed 160 ms | 59.44 / 59.47 | 51 / 51 | 0.0 / 52.67 |
| Fixed 200 ms | 59.67 / 59.4 | 54 / 50 | 0.0 / 0.0 |
| Quick-load reserve | 59.6 / 59.53 | 53 / 52 | 0.0 / 0.0 |

Both quick-load runs returned to 120 ms and matched the earlier drive's
endpoint pixels, EE cycles and 750,336 generated stereo frames. To repeat,
use the season-drive probe with `PLAYABILITY_AUDIO_MS=auto` and
`PLAYABILITY_FIELD_COSTS=1`. Inspect queuedAudioMs in fieldCosts and
the final audio.bufferMs.

The remaining transition stall spans fields 9935–9936. A native trace
counted 30,239 calls through the indirect call returning to 0x00537E88
during those two intervals. Splitting eight generated units into smaller
functions gave transition durations of 127.2 and 148.8 ms versus 127.5
and 125.0 ms in alternating control runs. The release keeps the original
code generation. The call count alone does not establish the cause.

A separate 3,600-field test without the extra field counters delivered
59.77 browser updates/s with no reported missing audio. The slowest
rolling second had 53 updates. Of 60 complete seconds, 56 reached 59
updates. The Rhythm control reached 57 of 60 with one audio gap. The
endpoint image, 66,158,626,412 EE cycles and all 2,912,512 generated
stereo frames matched. The change addresses playback gaps on restore.
Sustained 59 updates/s remains unverified.

### Quick-load presentation queue

In the Warmups build, Automatic audio can temporarily queue ten fields
after a quick load. A fixed sound setting keeps the normal two-field
limit. The temporary limit expires after 150 audio-paced fields at the
latest. The extra eight fields can add about 133 ms of input latency at
60 Hz. This tradeoff applies to quick loads only. Opening the game from
disc retains the two-field queue and 120 ms Automatic sound target.

The audio producer gets up to 80 ms of additional headroom while the
video queue fills. The largest temporary pacing threshold is 280 ms in
a 341 ms stereo ring. The worklet starts with 105 ms of audio. The first
45 fields allow both queues to settle before an early release. After the
temporary lead expires, the sound target steps down from 200 to 160 ms
unless a drain has already released it. Select a fixed sound setting to
cancel both adjustments. The UI and AudioWorklet checks are in
`node scripts/test_web_audio.mjs`.

Measured on Apple M1, headless Chrome, Oregon at LSU with 720p output,
1× internal resolution and all three artwork groups. Each row covers
3,600 fields after the opening observation. The target counts complete
seconds with at least 59 distinct browser updates. The minimum measures
rolling one-second windows. Missing audio includes refill waits.

| Configuration | Updates/s | At target | Minimum | Longest gap (ms) | Missing audio (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Earlier two-field build | 59.77 | 56/60 | 53 | 83.32 | 0.00 |
| Temporary lead, return to 120 ms | 59.76 | 56/60 | 55 | 33.36 | 7.33 |
| Same settings, repeat | 59.79 | 57/60 | 55 | 33.44 | 56.00 |
| Return to 160 ms, catch-up disabled | 59.84 | 56/60 | 56 | 24.46 | 0.00 |
| Return to 160 ms, normal catch-up | 59.84 | 57/60 | 55 | 22.37 | 0.00 |
| Packaged build, normal catch-up | 59.80 | 56/60 | 55 | 33.58 | 0.00 |

The packaged run submitted fields 9935 and 9936 over 34.23 ms, compared
with 123.81 ms in the earlier two-field capture. This measures time
between submissions. It does not imply the CPU ran the game code faster.
The later stretch near field 13330 still missed refreshes. In this test
the normal catch-up policy can sacrifice individual video updates when
sound runs low. A single minute cannot establish long-session playback
stability or original-console parity.

For a timing run, use the season-minute probe with
`PLAYABILITY_AUDIO_MS=auto` and check the output with
`scripts/check_ncaa_display_probe.py --gameplay-cadence`. Supply
`PLAYABILITY_CATCHUP_MS=0` to test without catch-up. Run a separate
`PLAYABILITY_CHECK_PIXELS=1` capture for image comparison. Readback
holds up the graphics queue and changes playback timing.

The packaged image check matched all 15 sampled 1280×720 canvas hashes,
the team artwork digest and the endpoint pixels from the Rhythm replay.
Both final captures matched 66,158,626,412 EE cycles and 2,912,512
generated stereo frames. These comparisons use a prior web build as
the reference. They do not measure controller-to-screen latency.

### Faster palette loads and triangle shading

Swizzle computes the two common 32-bit palette offsets once per GPU
lane. Each chained load still writes a complete snapshot. Other formats
and CSM2 retain the general address calculation. In triangle-only
pipelines, the depth test runs before color and texture interpolation.
Mixed batches keep the test at the normal pixel stage.

On Apple M1, the original palette pass averaged 1.53 ms in a sampled
window starting at field 13155. Reusing swizzle offsets took 1.03 ms.
An eight-workgroup trial took 1.05 ms, so the release keeps one workgroup.
These are separate timestamp captures with 13–15 recorded fields per
variant. Readback interferes with pacing. The figures below come from
separate runs without profiling or image capture.

At 720p with all custom artwork and Automatic audio, the Oregon at LSU
replay runs from field 9840 through 13440. Late play covers fields
13090–13330. The target column counts complete non-overlapping seconds
with 59 or more updates. The minimum covers every rolling second.
The number of complete seconds varies with elapsed time.

| Build | Updates/s | At target | Minimum | Late play updates/s | Longest gap (ms) | Missing audio (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Warmups | 59.8 | 56/60 | 55 | 57.57 | 33.58 | 0.0 |
| Swizzle | 59.98 | 59/59 | 58 | 59.99 | 30.14 | 0.0 |
| Swizzle repeat | 59.98 | 60/60 | 58 | 59.99 | 33.62 | 0.0 |

Both Swizzle runs matched the Warmups endpoint, 66,158,626,412 EE cycles,
and 2,912,512 generated stereo frames. A separate readback run matched
all 15 canvas digests, including fields 13160, 13220 and 13340, and the
mounted artwork digest. Native checks include 14,848 CLUT samples and
triangle coverage at scales 1, 2 and 3. The palette regression test loads
from the last VRAM block and verifies all 512 entries after each bank.

### Two-minute check

The new `season-extended` probe keeps the same start, gives the game
the same controls through the first minute and continues through field
17040. Run with `PLAYABILITY_AUDIO_MS=auto` and
`PLAYABILITY_PCM_DIGEST=1`. The cadence and season-baseline commands
above also accept this scenario. For a separate image comparison,
`PLAYABILITY_CHECK_PIXELS=1` adds six second-minute samples to the
original fifteen. Use matching capture settings for both builds.

| Build | Updates/s | At target | Minimum | Late play updates/s | Longest gap (ms) | Missing audio (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Warmups | 59.91 | 117/120 | 55 | 57.63 | 33.43 | 0.00 |
| Swizzle | 59.96 | 120/120 | 58 | 60.04 | 33.55 | 0.00 |

The endpoint, 83,871,041,131 EE cycles and all 5,795,392 generated
stereo frames matched between builds. The browser observed 7,200 of
7,201 submissions in Swizzle. A rolling second starting about 897 ms
into playback contained only 58 updates. Although the slowest second
improved, the 99th-percentile refresh interval grew from 18.60 to
20.99 ms. These tests cover one scripted matchup on one Mac.
They do not establish a sustained 59 FPS floor or console parity.

### Kickoff release with the optional stadium voice

Headless Chrome on Apple M1, 1280×720, bundled artwork, automatic audio.
The Oregon–LSU test resumed an unnamed save. Tulane–LSU started from
the local disc with 2026 names. Both runs included browser diagnostics.
The Tulane run also sampled captions and inspected the loaded team records.

| Game | Updates/s | Full seconds at 59+ | Rolling minimum | 99th percentile interval | Missing game audio |
| --- | ---: | ---: | ---: | ---: | ---: |
| Oregon–LSU | 59.98 | 60/60 | 58 | 19.83 ms | 0 ms |
| Tulane–LSU | 59.94 | 149/150 | 56 | 21.18 ms | 0 ms |

All 9,001 Tulane gameplay submissions appeared in the browser observations.
The longest interval was 69.79 ms between fields 7504 and 7505.
The previous Swizzle build also recorded 149/150, with a 66.20 ms gap
at a different point. At field 16200 both produced the same final PNG
and the same 12,972,959 stereo frames. The EE totals differed by one
cycle. These comparisons cover the two web builds. The game audio hash
excludes local speech and speaker output.

The browser reported starts and ends for all five Tulane calls, including
second and four, third and three, and fourth and three. Both Oregon calls
used jersey numbers. To check recorded runs, set NCAA_STADIUM_REPLAY to
the season-offense directory and NCAA_STADIUM_SAVED to the season-minute
directory, then run `node --test tests/ncaa_stadium_replay_test.mjs`.

### Cadence release

The player keeps ten reporting intervals and calculates the rolling
minimum when the diagnostics panel opens. Hidden stats also skip the
per-second formatting and DOM updates. The live display separates
browser updates from submitted fields and gives each to one decimal.

A Tulane–LSU replay with these changes, before the Dynasty standings
update, averaged 59.94 browser updates/s on Apple M1 at 1280×720 with
custom artwork, automatic audio and local voice enabled. All 9,001
gameplay submissions were observed. 149 of 150 full seconds reached 59
and the slowest rolling second had 56 updates. The 99th percentile
interval was 21.25 ms. The final image and 12,972,959 generated stereo
frames matched Kickoff. The EE total differed by one cycle. No missing
game audio was reported.

The longest refresh gap was 70.02 ms at fields 9266–9267. The new
`longest_refresh_timing` report measured 67.44 ms between submissions.
The observation delays were 3.56 and 6.14 ms. Two shorter instrumented
runs did not reproduce the earlier gap in fields 7200–8849. This leaves
the cause unresolved. The measurements do not establish a speedup.

The final package resumed Oregon–LSU with the same settings. It averaged
59.98 updates/s with 60 of 60 full seconds at 59+, a rolling minimum of
58, and zero missed submissions or reported missing game audio. The
longest gap was 30.85 ms. At field 13440 the final image, 66,158,626,412
EE cycles and 2,912,512 stereo frames matched Kickoff.

### Cold start timing audit

A separate 16,200-field Cadence run monitored long tasks, async waits
and presentation acknowledgements from field 476. The only observed
50 ms timeouts came after the game stopped at its field limit.
Tulane–LSU gameplay reached 59.94 browser updates/s at 720p with 149
of 150 whole seconds at 59+, a rolling minimum of 58, a longest gap of
34.92 ms and no reported missing audio. This run did not reproduce the
earlier 70 ms gap. Monitoring can itself change timing.

The final PNG, generated PCM and 79,705,866,242 EE cycles matched the
Kickoff replay. The earlier Cadence run differed by one cycle, which
still fails strict comparison. To compare cold boots, capture
`season-offense` with `PLAYABILITY_PCM_DIGEST=1` on both builds,
then run `python3 scripts/check_ncaa_display_probe.py NEW --season-baseline OLD`.
For a separate pixel audit, add `PLAYABILITY_CHECK_PIXELS=1` on both
runs. The probe samples twelve fields from introductions through the
second quarter. Readbacks disrupt timing, so measure speed separately.

The Locator package passed a separate Oregon–LSU pixel audit against
the Swizzle web build. The artwork digest, fifteen sampled 720p frames,
final image, 66,158,626,412 EE cycles and 2,912,512 generated stereo
frames matched. This compares scripted web replays only.

### BidRace replay and Monitor diagnostics

Two Oregon–LSU runs in headless Chrome on Apple M1 used the 720p player,
1× internal resolution and all three custom art groups. Fields 9840–17040
cover two minutes after a quick load. Each row represents one run.

| Sound setting | Browser updates/s | Whole seconds at 59+ | Rolling minimum | Time below 59 in rolling windows | Missing sound |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed 80 ms | 59.93 | 119/120 | 56 | 1049.07 ms | 102 ms |
| Automatic | 59.97 | 120/120 | 58 | 21.98 ms | 0 ms |

Both runs showed all 7,201 submitted fields and matched at the endpoint
with 83,871,041,131 EE cycles, 5,795,392 stereo frames, identical generated
PCM and identical final pixels. Generated PCM is measured before playback.
Of the 102 ms missing at the device in the fixed run, 85.33 ms was refill
time. Automatic ended at 160 ms. There is no guarantee of a 59 FPS floor.

Season probes now leave the audio selector untouched by default. Use a
clean profile for Automatic or set `PLAYABILITY_AUDIO_MS=80` for the
fixed control. The cadence report records the selected mode, final target
and active art groups. For older captures, the selector is unrecorded.
The rolling duration measures how long the preceding 1,000 ms contained
fewer than 59 updates, beginning after the first second. It is not a
measurement of time spent frozen. Monitor shows the corresponding
percentage at or above 59 under **Menu → Stats**.

The packaged Monitor repeat averaged 59.96 updates/s. All 120 whole
seconds met the target, with a rolling minimum of 58 and 71.91 ms below
target over 119,067.12 ms of rolling windows. The browser missed field
9953. Audio reported no missing samples, and the endpoint matched the
Automatic run above. A separate short quick load without the replay
script reached only 53 in its slowest rolling second.

### Settled quick-load transitions

In Automatic, the player watches the first 1,200 submitted fields after
the initial quick-load buffer settles. If sustained rendering gives way
to ten light fields with no control activity, the player can queue up
to ten fields once more. It stops building that queue when rendering
picks up, a player uses a control, the menu pauses play or 48 fields
have elapsed. Already queued fields still reach the screen. That can add
up to about 133 ms of input delay until they drain. A fixed sound setting
disables this feature. It is also disabled in a shared session.

The temporary producer target only rises from 160 to 200 ms once there
is at least 200 ms of audio ready during the initial fill. It returns
to 160 when the queue drops below 195 ms or when the transition ends.
The device continues playing at 48 kHz throughout.

The new `season-transition` browser replay leaves the controls alone
during play selection. It covers fields 9840–10740 of Oregon at LSU.
Apple M1, headless Chrome, 1280×720, 1× internal resolution, all three
art groups and Automatic buffering were used for each measurement.
Each run submitted 901 fields including the opening observation.

| Build | Updates/s | Rolling minimum | Time below 59 | Longest interval | Unobserved fields |
| --- | ---: | ---: | ---: | ---: | ---: |
| OnField | 59.64 | 54 | 1064.86 ms | 49.76 ms | 5 |
| Settled 1 | 59.93 | 58 | 3.99 ms | 33.21 ms | 1 |
| Settled 2 | 60.00 | 59 | 0 ms | 18.73 ms | 1 |
| Settled 3 | 60.00 | 59 | 0 ms | 18.74 ms | 0 |

All four runs reported zero missing audio. They matched at the endpoint
with 52,874,315,372 EE cycles, identical generated PCM across 750,336
stereo frames, and identical final pixels. These tests cover one scene
on one machine. They do not establish a sustained frame-rate floor.

Use `PLAYABILITY_PCM_DIGEST=1` when collecting both captures. Run the
cadence check on normal captures and the season baseline check on a
separate pair with `PLAYABILITY_CHECK_PIXELS=1`. For voice-enabled
replays with recorded announcements, `--verify-calls` alongside
`--season-baseline` checks caption text and completed speech events.

The separate pixel comparison matched twelve 720p samples including
fields 10480, 10482 and 10486, plus the artwork digest. A one-minute
active-play replay with scripted inputs showed all 3,601 submissions
and averaged 59.99 updates/s. All 60 whole seconds met the target.
The rolling minimum was 58, with 6.62 ms below the target across
59,014.14 ms of rolling windows. The final image, generated audio and
66,158,626,412 EE cycles matched the Cadence replay.

### Flowing playback checks

In the season player, starting on Automatic limits audio catch-up to
submissions under 4 ms. An explicit `PS2_WEB_CATCHUP_MS` still wins.
A quick-load drain below 120 ms temporarily lowers the audio producer
target from 160 to 120 ms, then returns through 140 ms as audio refills.
This leaves the worklet's playback rate and refill thresholds alone.

After quick-load recovery or repeated sound gaps, if the emulator has no
field in hand for twelve consecutive submissions with at least 150 ms
of queued audio, it may produce up to 16 ms more audio. This can add
delay. The allowance ends below 145 ms, on pause, on a buffer change
or when entering a shared session. The video queue stays at two fields
outside the existing temporary reserves.

The browser rechecks an empty render queue after up to 4 ms during
visible Automatic playback. A notification can still wake it sooner.
Pausing in the player, hiding the tab or selecting fixed audio restores
the longer idle wait. More frequent checks may use more CPU.

The browser probe now pairs each distinct field's animation timestamp
with its callback arrival. The report keeps elapsed wall time as the
rate measurement. The animation clock helps distinguish a late callback
from a missed refresh opportunity. Neither measures physical scanout.

The packaged Oregon at LSU replay used Apple M1, headless Chrome,
1280×720, 1× rendering, Automatic sound and the custom artwork pack.

| Two-minute replay | Updates/s | Full seconds at 59+ | Rolling minimum | Rolling time below 59 | Unobserved fields |
| --- | ---: | ---: | ---: | ---: | ---: |
| Monitor | 59.96 | 120/120 | 58 | 71.91 ms | 1 |
| Shorter wait trial | 59.98 | 120/120 | 58 | 32.75 ms | 0 |
| Flowing | 59.98 | 120/120 | 58 | 19.86 ms | 0 |

All three matched the final image, 83,871,041,131 EE cycles and 5,795,392
stereo frames. No missing audio was reported. Flowing had two animation
intervals above 25 ms, at fields 15168 and 16221. The 19.86 ms measures
the total span of rolling window start times below target. It does not
measure the duration of a screen freeze. Earlier trials before the shorter
wait dipped to 55 and 56. Timing varies across runs.

A separate quick-load transition matched Settled at all twelve sampled
720p fields, with identical mounted artwork digest, audio and EE cycles.
These comparisons use earlier web builds, and do not establish console
parity or a guaranteed 59 FPS floor.

### FarView uniform and playback checks

The 4,437-entry pack covers all four texture levels on the home and road
jerseys, helmets and pants for the 43 schools in the additional Power Four
set. The extra 361 entries share artwork across 430 uses. The GPU artwork
table now occupies 125.5 MiB. Existing equipment choices are unchanged.

Two Oregon at LSU replays ran at 1280 × 720 with 1× rendering, Automatic
audio and all three artwork groups on Apple M1 in headless Chrome. Each
averaged 59.97 observed updates per second. With the texture audit running
during startup, 119 of 120 full seconds reached 59 updates and the slowest
rolling second had 57. With the audit stopped, all 120 full seconds reached
59 and the slowest rolling second had 58. The longest interval in that run
was 33.5 ms. Both runs reported zero missing PCM and matched the prior
web build at the final image, CPU cycle count and generated audio digest.
These runs do not establish a sustained 59 FPS floor or console parity.

For a targeted visual check, the UCLA–TCU replay sampled 24 fields from
8,320 through 10,620 at intervals of 100. Ten changed. At the coin toss
(field 10,620), all 2,363 changed pixels were confined to the two UCLA
uniforms on the right of the screen. The stadium view at field 8,400 and
the TCU close-up at 9,600 matched the earlier pack.

### Rebound playback checks

A quick-load refill and the drain adjustment now use the same producer
offset. This prevents a fast refill from immediately resetting the
200 ms target to 160 ms on the same field. The transition can raise
that limit once. The next drain releases it even if audio rebounds.
Automatic sound rechecks the empty render queue after at most 2 ms
during quick-load recovery and scene monitoring, then 4 ms during
active play. This may cost more CPU during recovery. The packaged JS
uses the existing Wasm and a matching edit to the generated queue wait.
Run `node scripts/test_web_audio.mjs --built-html path/to/public/index.html`
to check both the packaged wait and the audio behavior.

On Apple M1 in headless Chrome, the 720p Oregon at LSU replay at 1×
with Automatic sound and 4,437 artwork keys averaged 59.97 distinct
browser updates/s. All 120 fixed seconds reached 59 updates, with zero
unobserved submissions or reported missing PCM. The rolling minimum
was 58. The observed gaps above 25 ms ended on fields 9948, 15149
and 16276. No field was in reserve at either end of those gaps.
The first gap ended with 103 ms of sound queued. The later two ended
with 175 and 178 ms queued. The counters alone cannot establish a cause.

The final image, 83,871,041,131 EE cycles and 5,795,392 stereo frames
matched FarView. Separate comparisons against TeamRun matched eight
drive and twelve transition canvas samples, both endpoint images,
the mounted artwork digest, both audio digests and CPU cycle counts.
These are comparisons between web builds. Original console parity
remains unverified.

Use `PLAYABILITY_FIELD_COSTS=1` with the browser replay probe and run
`python3 scripts/check_ncaa_display_probe.py CAPTURE --gameplay-cadence --require-59`.
The command writes gameplay-cadence.json even when the target fails.
The refresh_gaps list pairs callback and animation gaps above 25 ms
with producer lead, queued sound and changes in GPU and idle counters.
The strict check rejects incomplete presentation coverage, missing
artwork, the wrong resolution, absent or interrupted audio and any
rolling second below 59. Rebound failed the rolling minimum check.

### PadPath quick-load recovery

Automatic sound now starts a quick load with 85 ms queued instead of
105 ms. This changes the initial wait only. Steady PCM, the 48 kHz
worklet, fixed buffer modes and the 60 ms refill after starvation are
unchanged. A shorter initial wait gives less protection against a slow
transition.

During the 80 ms trial, the scene monitor expired with about 102 ms
queued. Immediately returning to a 160 ms producer target triggered
two catch-up submissions. The next fields arrived 3.94 and 0.08 ms
after fields 11130 and 11139. Neither preceding field was observed at
a browser refresh. The player now retains the lower producer target
when the monitor expires during a drain, stepping from 120 to 140 to
160 as queued sound recovers. Leaving Automatic, hiding the tab,
pausing or joining a shared session cancels the adjustment.

With field costs enabled, gameplay-cadence.json now lists unobserved
fields under submission_details, including producer lead, queued sound
and time to the next submission. The minimum queue is sampled on field
submission and can miss shorter drains between fields. Run the packaged
input and audio checks with the same --built-html argument.

The 85 ms trial with staged recovery observed all 7,201 submitted
fields at 720p and averaged 59.98 browser updates/s. The lowest sampled
queue was 94 ms. The rolling minimum was 58. This trial used the new
sound settings in the Rebound player before controller changes.

### RedZone voice and video checks

The packaged Oregon at LSU replay ran with the local Samantha voice in
headless Chrome on Apple M1 at 1280 × 720 and 1× scale. All 3,601
submitted fields were observed. The run averaged 59.99 updates/s
and reached 59 in 60 of 60 fixed seconds, with zero reported missing
PCM. A 32.42 ms interval ending on field 9944 took the rolling minimum
to 58. The strict cadence check failed. During the gap the producer had
zero fields ready, and queued audio fell from 69.33 to 64 ms.

Separate PadPath and RedZone runs with canvas readback and speech
enabled matched all 15 sampled fields, both captions, both completed
local voice calls, the mounted artwork digest, 66,158,626,412 EE cycles
and 2,912,512 generated stereo frames. These checks cover the game
audio and browser speech events separately. They do not compare the
mixed sound at the speakers or establish console parity.

To exercise scoring without changing a career or a disc, set
`NCAA_PLAYER_HTML` to the built index.html and `NCAA_MATCH_STATE`
to the private Oregon at LSU motion-possession checkpoint. Run
`node --test tests/ncaa_announcer_test.mjs`. The test changes only
a copy of the score records. A separate browser check using this
method completed five local voice lines, including the introductory
quarterbacks, a touchdown, an extra point, a field goal and the
restored score. Only the introductions and the 10-yard pass occurred
during the unmodified one-minute replay.

### KitTune quick-load and equipment checks

Automatic audio now waits for 95 ms of sound on a quick load, up from
85 ms. This adds 10 ms to the initial buffer. The regular startup and
60 ms refill thresholds stay unchanged. The Oregon at LSU replay ran
for two minutes in Chrome at 1280 × 720 with 1× internal rendering,
custom art and the optional announcer off.

| Build | Average updates/s | Full seconds at 59+ | Rolling minimum | Missing audio |
| --- | ---: | ---: | ---: | ---: |
| RoadMap | 59.98 | 120/120 | 58 | 0 ms |
| KitView | 59.97 | 119/120 | 55 | 52 ms |
| KitTune | 59.98 | 120/120 | 58 | 0 ms |

The KitTune run had three refresh intervals above 25 ms. All 7,201
submissions were observed. The final PNG and digest of 5,795,392
generated stereo frames matched both previous runs. The shorter
buffer also passed once, so this comparison cannot establish that the
extra 10 ms eliminates starvation or guarantees 59 updates every second.

Run `python3 scripts/check_ncaa_kit_coverage.py DISC.ISO PUBLIC/team-art.n11gz`
from the repository to check the guide against the private disc. The
audit covers 142 uniform slots for 70 schools, including 67 Power Four
schools. Across four texture levels per part, 568 jersey, 568 helmet and
496 pants sources resolved to custom entries. Alabama, Michigan,
Nebraska, Notre Dame, Ohio State, Oklahoma, Texas, USC and Washington
retain native pants. Registry matches do not establish visual accuracy.

### Varsity uniform coverage

The compact registry now contains 4,485 texture keys. The 48 new keys
cover 12 full-size pants sources and their three smaller levels. All
4,437 previous entries kept their source and replacement pixels and all
76 alternate choices retained their mappings. The table occupies 127.5
MiB of the 128 MiB budget. These counts describe the packed data.

Run the following check with the US disc and logo library to verify that
the game can resolve all 1,704 material uses across the 142 guide slots.
The check compares all 72 new pants uses with freshly generated artwork.
The 568 jersey, 568 helmet and 568 pants matches include shared textures.
They do not establish that each design matches a particular game-day photo.

```sh
python3 scripts/check_ncaa_kit_coverage.py games/ncaa11/disc.iso PUBLIC/team-art.n11gz --verify-legs assets/hd/logo-library --require-complete
```

The private USC replay uses the usfaway checkpoint and card. Compare
`season-usc` at field 7,800 with `PLAYABILITY_PCM_DIGEST=1`. At 1280 × 720
the new gold pants changed the USC entrance frame. Both builds generated
the same 593,408 stereo frames. Repeating each capture with the audio
digest off produced identical images for that build.

The two-minute Oregon at LSU test mounted all 4,485 keys at 1280 × 720
with 1× internal rendering and optional announcing off. All 120 full
seconds reached 59 updates, with a 59.98 average, a rolling minimum of
58 and three refresh intervals longer than 25 ms. No missing PCM or
unobserved submissions were reported. The final PNG and digest of
5,795,392 generated stereo frames matched KitTune. This test does not
establish an uninterrupted 59 FPS floor.

### SyncRun timing and roster audit

The 720p Chrome and Metal probe now logs repeated browser animation
callbacks and the output sample rate. Two 120-second Oregon at LSU
quick loads averaged 59.99 distinct updates per second. Both delivered
at least 59 in all 120 fixed seconds, with no missing audio or unseen
submissions. Both repeated one refresh near field 9950, taking the rolling
minimum to 58. The strict rolling check failed. An earlier build also
replaced one submitted field before the browser observed it.

The two playback settings matched on 12 sampled images, 750,336 generated
stereo frames and the final EE count during a 15-second transition.
With image readback enabled, the 60 Hz run reported 57.28 ms of missing
sound and a rolling minimum of 52. Original speed reported no missing
sound and a minimum of 59. These are individual observations.

From a cold boot with 8,156 opening players, Tulane at LSU reached
field 16,200. During gameplay from field 7,200 onward the browser
observed 9,001 distinct fields, averaging 60.00 per second with a rolling
minimum of 59. The longest interval was 19.43 ms. No missing audio was
reported. The 12,972,959 generated stereo frames, command counts and
final image matched two earlier 2026 roster runs. The original roster
reference has different command counts and audio. These checks do not
establish parity with a physical console.

### MicRoom voice and original-roster checks

Two 720p Oregon at LSU replays covered 3,600 field intervals each. With the
local announcer on, the first averaged 59.99 updates/s and dipped to 58.
With a local voice preview at 50% before kickoff, the next averaged 60.00
and held 59 in every rolling second. The browser reported voice start
and end events for the preview, introductions and pass. Both runs matched
on the final image, EE count and all 2,912,512 generated stereo frames.
Neither reported missing sound. This does not test speaker output or
establish a performance benefit from previewing a voice.

With opening rosters disabled, a cold Tulane at LSU run matched the
independent audio reference across 12,972,959 stereo frames. DMA, GIF and
VIF command counts also matched. The strict check failed at 79,705,866,244
EE cycles, two above the reference. Gameplay averaged 59.92 updates/s,
with a minimum of 56 and seven unobserved submissions.

For a disk-constrained replay, serve a test directory with the matching
checkpoints and card using `scripts/serve.py`. Run
`python3 scripts/probe_ncaa_season.py URL ISO NEW_DIRECTORY season-extended`.
The probe holds the image and compressed report in memory until its
temporary Chrome profile closes. Set `PLAYABILITY_ANNOUNCER=voice` and
`PLAYABILITY_VOICE_PREVIEW=1` to check local synthesis before kickoff.

### Pace quick-load timing

Automatic buffering can temporarily prepare 14 fields after a quick load.
The normal limit is two. This adds up to 200 ms of control latency for
about 2.5 seconds, up to 67 ms more than True720. The short transition
reserve can also activate later during a quiet scene. Choose a fixed
buffer before loading to keep the two-field limit. Disc startup is unchanged.

The automatic quick-load sound prebuffer is 85 ms. The highest temporary
producer threshold is 310 ms, leaving room for another field in the
341 ms audio ring. During recovery the producer target steps from 120
to 128 ms at 95 ms queued, then to 140 and 160 ms as the queue fills.

On the Oregon at LSU 720p replay, a 12-field trial still repeated a refresh.
A 14-field trial with sound starting at 70 ms missed three submissions.
Two 7,200-interval trials with the 85 ms start and staged recovery
averaged 60.00 observed updates per second. Each held 59 in every rolling
second, with no unobserved submissions or missing PCM. Both matched the
True720 final image, 83,871,041,131 EE cycles and 5,795,392 generated stereo
frames. These quick-load results cover one matchup on one machine.

The packaged Pace replay averaged 59.99 updates per second. Every fixed
second reached 59, but the rolling minimum fell to 58. The browser repeated
one refresh between fields 15,380 and 15,381. Submission took 38.1 ms and
arrived 1.99 ms after that refresh. The producer still had two fields
ready and sound had 90 ms queued. Increasing the quick-load reserve would
add input delay without addressing this late presentation. The run had
zero missing PCM frames, underruns or unobserved submissions. A sustained
59 in every rolling second remains unverified.

### Drive quick-load recovery

With the runtime fully relinked, the first replay reached 57 in its
worst rolling second. At field 9,934 the queue still held 162 ms of sound.
The next submission followed 0.13 ms later and the browser missed one
field. After the queue has reached 200 ms, Drive returns to the normal
160 ms target as it drains through 180 ms. This gives the renderer time
to switch before audio catch-up can bypass a refresh.

The subsequent 7,200-interval Oregon at LSU replay averaged 60.00 at
1280×720 with custom artwork. Its rolling minimum was 59 with no missed
submissions, repeated callbacks, underruns or missing PCM. The lowest
sound queue was 95.33 ms. Final pixels, sound digest and EE cycles matched
True720. This is a single passing replay on Apple Metal. It does not
establish a performance floor for other drives, machines or game modes.

### Three-minute Oregon at LSU replay

Use `season-three-minute` with `scripts/probe_ncaa_season.py` for fields
9,840 through 20,640. Run `scripts/check_ncaa_display_probe.py DIRECTORY
--gameplay-cadence --require-59` on each capture. Use `--season-baseline
OTHER_DIRECTORY` separately to compare the final image, CPU cycle count
and generated PCM. Set `PLAYABILITY_CHECK_PIXELS=1` for both captures to
compare intermediate images too. Pixel readbacks can affect cadence.

Two Kit2026 trials on Apple Metal loaded all 4,509 texture keys at
1280×720. The first averaged 60.00 updates per second with a rolling
minimum of 59. The repeat averaged 59.99 with a minimum of 58. Between
fields 9,945 and 9,946 the browser repeated a refresh while the producer
had no fields ready in advance. The audio queue fell from 95 to 77 ms.
Neither run missed a submission or reported missing PCM or an underrun.
The final image, 101,583,455,852 EE cycles and 8,678,272 stereo frames
matched. This checks repeatability on one matchup. The repeat failed
the rolling minimum, and neither trial directly measures console parity.

### Fly-26 worker cache

For a selected US disc, the browser shares completed lineup and speech
cache blocks with the emulation worker. Each entry covers one aligned
256 KiB chunk. A miss takes the ordinary asynchronous read path. The
worker receives references to the same shared storage, never a second
copy of the entire cache. Set `?PS2_WORKER_CACHE=0` to compare with the
browser-only cache. Explicit `PS2_LOCAL_DISC=0` also disables worker
delivery. The experimental direct file reader still requires
`PS2_LOCAL_DISC=1`.

In a diagnostic drive on Apple Metal, 15 demand reads took 1.82 ms
total on the worker. The first test missed field 9,840 while sound
was filling. Fly-26 lowers the producer threshold during initial fill
on cached quick loads. It keeps the normal worklet buffer and respects
manual audio settings.

With all 4,509 keys at 1280×720, the three-minute Oregon at LSU replay
averaged 60.00 updates/s, minimum 59. All 10,801 fields were observed.
The final image, emulated cycles and generated audio matched Kit2026.
A separate cold start loaded 8,156 opening players. It averaged 59.98
with a minimum of 56 across startup and gameplay. The gameplay portion
averaged 59.99 with a minimum of 58. All 9,001 gameplay fields were
observed. The longest gameplay interval was 43.85 ms at fields 16,198
to 16,199, despite 17.06 ms between submissions. The final image,
79,705,866,242 cycles and 12,972,959 generated stereo frames matched
the prior Booth capture. No missing PCM or underruns were reported in
either run. The fresh launch failed the rolling minimum.

### Hit-26 cold startup

With Automatic sound and the shared worker cache, a cold start now reads
six extra 256 KiB blocks (1.5 MiB) for initialization. The player waits
before presenting its first frame until the emulation reaches field four
or a 48 ms deadline expires. A browser scheduling delay can extend the
last timer. This is a one-time wait. The normal queue limit returns
before presentation, including on error. The wait is skipped on startup
quick saves, with fixed audio settings or without cached boot data.

Run `scripts/probe_ncaa_season.py URL ISO NEW_DIRECTORY season-offense`
for the recorded reference test. Append `--live-audio-only` for a separate
timing run that plays sound without exporting a WAV. Both use the strict
rolling-second and audio checks. Only recorded runs can verify PCM
digests. The reference test still includes all frames through shutdown.

In headless Chrome on Apple Metal, both Tulane at LSU runs used 1280×720,
4,509 artwork keys and 8,156 opening players. The live-only run averaged
60.00 with at least 59 updates in every rolling second from field 1
through 16,200. The recorded run also averaged 60.00 but reached 58 in
its slowest second. Its longest gameplay interval was 35.56 ms between
fields 16,198 and 16,199, near the final WAV write. Neither run reported
missing submissions, repeated callbacks, missing PCM or audio underruns.
Both matched the prior Fly-26 recorded screenshot and 79,705,866,242 EE
cycles. All 12,972,959 stereo frames matched between recorded builds.
A separate Fly-26 run without WAV output ended one EE cycle earlier.
These are individual test results and do not guarantee performance
through a full game or establish hardware parity.

### Talk26 replay checks

These results apply to the local Talk26 ZIP with SHA-256
`ce5577a5a4c0ec528567efec123acbc4db52580d07967236fc065c86223232d7`.
The tests used Chrome on Apple Metal, 1280×720 output, 1× internal rendering,
automatic buffering and 60 Hz playback. All three art groups were enabled
with 4,509 texture keys. The optional stadium voice was off.

| Replay | Observed / submitted | Updates/s | Lowest rolling second | Reported audio gaps |
| --- | ---: | ---: | ---: | ---: |
| Startup from disc | 2,400 / 2,400 | 60.01 | 59 | 0 |
| Oregon at LSU, three minutes | 10,801 / 10,801 | 60.00 | 59 | 0 |
| Tulane at LSU, 2026 roster, recorded | 16,200 / 16,200 | 59.99 | 58 | 0 |
| Tulane at LSU, disc roster, recorded | 16,194 / 16,200 | 59.97 | 55 | 0 |
| Tulane at LSU, 2026 roster, live sound | 16,200 / 16,200 | 60.00 | 57 | 0 |
| Tulane at LSU, 2026 roster, live sound repeat | 16,200 / 16,200 | 60.00 | 58 | 0 |

The startup replay matched the native endpoint at 11,808,276,482 EE cycles,
the DMA, GIF and VIF command counts, and all 1,921,919 stereo frames of
the independent SPU2 reference. The three-minute replay matched an earlier
Fly-26 browser WAV across 8,678,272 stereo frames. In a separate transition
test, 12 sampled canvas images and the WAV matched the SyncRun browser
capture even though the mounted art packs had different hashes. That
comparison only covers those frames. These checks do not establish
console-wide audiovisual parity or a frame-rate floor across full games.

For a fresh trial on a server with the matching card and US disc, run
`scripts/probe_ncaa_season.py` with the server URL, disc path, a new
output directory, then `season-reset --verify-reset --summary-only`.
Use `season-offense` in place of `season-reset` for a longer test that
checks all 136 player slots at Tulane and LSU. The reference check runs
before the frame-rate check, so a cadence failure still leaves the audio
and command-count results. Omit `--summary-only` to keep the image and
report needed for later pixel comparisons.

The Tulane tests start from reset. The two unrecorded runs verified
136 names, positions and jersey numbers each. The first repeated field
10,357 twice before field 10,358 arrived. The repeat held 59 throughout
gameplay (fields 7,200–16,200). The browser skipped one refresh before
kickoff between fields 4,364 and 4,365. Submissions were 16.60 ms apart
and the animation callbacks were 33.33 ms apart. This fails the rolling
minimum for the entire replay, even though all fixed seconds passed.
The new held-field log samples producer lead, pending browser
acknowledgement and queued audio only on repeated refresh callbacks.

For the original roster control, set `PLAYABILITY_STOCK_ROSTER=1` with
`season-offense --verify-reset`. All 12,972,959 stereo frames and DMA,
GIF and VIF counts matched the reference. The clock finished two EE cycles
late. With 2026 names enabled, both recorded runs ended one EE cycle early.
The second recording had the same raw audio hash as earlier 2026 runs.
Its command counts and audio differed from the disc-roster reference.
Keep both results separate. Use `--live-audio-only` without `--verify-reset`
for normal playback without the final diagnostic WAV write.
