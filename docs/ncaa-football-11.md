# NCAA Football 11 audit and web port plan

Initial audit: November 14, 2026. Implementation recheck: November 15, 2026.
Target: the local USA PS2 disc, `SLUS_219.32`.

Implementation has started. See the [current status and offline completion
matrix](ncaa-football-11-status.md) for build results, fixes and remaining work.
The active objective covers every offline mode; the exhibition milestone below
is the first stage. Build-tool limitations described in the initial audit have
since been resolved.

The recompiler now builds and runs this game natively and in the browser.
CPU-versus-CPU exhibitions complete all four quarters, show final statistics
and the box score, and exit to the main menu in both builds. The initial sound
driver RPC, text-section discovery and card-write problems have been addressed.
The browser also completes a two-player Arkansas–LSU Rivalry match, 2–0,
using keyboard player one and a virtual gamepad for player two. Its trophy
presentation, final statistics, confirmed exit and changed-profile save work.
A snapshot-free browser boot restores the exact saved card from IndexedDB and
displays both the Arkansas victory patch and dated Golden Boot trophy.
Physical gamepads and broader manual controls still need verification.
The enlarged trophy view exposed stale GS readback bytes in the browser.
Queued reads now return current VRAM contents; a fresh browser boot renders
the trophy and its rotation correctly, with texture/palette bytes matching
the native reference. The status document records the regression and evidence.
The remaining priorities are complete human controls and mode-specific
progression/save checks, dynamically loaded code coverage, and sustained browser
performance and audio. The exhibition milestone does not establish full offline
playability; the current status document tracks the evidence for each mode.

## Verified disc and workspace facts

The disc directory, executable headers, section table and standalone IRX import
tables were read directly from the image without modifying or extracting it.

| Item | Observed value |
| --- | --- |
| Image | `NCAA Football 11 (USA).iso` |
| Size | 2,369,945,600 bytes, approximately 2.21 GiB |
| Boot file | `cdrom0:\SLUS_219.32;1` |
| SYSTEM.CNF settings | `VER = 1.00`, `VMODE = NTSC` |
| Boot executable | Little endian ELF32, MIPS, 5,758,608 bytes |
| Entry point | `0x001F0488` |
| Load layout | One read/write/execute PT_LOAD at `0x00100000`; 5,694,153 file bytes and 6,347,600 memory bytes |
| Executable fingerprint | SHA-256 `cc516371eba116f2e3fc39760980814b5be807ef828a3d4cca525349b87b9cdb` |
| Patch identifier | `D76FD1A7`, using the XOR algorithm in `scripts/pnach.py`; this is not the ISO checksum |
| Disc contents | 81 files, including 10 standalone IRX modules and two copies of `IOPRP300.IMG` |
| Port artifacts at initial audit | No `games/`, `generated/`, `build/`, `tools/` or `third_party/` directories; these have since been created locally |
| Source history | This directory has no `.git`; it is an extracted source tree |

The boot ELF has three sections named `.text`, occupying these half-open ranges:

- `0x00125700` to `0x001C32E8`.
- `0x001C3300` to `0x001F0460`.
- `0x001F0480` to `0x005B7774`.

It also contains `.vutext` and DVP overlay sections. Those names alone do not
establish EE code overlays. There is no separate executable PT_LOAD with zero
file bytes, so `scripts/windows.py` will not automatically discover an EE code
window from this header. Code loaded later must be investigated if observed.

## Initial audit findings and resolution

### Build prerequisites

The recheck finds Apple Clang 21 and the macOS 26.5 SDK under
`/Library/Developer/CommandLineTools`; `xcode-select -p` and `xcrun --find clang`
both succeed. No Apple-tools installation is needed. The local project
toolchain supplies Bash 5.2, CMake 3.31.6, Ninja 1.11.1, Python, wgpu-native
29.0.1.1 and Emscripten 6.0.11. Native Metal and browser WebGPU builds run on
the M1, and Chrome's required features have been exercised in the local probes.

Use `tools/bin` and `tools/bash/bin` first on PATH for the supplied build
commands: `port.sh` needs modern Bash for `${source_path,,}`. SDL2 is needed
for a native interactive window; headless gameplay probes use Metal without
that window. Keep the pinned SDK unless a reproduced toolchain problem
requires changing it.

### Sound driver RPC imports

The disc's `SYSTEM/SNDDRV.IRX` imports `sifcmd` ordinals 20 and 21. These are
`sceSifGetNextRequest` and `sceSifExecRequest`, as defined by the
[ps2sdk import table](https://github.com/ps2dev/ps2sdk/blob/master/iop/system/sifcmd/include/sifcmd.h).
The original `runtime/src/iop/sif.cpp` registered queue setup, RPC loop and related functions,
but did not register those two imports. Unless a guest module supplied the
library, `runtime/src/iop/kernel.cpp` resolves missing imports to a diagnostic
handler that returns zero.

Tracing subsequently confirmed these calls block sound initialization. Both
imports are now implemented using the existing server/queue model, including
sleeping-driver wakeups and handlers that yield before returning. The synthetic
IRX regression verifies reply delivery and caller return, and the game advances
past the original sound wait. Sustained browser audio remains a separate open
validation item.

The standalone module scan also found imports implemented through generic
stubs: MCMAN uses `ioman` 20/21, currently returning -1, and `secrman` 4/5,
currently returning zero. Their presence does not establish a save failure;
exercise card initialization and actual saves before deciding to change them.
Modules inside `ALLIRX.QIX` and the reboot images were not fully audited.

### Multiple text sections

The original `recomp/elf.cpp` assigned `image.text_` for each `.text` section, leaving only
the last range. `recomp/analysis.cpp` uses that range together with already
discovered code to bound speculative function discovery. Earlier sections may
therefore be underexplored until direct calls or explicit entries expose them.
The executable segment still covers all three sections, so this is not proof
that those sections cannot run.

The loader now retains a combined bound over nonempty EE `.text` sections and
excludes VU microcode. The synthetic repeated-section fixture fails against the
original loader and passes with the fix; existing analysis and fallthrough
regressions also pass.

### Exploration can finish without proving gameplay

`scripts/port.sh` tolerates runner failures and ends discovery when it finds no
new entries or code-window captures. Its default Start/Cross sequence and
3,600-frame runs can stop in a menu, on a fault or before a stadium loads.
A completed script is a build result, not a compatibility result.

Use a recorded NCAA-specific menu route, screenshots and log checks. Preserve
each exploration round's results: the current script overwrites its main log.
Classify the halt reason, missing imports, missing entries and visible progress
before accepting a milestone. Add a tooling check if exploration reporting is
changed; do not make one game's menu script a universal success criterion.

### Runtime coverage to verify

| Area | Existing support | NCAA 11 verification needed |
| --- | --- | --- |
| Main CPU | EE static recompilation, missing-entry collection and interpreter fallback | Menu, stadium, replay and mode transitions; dynamically loaded code if observed |
| Vector units and graphics | VU execution/compilation, WebGPU GS renderer, software reference | Players, field markings, crowd, uniforms, HUD, lighting and replays |
| IOP and audio | Guest IRX execution, SIF, disc DMA, SPU2 and AudioWorklet | IOP reboot, SNDDRV RPC, menu music, commentary, crowd and effects |
| Disc streaming | ISO sectors, HTTP Range reads and a browser chunk cache | Stadium loading and concurrent sound/commentary streaming |
| Controllers | Two ports, both sticks, buttons, pressure and rumble | Receiver selection, passing, kicking, defensive controls and second player |
| Memory card | Guest card protocol, browser persistence and import/export | Profile, roster and dynasty saves surviving a browser restart |

The disc includes PADMAN, MTAPMAN, SIO2MAN, MCMAN, MCSERV, LIBSD, SNDDRV,
USBD and keyboard drivers. Existing USB hardware handling provides basic OHCI
register behavior; full peripheral behavior is not established. Verify boot
with no USB peripherals or multitap attached. Current host and SIO2 controller
arrays have two entries, so more than two players requires additional work.

Speech and sound archives are large: `SPCHDATA.DAT` is 631,087,104 bytes and
`SOUNDDAT.DAT` is 540,166,144 bytes. This makes streaming a useful early test,
but does not imply those archives must be unpacked or converted. Let the
guest read its own formats until a specific unsupported operation is observed.

## Reference projects and reuse decisions

Use [awest813/DMC-Recomp](https://github.com/awest813/DMC-Recomp) as the closest
external reference: it shares this PS2 recompiler/runtime layout. The source
comparison used commit `6e97a140d7ddf0d219adee629eeccacb367ff915`; the relevant
browser, card, ELF and SIF files were also checked at that pinned revision.
Its [handoff](https://github.com/awest813/DMC-Recomp/blob/6e97a140d7ddf0d219adee629eeccacb367ff915/HANDOFF.md)
reports boot through Mission 1, while explicitly leaving combat and the first
formatted-card game save untested. Treat those as separate milestones in NCAA.

God of War II is already a supported bring-up path in this project's upstream,
rather than a separate engine to import. Its
[bring-up account](https://github.com/snuri00/ps2-web-recomp#a-second-game)
connects silence to IOP timers, memory corruption to a translation-unit branch
boundary, and bad geometry to VU clip timing. These are useful diagnostic
categories, not evidence that NCAA has the same faults. The local tree already
contains hard timers, boundary-aware code generation, DMA support and a VU
regression specifically covering the God of War II CLIP/MTIR/FCGET sequence.

Also use the PSP God of War project's
[debugging guide](https://github.com/snuri00/psp-web-recomp/blob/main/docs/internals.md)
for scripted native runs, audio capture, thread-wait diagnostics and targeted
graphics inspection. PSP GE, VFPU, kernel calls and audio codecs differ from
PS2 hardware; carry over the debugging method rather than their implementation.

### Changes worth adapting from DMC

The comparison below records the original audit, before the local fixes.
Staged card writes, worklet buffering/recovery, focus release and browser
probes have since been implemented and tested; they are not pending imports.
Timing accuracy and the optional local-ISO launcher remain separate work.

| Priority | Reference and local comparison | NCAA action and verification |
| --- | --- | --- |
| Before accepting saves | DMC stages card writes and keeps failed writes pending. Local `sio2.cpp` clears `dirty` before opening a truncating output stream. | Adapt staged replacement, error checks, retry and orderly-exit flushing. Test failed open/write/replace, preservation of the previous card, successful retry and fresh-process reads before using valuable dynasty saves. |
| Browser gameplay | DMC's worklet waits for 60 ms of audio and fades starvation/recovery over 5 ms. The local worklet immediately consumes incoming samples and decays the last sample when empty. | Adapt the buffering policy and its deterministic worklet tests; measure latency and listen to commentary across startup, stadium loads and resume. Keep emulated SPU2 samples separate from output-device buffering. |
| Controls | DMC clears browser input on focus loss and suppresses controls while its panels are open. The local keyboard handlers retain a set of held keys without a blur handler. | Neutralize buttons and sticks on blur, panel entry and relevant visibility changes; verify held sprint, pass and stick inputs release and recover correctly. |
| Regression tooling | DMC has a CDP browser probe, actual-worklet tests and game-specific scripted cases. | Adapt the harness to NCAA's page and routes, launch an isolated Chrome profile on macOS, and fail on console exceptions, halts or stalled progression. Record images, sound and per-worker timings. |
| Timing and audio accuracy | DMC documents rational video deadlines, audio-clock correction and additional SPU2 interpolation/routing work. | Compare against local timing/mixer behavior after baseline gameplay works. Isolate host pacing from emulated video timing; import only changes supported by a reproduced discrepancy and focused tests. |
| Optional browser launcher | DMC reads a selected local ISO through bounded Blob slices and a service-worker bridge. | After localhost gameplay works, adapt selection to `SLUS_219.32`, verify the executable fingerprint/revision, and test worker restart and disc-session cleanup. Keep the 2.21 GiB ISO out of whole-file memory loads. |

Specific source references for these adaptations:

- [Card persistence](https://github.com/awest813/DMC-Recomp/blob/6e97a140d7ddf0d219adee629eeccacb367ff915/runtime/src/iop/sio2.cpp)
  and [native session policy](https://github.com/awest813/DMC-Recomp/blob/6e97a140d7ddf0d219adee629eeccacb367ff915/docs/NATIVE_STABILITY.md).
- [Browser worklet and input](https://github.com/awest813/DMC-Recomp/blob/6e97a140d7ddf0d219adee629eeccacb367ff915/web/shell.html),
  [worklet tests](https://github.com/awest813/DMC-Recomp/blob/main/scripts/test_web_audio.mjs)
  and [audio accuracy notes](https://github.com/awest813/DMC-Recomp/blob/main/docs/AUDIO_ACCURACY.md).
- [Browser probe](https://github.com/awest813/DMC-Recomp/blob/main/scripts/webprobe.mjs),
  [bounded ISO reads](https://github.com/awest813/DMC-Recomp/blob/main/web/pages/files.mjs)
  and [range/ISO tests](https://github.com/awest813/DMC-Recomp/blob/main/scripts/test_pages.mjs).

The browser launcher is an optional local-input improvement. Its hosting and
release configuration is project-specific; decide NCAA distribution separately
under this repository's artifact policy.

### Changes to retain or implement separately

- The inspected DMC
  [SIF implementation](https://github.com/awest813/DMC-Recomp/blob/6e97a140d7ddf0d219adee629eeccacb367ff915/runtime/src/iop/sif.cpp)
  also lacks `sifcmd` 20/21. It supplies no ready-made fix for NCAA's sound driver.
- Its [ELF loader](https://github.com/awest813/DMC-Recomp/blob/6e97a140d7ddf0d219adee629eeccacb367ff915/recomp/elf.cpp)
  also replaces the stored range on each `.text` section. Keep the dedicated
  multiple-section regression and discovery work in this plan.
- The local tree already has VU0 macro arithmetic flag updates and scratchpad
  interleave DMA, which DMC describes as bring-up fixes. Compare semantics and
  tests before importing anything; feature presence alone does not prove
  complete equivalence.
- Preserve the local VU pipeline's four-cycle CLIP visibility with stall
  accounting. The older God of War narrative describes instruction spacing;
  changing the current implementation to an unconditional three-cycle delay
  would discard the distinction tested in `scripts/test_vu_codegen.py`.
- DMC's documented snapshots use version 5; this fork uses version 7 with its
  own compatibility rules. Import persistence improvements around the existing
  serializer. Do not transplant its state layout or renumber this fork's states.

### Reference work in the first implementation batch

After tools work, establish the existing synthetic baseline and run
`python3 scripts/test_vu_codegen.py` with a suitable compiler and Node. Add
the multiple-text discovery fixture and exercise the reached sound RPC path.
Adapt card-write reliability with failure tests before validating game saves.
Then adapt the browser probe and worklet tests alongside browser bring-up.
Add NCAA checkpoints at title, team selection, kickoff, scrimmage, replay and
results; checkpoint identity and expected actions must come from NCAA runs.

For geometry faults, compare recorded VU programs across execution paths and
inspect the first corrupted output or memory write before changing the GS.
For silence, follow module initialization, RPC completion, timer callbacks,
SPU2 output and finally the host audio queue. Use the existing `PS2_WATCH`,
`PS2_TRACE_DMA`, `PS2_TRACE_SPU2` and `PS2_DUMP_AUDIO` hooks selectively.

## Implementation milestones

| Order | Work | Exit criterion |
| --- | --- | --- |
| 0 | Prepare the Mac toolchain; retain this archive and establish version control before code changes | Compiler `<format>` probe, Python, Bash, CMake, Ninja and Node work; native tools, existing synthetic regressions and native/Wasm VU tests pass |
| 1 | Exercise and repair text-section discovery; translate the unpatched ELF and start native exploration | Earlier text ranges are handled correctly; executable loads; the first runtime blocker is reproducible |
| 2 | Reach title, card/profile prompts, main menu and exhibition selection; address reached IOP/SIF gaps | Repeatable input route reaches team and stadium selection with legible frames and responsive controls |
| 3 | Load a stadium, collect VU programs and complete a short-quarter exhibition | Kickoff, running, passing, defense, scoring, replay, halftime and final results work with sound; return to menu and start a second game |
| 4 | Build Wasm, adapt the DMC browser probe and audio recovery, and repeat the same route in Chrome over localhost | Feature probes and worklet tests pass; browser exhibition completes without a runtime halt or sustained audio starvation; focus changes release held controls |
| 5 | Apply verified persistence improvements and validate durable saves, dynasty and two-player controls | Failed card writes preserve the previous file and retry; profile/roster/dynasty saves reload after browser restart; dynasty advances a week; two gamepads can finish an exhibition |
| 6 | Profile, broaden coverage and document supported configurations | Repeatable performance report and compatibility matrix; known issues recorded; native and browser regressions pass |

These were the initial feasibility gates. Builds, stadium play, sound-driver
initialization, short CPU exhibitions and several save round trips now work.
Continue with complete human controls, the remaining mode-specific progression
and persistence cases, local multiplayer, then sustained performance/audio
validation. Use the current completion matrix to track these overlapping gates;
do not mark an entire milestone complete from its CPU exhibition alone.

## Rechecked priorities: November 15, 2026

The toolchain is operational. Prioritize missing game behavior and measured
browser limitations rather than repeating installation or boot bring-up.

| Order | Remaining work | Required evidence |
| --- | --- | --- |
| 1 | Complete manual controls and standalone-drill verification | Successful passing/catching, kicking and defensive actions; repeat the established sixteen drill result/exit/restart paths in the browser; a qualifying record saved and reloaded through the game |
| 2 | Complete offline progression | Played Dynasty and Road to Glory games plus their management/events; complete Mascot challenges and unlocks; full Family Play, Points Pursuit and remaining player-controlled match variants |
| 3 | Finish feature inventory and persistence | Editors, rosters, playbooks, remaining My NCAA/Extras screens and applicable local multiplayer; changes survive normal save and a fresh browser boot |
| 4 | Validate browser reliability and speed | At least ten minutes of representative stadium play on the named M1/Chrome setup, without competing probes; report simulation speed, frame times, streaming and audio starvation; exercise pause/resume and focus transitions |
| 5 | Resolve coverage gaps and prepare supported configurations | Record newly reached EE/VU code, preserve correct interpreter fallback, compare graphics/gameplay with a console or configured PCSX2 reference, and publish an evidence-based compatibility matrix |

The latest inspected offensive Pass Skeleton attempt reaches its ten-rep
result at 1,015 points. Its actual Varsity leaderboard cutoff is 2,815, so
this does not yet supply a qualifying-record persistence case. Offensive
Oklahoma and Rushing Attack now complete ten manually started reps, finish
with three touchdowns and 200 points respectively, exit to Game Modes and
restart at zero. Pocket Presence's full-timer neutral comparison finishes at
−375; a separate avoidance-input attempt ends early after an out-of-pocket
penalty. Successful control outcomes and qualifying records remain open.
See the status matrix for the
precise per-mode evidence and private probe locations.

Further checks now cover result/end-menu, confirmed exit and restart for all
sixteen standalone drills. New results include Option Attack −90, WR/RB
Catching −500, Route Running −1,050, Punt Return −200 and Passing Distance
242. The distance scoring capture shows an accuracy bonus of 100. Several
attempts use automatic actions or unsuccessful techniques; these results do
not close complete manual controls, qualifying records or browser coverage.
The subsequent five manually sprinted/thrown distance attempts finish at
3,859, with accuracy bonuses, below the 5,433 qualifying cutoff.

Road to Glory's first college match now finishes Northwestern 14–3 Vanderbilt
in the native build. The created quarterback plays early possessions, then
an in-game concussion leads to backup-quarterback simulation. Final player
stats, box score, normal exit and the August 30 career save work. The browser
loads that save, plays college practice and writes the changed career through
the normal save prompt. A fresh page with no card import, machine snapshot
or forced flush restores the exact browser-written card and the completed
practice flag. Full browser college matches and later career progression
remain open.

The feature audit also verifies native save/fresh-load paths for an edited
created player, a created school and an edited profile sign. Remaining editor
actions, custom-school use in games, browser editor persistence, challenge
unlocks and sustained stadium performance/audio still require validation.

The initial scope is a private local desktop port at native resolution and
original aspect ratio. Higher resolutions, widescreen patches, mobile host
support, multitap and remote play follow the stable core. The repository's
WebRTC feature streams a host session and forwards input; it does not establish
support for the game's original online services.

## Initial commands after toolchain setup

The original bring-up sequence is retained below. Run from this source directory
with modern Bash on PATH. For the tested local build paths and gameplay probes,
use the current status document and `tests/README.md`.

```bash
cmake -S . -B build/audit-tests -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DPS2_BUILD_TESTS=ON
cmake --build build/audit-tests
ctest --test-dir build/audit-tests --output-on-failure
python3 tests/analysis_tailcall.py --recompiler build/audit-tests/eerecomp
python3 tests/elf_bss.py --recompiler build/audit-tests/eerecomp
python3 tests/codegen_fallthrough.py --recompiler build/audit-tests/eerecomp

bash scripts/port.sh ncaa11 "NCAA Football 11 (USA).iso" \
  --native-only --quick --frames 1800 --rounds 8

build/native-ncaa11/ps2run games/ncaa11/disc/SLUS_219.32 \
  --disc games/ncaa11/disc.iso --ntsc --window \
  --memcard games/ncaa11/play.ps2
```

Keep the first exploration short to identify startup blockers; extend the run
and replace default inputs after inspecting `games/ncaa11/explore.log` and
`games/ncaa11/shots`. Use `--trace-iop`, `--trace-iop-hle`, `--trace-syscalls`
and `--trace-threads` selectively on direct native runs. Preserve the original
disc and boot executable. Start without patches to retain a useful baseline.

After successful native exploration, the browser build and server commands are:

```bash
bash scripts/port.sh ncaa11 "NCAA Football 11 (USA).iso" --no-explore
python3 scripts/serve.py build/web-ncaa11 games/ncaa11/disc.iso \
  --game games/ncaa11
```

Open `http://localhost:8620/`. The browser records additional code misses and VU
programs for the next build. Rebuilding without `--quick` restores the default
native optimization setting. Continue native recordings as well if code is
loaded dynamically; browser entry collection alone is not proof that all
overlay images have been captured.

## Acceptance and validation

- Compare the same disc, settings and gameplay situations with a trusted PS2
  reference such as a console or PCSX2. Record its version and settings.
- Inspect captured frames at menu, kickoff, scrimmage, replay, halftime and
  results. A nonblank canvas or increasing frame counter is insufficient.
- Record NTSC mode selection. Native diagnostics can force `--ntsc`; browser
  timing follows the game's GS configuration. Measure simulation speed as well
  as displayed frames; do not assume a 60 Hz field counter means 60 distinct
  gameplay frames per second.
- At native resolution, measure ten minutes of representative gameplay on a
  named machine and browser. Report simulation speed, frame times, EE/VU/GS
  cost, interpreter fallback, audio starvation and streaming stalls. Target
  approximately real-time simulation with stable audio; determine the game's
  rendering cadence from the reference before setting a frame-rate target.
- Test fresh and existing cards, save overwrite, browser restart, card export
  and reimport. Snapshot round-trips supplement actual in-game saves.
- Validate localhost headers and byte-range responses. Check JSPI, Wasm
  exceptions, tail calls, SIMD and SharedArrayBuffer as well as WebGPU. Select
  additional browsers by passing feature probes and gameplay tests, rather
  than by browser name alone. Threaded Emscripten builds require COOP/COEP,
  as explained in its [pthread documentation](https://emscripten.org/docs/porting/pthreads.html).
- Keep code changes generic where possible and add synthetic regressions for
  reproduced runtime/recompiler faults. Re-run existing CTest and recompiler
  suites. Use `scripts/regress.sh` for stable game-backed routes once available;
  its GPU frame hashes are machine-specific, and macOS may need `sha256sum`
  installed or a portable hashing adjustment.

Follow the repository's existing artifact policy in [README.md](../README.md):
keep the ISO, generated game C++, ELF, Wasm, snapshots and game captures local.
The reusable work consists of runtime/tooling changes, synthetic tests and
sanitized bring-up documentation. Public hosting would need a separate asset
and distribution design.

## Validation performed

The original audit read ISO/ELF metadata and standalone IRX imports, compared
DMC source/tests and the God of War bring-up/debugging references, and checked
shell syntax. Subsequent implementation built both targets, fixed reproduced
runtime/recompiler faults and exercised the game; the status document records
those results and their limits.

This recheck confirms `xcrun` resolves Clang and the macOS SDK, reviews the
latest saved test/browser reports and inspects the three latest offensive
drill result images. The latest CTest log records seventeen passing non-GPU
groups and an explicit no-adapter skip for the GPU group. Separate M1 GPU
checks are recorded in the status document. The latest rebuilt-browser smoke
report retains the expected card hash without an exception or halt. Existing
checks were inspected rather than rerun for these documentation changes.

The upstream PS2 God of War account remains available. The pinned DMC
handoff could not be fetched again during this recheck; its earlier source
comparison is retained with its commit identifier, not treated as a new
verification of the project's current state. Full offline playability and
sustained browser performance/audio are still unproven.

## Current focus: audio, input, speed and durable saves

Prioritize four gates before expanding mode coverage:

1. Keep the emulation clock running at its normal rate when the output device
   suspends, then recover sound without replaying accumulated old samples.
   The reproduced suspension stall is fixed; browser timing/recovery and
   unchanged-PCM tests pass.
2. Preserve controller seats across disconnect/reconnect and retain independent
   keyboard/touch controls. Virtual checks pass; physical pads are unavailable.
3. Measure actual emulated fields against wall time in live stadium play, plus
   worklet starvation counts. The first 120-second fixture run averages about
   57.9 fields/s and exposes 50 starvation transitions. Treat stable native
   speed and sustained sound as open until the pacing follow-up is measured.
4. Block startup after a failed saved-card read, retry storage writes, and verify
   quick-save integrity and persistence across a page reload. Keep QA quick
   slots separate from the user's existing multiplayer frontier. Read-failure
   retry and corruption rejection are covered; the status file records browser
   round trips and the preserved career snapshot/card pair.

Use the same stadium checkpoint, resolution, browser and measurement duration
for pacing comparisons. Do not run another GPU workload during the measurement.
A progressing frame counter alone does not establish normal game speed, and
nonzero queued audio alone does not establish uninterrupted output.

The timing follow-up adds a concurrent frame-counter regression and atomic
publication for renderer/UI readers without changing snapshot layout.
ThreadSanitizer reproduces the prior readers' race and passes the corrected
path. The CPU profiling tool records missing worker captures explicitly; main
thread samples alone cannot locate an emulation-worker bottleneck. GPU
profiling is being checked with compute work bundled into surface-presenting
submissions, which the older diagnostic omitted. Keep profiling runs separate
from ordinary speed measurements because sampling and per-dispatch timestamps
perturb execution.
