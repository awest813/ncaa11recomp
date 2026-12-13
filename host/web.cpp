#include "ps2/disc.hpp"
#include "ps2/memory.hpp"
#include "ncaa_rollover.hpp"
#include "ps2/hd_ui.hpp"
#include "ps2/state_request.hpp"
#include "ps2/system.hpp"
#include "ps2/video.hpp"
#include "ps2/timing.hpp"

#include <emscripten.h>
#include <emscripten/threading.h>
#include <pthread.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

void register_generated_code();
void register_generated_vu();

EM_JS_DEPS(ps2web, "$stringToNewUTF8,$UTF8ToString,$PThread");

EM_JS(double, ps2web_trace_time, (), {
    return performance.timeOrigin + performance.now();
});

// The VU worker has already been taken from the pool. Only the remaining
// emulation worker needs the File. Missing support leaves the async path intact.
EM_JS(void, ps2web_share_disc, (), {
    if (!Module.discFile) return;
    const direct = Module.ENV.PS2_LOCAL_DISC !== '0';
    const blocks = Module.discBlocks;
    if (!direct && !(blocks && blocks.size)) return;
    try {
        for (const worker of PThread.unusedWorkers)
            worker.postMessage({cmd:'ps2web-local-disc', file:direct ? Module.discFile : null,
                                blocks:direct ? null : blocks});
    } catch (error) {
        console.warn('Direct disc reads unavailable', error);
    }
});

EM_JS(int, ps2web_local_read, (double offset, int size, std::uint8_t *out), {
    return Module.readLocalDisc && Module.readLocalDisc(offset, size, HEAPU8.subarray(out, out + size)) ? 1 : 0;
});

EM_JS(void, ps2web_fetch, (const char *url, double offset, int size, void *out, std::atomic<std::uint32_t> *state), {
    const finish = (value) => {
        Atomics.store(HEAP32, state >> 2, value);
        Atomics.notify(HEAP32, state >> 2);
    };
    Module.readDiscChunk(offset, size)
        .then((bytes) => {
            if (bytes.length !== size) throw new Error('Incomplete disc read');
            HEAPU8.set(bytes, out);
            finish(3);
        })
        .catch((e) => {
            console.warn('disc read failed', e);
            finish(4);
        });
});

EM_JS(int, ps2web_save_program, (const char *name, const std::uint8_t *code, int size), {
    try {
        const xhr = new XMLHttpRequest();
        xhr.open('PUT', 'vu1/' + UTF8ToString(name), false);
        xhr.send(HEAPU8.slice(code, code + size));
        return xhr.status;
    } catch (e) {
        return 0;
    }
});

EM_JS(int, ps2web_save_entry, (const char *token), {
    try {
        const xhr = new XMLHttpRequest();
        xhr.open('PUT', 'entry/' + encodeURIComponent(UTF8ToString(token)), false);
        xhr.send();
        return xhr.status;
    } catch (e) {
        return 0;
    }
});

EM_JS(double, ps2web_disc_size, (), { return Module.discSize || 0; });
EM_JS(char *, ps2web_state_url, (), { return Module.stateUrl ? stringToNewUTF8(new URL(Module.stateUrl, location.href).href) : 0; });
EM_JS(char *, ps2web_state_file, (), { return Module.startStateFile ? stringToNewUTF8(Module.startStateFile) : 0; });
EM_JS(double, ps2web_url_size, (const char *url), {
    try {
        const xhr = new XMLHttpRequest();
        xhr.open('HEAD', UTF8ToString(url), false);
        xhr.send();
        return xhr.status === 200 ? Number(xhr.getResponseHeader('Content-Length') || 0) : 0;
    } catch (e) {
        return 0;
    }
});
EM_JS(double, ps2web_url_read, (const char *url, std::uint8_t *out, double size), {
    try {
        const xhr = new XMLHttpRequest();
        xhr.open('GET', UTF8ToString(url), false);
        xhr.responseType = 'arraybuffer';
        xhr.send();
        if (xhr.status !== 200) return 0;
        const bytes = new Uint8Array(xhr.response);
        HEAPU8.set(bytes.subarray(0, size), out);
        return bytes.length;
    } catch (e) {
        return 0;
    }
});
EM_JS(char *, ps2web_disc_url, (), { return stringToNewUTF8(new URL(Module.discUrl, location.href).href); });
EM_JS(void, ps2web_frame_done, (double field), {
    if (!Module.shownChannel) {
        Module.shownChannel = new MessageChannel();
        Module.shownWaiters = [];
        Module.shownSerial = 0;
        Module.shownChannel.port1.onmessage = event => {
            // An audio catch-up submission can overtake the previous
            // acknowledgement. Never release a newer field's wait.
            if (event.data !== Module.shownSerial) return;
            Module.shownPending = false;
            const waiters = Module.shownWaiters;
            Module.shownWaiters = [];
            for (const resolve of waiters) resolve();
        };
    }
    // Field numbers can repeat after restoring a quick save.
    const serial = ++Module.shownSerial;
    Module.shownPending = true;
    Module.submittedField = field;
    requestAnimationFrame(() => Module.shownChannel.port2.postMessage(serial));
    if (Module.onFrame) Module.onFrame(field);
});
EM_ASYNC_JS(void, ps2web_wait_shown, (), {
    if (!Module.shownChannel && Module.bufferFirstFrame) await Module.bufferFirstFrame();
    if (Module.shownPending) await new Promise((resolve) => Module.shownWaiters.push(resolve));
});
EM_JS(void, ps2web_stream_frame, (const std::uint32_t *rgba, int width, int height), {
    if (Module.onStreamFrame) Module.onStreamFrame(HEAPU8.subarray(rgba, rgba + width * height * 4), width, height);
});

EM_JS(void, ps2web_redraw_copy, (int wide), {
    const canvas = Module.canvas, ctx = Module.blitContext;
    if (!ctx || !Module.blitSource) return;
    const { width, height } = Module.blitSource;
    const across = wide ? 16 : 4, down = wide ? 9 : 3;
    const scale = Math.min(canvas.width / across, canvas.height / down);
    const w = scale * across, h = scale * down;
    const sx = Math.max(1, Math.floor(w / width)), sy = Math.max(1, Math.floor(h / height));
    let source = Module.blitSource;
    if (sx > 1 || sy > 1) {
        if (!Module.blitSharp || Module.blitSharp.width !== width * sx || Module.blitSharp.height !== height * sy)
            Module.blitSharp = new OffscreenCanvas(width * sx, height * sy);
        const sharp = Module.blitSharp.getContext('2d');
        sharp.imageSmoothingEnabled = false;
        sharp.drawImage(Module.blitSource, 0, 0, width * sx, height * sy);
        source = Module.blitSharp;
    }
    ctx.fillStyle = '#000';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(source, (canvas.width - w) / 2, (canvas.height - h) / 2, w, h);
});

EM_JS(void, ps2web_update_copy, (const std::uint32_t *rgba, int width, int height), {
    if (!Module.blitContext) Module.blitContext = Module.canvas.getContext('2d');
    if (!Module.blitImage || Module.blitImage.width !== width || Module.blitImage.height !== height) {
        Module.blitImage = new ImageData(width, height);
        Module.blitSource = new OffscreenCanvas(width, height);
    }
    Module.blitImage.data.set(HEAPU8.subarray(rgba, rgba + width * height * 4));
    Module.blitSource.getContext('2d').putImageData(Module.blitImage, 0, 0);
});

namespace {

constexpr std::size_t kChunk = 256u << 10;
constexpr std::uint32_t kSlots = 256;
constexpr std::uint64_t kReadAhead = 16;
constexpr std::uint32_t kAudioFrames = 1u << 14;

enum : std::uint32_t { kEmpty, kWanted, kLoading, kReady, kFailed };

struct Slot {
    std::atomic<std::uint32_t> state{kEmpty};
    std::uint64_t index = 0, used = 0;
    std::uint32_t size = 0;
    std::uint8_t *data = nullptr;
};

struct AudioRing {
    std::atomic<std::uint32_t> write{0}, read{0};
    std::uint32_t capacity = kAudioFrames;
    std::atomic<std::uint32_t> active{0};
    std::int16_t samples[kAudioFrames * 2];
    std::atomic<std::uint32_t> paused{0};
};
static_assert(offsetof(AudioRing, paused) == 16 + kAudioFrames * 4); // AudioWorklet layout

AudioRing g_audio;
// Read by both the emulation and render threads. Only the target changes,
// never the sample rate or the playback cursors.
std::atomic<std::uint32_t> g_audio_target_ms{80};
Slot g_slots[kSlots];
std::uint64_t g_disc_size = 0, g_use_clock = 0, g_last_chunk = ~0ull, g_run = 0;
char *g_disc_url = nullptr;
char *g_state_url = nullptr;
char *g_state_file = nullptr;

Slot *find_slot(std::uint64_t index) {
    for (Slot &s : g_slots)
        if (s.state.load(std::memory_order_acquire) != kEmpty && s.index == index) return &s;
    return nullptr;
}

Slot *want(std::uint64_t index, bool demand = true) {
    if (index * kChunk >= g_disc_size) return nullptr;
    if (Slot *s = find_slot(index)) return s;
    Slot *victim = nullptr;
    for (Slot &s : g_slots) {
        const std::uint32_t state = s.state.load(std::memory_order_acquire);
        if (state == kEmpty) {
            victim = &s;
            break;
        }
        if ((state == kReady || state == kFailed) && (!victim || s.used < victim->used)) victim = &s;
    }
    if (!victim) return nullptr;
    if (!victim->data) victim->data = new std::uint8_t[kChunk];
    victim->index = index;
    victim->size = static_cast<std::uint32_t>(std::min<std::uint64_t>(kChunk, g_disc_size - index * kChunk));
    victim->used = ++g_use_clock;
    // Only this thread owns the chosen slot until kWanted is published.
    // Speculative sequential reads still run asynchronously in the browser.
    if (demand) {
        static const bool trace = std::getenv("PS2_WEB_DISC_WAITS") != nullptr;
        const double start = trace ? ps2web_trace_time() : 0.0;
        if (ps2web_local_read(static_cast<double>(index * kChunk), static_cast<int>(victim->size), victim->data)) {
            victim->state.store(kReady, std::memory_order_release);
            if (trace) std::fprintf(stderr, "[disc-wait] %llu %.3f %.3f local\n",
                static_cast<unsigned long long>(index * kChunk), start, ps2web_trace_time());
            return victim;
        }
    }
    victim->state.store(kWanted, std::memory_order_release);
    ps2::wake_render_thread();
    return victim;
}

void advance(std::uint64_t index) {
    if (index <= g_last_chunk && g_last_chunk - index <= kReadAhead * 4) return;
    g_run = index == g_last_chunk + 1 ? g_run + 1 : 0;
    g_last_chunk = index;
}

void read_ahead(std::uint64_t index) {
    for (std::uint64_t k = 1; k <= std::min(g_run * 2, kReadAhead); ++k) want(index + k, false);
}

void wait_disc_slot(Slot &slot, std::uint32_t state, bool waiting_for_space) {
    static const bool trace = std::getenv("PS2_WEB_DISC_WAITS") != nullptr;
    const double start = trace ? ps2web_trace_time() : 0.0;
    emscripten_futex_wait(&slot.state, state, INFINITY);
    if (trace) {
        const double end = ps2web_trace_time();
        std::fprintf(stderr, "[disc-wait] %llu %.3f %.3f %s\n",
                     static_cast<unsigned long long>(slot.index * kChunk), start, end,
                     waiting_for_space ? "space" : "read");
    }
}

const Slot *chunk(std::uint64_t index) {
    Slot *s = want(index);
    // A burst of asynchronous prefetches can occupy every cache slot.
    while (!s && index * kChunk < g_disc_size) {
        auto &state = g_slots[0].state;
        const auto current = state.load(std::memory_order_acquire);
        if (current == kWanted || current == kLoading)
            wait_disc_slot(g_slots[0], current, true);
        s = want(index);
    }
    advance(index);
    for (int attempt = 0; s && attempt < 4; ++attempt) {
        for (std::uint32_t state = s->state.load(); state != kReady && state != kFailed; state = s->state.load())
            wait_disc_slot(*s, state, false);
        if (s->state.load() == kReady) {
            s->used = ++g_use_clock;
            return s;
        }
        usleep(100000);
        s->state.store(kWanted, std::memory_order_release);
        ps2::wake_render_thread();
    }
    return nullptr;
}

bool disc_ready(std::uint64_t offset, std::size_t size) {
    if (!size) return true;
    const std::uint64_t last = (offset + size - 1) / kChunk;
    bool ready = true;
    for (std::uint64_t index = offset / kChunk; index <= last; ++index) {
        Slot *s = want(index);
        if (s && s->state.load(std::memory_order_acquire) == kFailed) {
            s->state.store(kWanted, std::memory_order_release);
            ps2::wake_render_thread();
        }
        ready = ready && s && s->state.load(std::memory_order_acquire) == kReady;
        advance(index);
    }
    read_ahead(std::max(last, g_last_chunk));
    return ready;
}

std::size_t read_disc(std::uint64_t offset, void *out, std::size_t size) {
    std::size_t done = 0;
    auto *to = static_cast<std::uint8_t *>(out);
    while (done < size && offset + done < g_disc_size) {
        const std::uint64_t at = offset + done;
        const Slot *c = chunk(at / kChunk);
        if (!c) break;
        const std::size_t within = static_cast<std::size_t>(at % kChunk);
        const std::size_t take = std::min<std::size_t>(size - done, c->size - within);
        std::memcpy(to + done, c->data + within, take);
        done += take;
        read_ahead(std::max(at / kChunk, g_last_chunk));
    }
    return done;
}

void service_disc() {
    for (Slot &s : g_slots) {
        std::uint32_t expected = kWanted;
        if (s.state.compare_exchange_strong(expected, kLoading, std::memory_order_acq_rel))
            ps2web_fetch(g_disc_url, static_cast<double>(s.index * kChunk), static_cast<int>(s.size), s.data, &s.state);
    }
}

void push_audio(const std::int16_t *samples, std::size_t frames) {
    std::uint32_t write = g_audio.write.load(std::memory_order_relaxed);
    const std::uint32_t read = g_audio.read.load(std::memory_order_acquire);
    for (std::size_t i = 0; i < frames && write - read < kAudioFrames; ++i, ++write) {
        const std::uint32_t at = (write & (kAudioFrames - 1)) * 2;
        g_audio.samples[at] = samples[i * 2];
        g_audio.samples[at + 1] = samples[i * 2 + 1];
    }
    g_audio.write.store(write, std::memory_order_release);
}

double audio_queued_ms() { return static_cast<double>(g_audio.write.load() - g_audio.read.load()) / 48.0; }

double g_next_frame = 0.0;
std::atomic<bool> g_reset_frame_clock{false};
std::atomic<double> g_emulation_idle{0.0}, g_render_idle{0.0};
constexpr std::uint32_t kAudioPacing = 1, kAudioStalled = 2;

// A quick load can enter a CPU-heavy transition before the browser has
// compiled the hot paths. Bound the temporary presentation lead even when
// the UI thread is busy. No extra input delay in normal play.
std::atomic<unsigned> g_restore_fields{0};
// Leave space for another NTSC field of sound before the next pacing check.
constexpr unsigned kRestoreExtraMs = 110;
static_assert((200 + kRestoreExtraMs) * 48 + 801 < kAudioFrames);

void pace() {
    unsigned left = g_restore_fields.load(std::memory_order_relaxed);
    const bool reserve = left && g_audio.active.load() == kAudioPacing &&
        g_restore_fields.compare_exchange_strong(left, left - 1, std::memory_order_relaxed);
    ps2::post_present(reserve ? 14 : 2);
    if (g_reset_frame_clock.exchange(false, std::memory_order_relaxed)) g_next_frame = 0.0;
    if (g_audio.paused.load()) return;
    if (g_audio.active.load() == kAudioPacing) {
        auto read = g_audio.read.load();
        double last_read = emscripten_get_now();
        while (!g_audio.paused.load() && g_audio.active.load() == kAudioPacing && audio_queued_ms() > g_audio_target_ms.load(std::memory_order_relaxed) + (reserve ? kRestoreExtraMs : 0)) {
            usleep(1000);
            const auto next = g_audio.read.load();
            const double now = emscripten_get_now();
            if (next != read) {
                read = next;
                last_read = now;
            } else if (now - last_read >= 150.0) {
                // A device can stop processing even while AudioContext says
                // running. Let the worklet discard old PCM when it returns.
                auto active = kAudioPacing;
                g_audio.active.compare_exchange_strong(active, kAudioStalled);
                break;
            }
        }
        g_next_frame = 0.0;
        if (g_audio.active.load() == kAudioPacing) return;
    }
    const double period = ps2::timing::field_milliseconds(ps2::g_options.pal);
    const double now = emscripten_get_now();
    if (g_next_frame == 0.0 || now - g_next_frame > 200.0) g_next_frame = now;
    g_next_frame += period;
    if (g_next_frame > now) usleep(static_cast<useconds_t>((g_next_frame - now) * 1000.0));
}

std::atomic<std::uint32_t> g_rollover_schedule{0};

// The season shell verifies the complete stock tables on a detached copy.
// Keep the EE stopped until the single roster write finishes. Never run this
// callback on the graphics or audio threads, or once per frame during play.
bool g_season_roster = false;
void check_stock_roster() {
    const auto* ram = ps2::g_ram;
    constexpr unsigned players = 0x1f8a940, depth = 0x1ff5970;
    // Wait for the other roster banks to finish allocating. Changing names
    // earlier alters the heap layout and leaves Play Now with an empty team.
    if (std::memcmp(ram+0x1eb950c, "PLAY", 4) ||
        std::memcmp(ram+0x1f2e3dc, "PLAY", 4) ||
        std::memcmp(ram+0x1f8277c, "PLAY", 4) ||
        ram[players+5] || std::memcmp(ram+0x1ff53bc, "PLAY", 4) ||
        std::memcmp(ram+0x1fffeac, "DCHT", 4)) return;
    // A partially loaded or customized roster must never enter the editor.
    const auto matches = [ram](unsigned start, unsigned length, std::uint32_t expected) {
        std::uint32_t hash = 2166136261u;
        for (unsigned i=0; i<length; ++i) hash = (hash ^ ram[start+i]) * 16777619u;
        return hash == expected;
    };
    if (!matches(depth, 8092*4, 0x88648599u) || !matches(players, 8160*52, 0x338fee1cu)) return;
    MAIN_THREAD_EM_ASM({
        Module.applyStockRoster(Module.HEAPU8.subarray($0, $0 + $1));
    }, ps2::g_ram + players, 0x2000000 - players);
    g_season_roster = false;
}

void on_vblank() {
    if (g_season_roster && (ps2::frame_count() & 7u) == 0) check_stock_roster();
    if ((ps2::frame_count() & 15u) == 0)
        g_rollover_schedule.store(ps2::ncaa::rollover_schedule(ps2::g_ram), std::memory_order_relaxed);
    const double start = emscripten_get_now();
    pace();
    g_emulation_idle.store(g_emulation_idle.load() + emscripten_get_now() - start);
}

struct Launch {
    std::vector<std::string> args;
};

void *emulate(void *data) {
    const Launch &launch = *static_cast<const Launch *>(data);
    if (g_disc_size && !ps2::disc::open("disc", g_disc_size, read_disc, disc_ready)) std::fprintf(stderr, "[web] cannot read the disc image\n");
    std::uint32_t entry = 0;
    ps2::load_patches("/game/patches.txt");
    if (!ps2::load_elf("/game/core.elf", entry)) {
        std::fprintf(stderr, "cannot load the game executable\n");
        return nullptr;
    }
    ps2::boot(entry, launch.args);
    if (g_state_file) {
        if (!ps2::load_state(g_state_file)) {
            MAIN_THREAD_ASYNC_EM_ASM({ if (Module.onHalt) Module.onHalt('Startup quick save failed. Reload the player.'); });
            return nullptr;
        }
        std::remove(g_state_file);
    } else if (g_state_url) {
        const double size = ps2web_url_size(g_state_url);
        std::vector<std::uint8_t> data(static_cast<std::size_t>(size));
        if (size <= 0 || ps2web_url_read(g_state_url, data.data(), size) != size || !ps2::load_state(data.data(), data.size())) {
            std::fprintf(stderr, "[web] cannot load the state %s\n", g_state_url);
            return nullptr;
        }
    }
    ps2::run();
    MAIN_THREAD_ASYNC_EM_ASM({
        if (typeof Module.onHalt === 'function')
            Module.onHalt(UTF8ToString($0));
    }, ps2::halt_reason().c_str());
    return nullptr;
}

}

extern "C" EMSCRIPTEN_KEEPALIVE void ps2web_pad(int pad, int buttons, int lx, int ly, int rx, int ry) {
    ps2::set_pad_buttons(static_cast<std::uint16_t>(buttons), pad);
    ps2::set_pad_axis(0, static_cast<std::uint8_t>(rx), pad);
    ps2::set_pad_axis(1, static_cast<std::uint8_t>(ry), pad);
    ps2::set_pad_axis(2, static_cast<std::uint8_t>(lx), pad);
    ps2::set_pad_axis(3, static_cast<std::uint8_t>(ly), pad);
}

extern "C" EMSCRIPTEN_KEEPALIVE void ps2web_pad_connected(int pad, int connected) { ps2::set_pad_connected(pad, connected != 0); }

extern "C" EMSCRIPTEN_KEEPALIVE void ps2web_pressure(int pad, int a, int b, int c, int d) {
    const int packed[4] = {a, b, c, d};
    for (int i = 0; i < 16; ++i) ps2::set_pad_pressure(i, static_cast<std::uint8_t>(static_cast<unsigned>(packed[i / 4]) >> (i % 4 * 8)), pad);
}

extern "C" EMSCRIPTEN_KEEPALIVE int ps2web_rumble(int pad) { return ps2::pad_rumble(pad); }
extern "C" EMSCRIPTEN_KEEPALIVE int ps2web_prepare_hd_ui() { return ps2::hd_ui::write_staged_ui(); }

extern "C" EMSCRIPTEN_KEEPALIVE void ps2web_resize(int width, int height) {
    ps2::resize_window(static_cast<std::uint32_t>(width), static_cast<std::uint32_t>(height));
    if (g_audio.paused.load() && !ps2::redraw_window()) ps2web_redraw_copy(ps2::widescreen());
}

extern "C" EMSCRIPTEN_KEEPALIVE void ps2web_pause(int paused) {
    g_audio.paused.store(paused != 0);
    g_reset_frame_clock.store(true, std::memory_order_relaxed);
    ps2::set_execution_paused(paused != 0);
}

extern "C" EMSCRIPTEN_KEEPALIVE std::uint32_t ps2web_rollover_schedule() {
    return g_rollover_schedule.load(std::memory_order_relaxed);
}

extern "C" EMSCRIPTEN_KEEPALIVE int ps2web_is_paused() { return ps2::execution_paused(); }

extern "C" EMSCRIPTEN_KEEPALIVE int ps2web_quick_state(int loading) {
    return ps2::request_state_operation(loading != 0, "/quicksave.state", [](bool load, bool success) {
        if (load && success && g_audio.paused.load()) ps2::post_present();
        MAIN_THREAD_ASYNC_EM_ASM({
            if (Module.onQuickState) Module.onQuickState(!!$0, !!$1);
        }, load, success);
    }) ? 1 : 0;
}

std::atomic<bool> g_streaming{false};

extern "C" EMSCRIPTEN_KEEPALIVE void ps2web_stream(int on) { g_streaming.store(on != 0); }

extern "C" EMSCRIPTEN_KEEPALIVE void ps2web_video_options(int flags) {
    ps2::set_video_options(static_cast<std::uint32_t>(flags));
    if (g_audio.paused.load()) ps2::redraw_window();
}

extern "C" EMSCRIPTEN_KEEPALIVE double ps2web_gpu_ms() { return ps2::gpu_busy_ms(); }
extern "C" EMSCRIPTEN_KEEPALIVE double ps2web_frames() { return static_cast<double>(ps2::frames_run()); }
// The optional season announcer reads the active matchup tables. The
// launcher verifies their layout and waits for stable values before use.
extern "C" EMSCRIPTEN_KEEPALIVE const std::uint8_t *ps2web_match_database() {
    return ps2::g_ram + 0x1db0000;
}
extern "C" EMSCRIPTEN_KEEPALIVE double ps2web_primitives() { return static_cast<double>(ps2::primitives_drawn()); }
extern "C" EMSCRIPTEN_KEEPALIVE void ps2web_restore_lead(int enabled) {
    g_restore_fields.store(enabled ? 150u : 0u, std::memory_order_relaxed);
}
extern "C" EMSCRIPTEN_KEEPALIVE void ps2web_audio_target(std::uint32_t ms) {
    if (ms >= 80 && ms <= 200) g_audio_target_ms.store(ms, std::memory_order_relaxed);
}
extern "C" EMSCRIPTEN_KEEPALIVE void *ps2web_audio_ring() { return &g_audio; }
extern "C" EMSCRIPTEN_KEEPALIVE double ps2web_audio_queued_ms() { return audio_queued_ms(); }
extern "C" EMSCRIPTEN_KEEPALIVE double ps2web_vu_interpreted() { return static_cast<double>(ps2::vu1_interpreted_calls()); }
extern "C" EMSCRIPTEN_KEEPALIVE double ps2web_idle_ms(int which) {
    if (which == 2) return ps2::vu_thread_idle_ms();
    return which ? g_render_idle.load() : g_emulation_idle.load();
}

int main(int argc, char **argv) {
    // libc may have initialized environ while the launcher was preparing HD
    // assets. Apply settings chosen between runtime initialization and Play.
    for (const char *key : {"PS2_SCALE", "PS2_AUDIO_BUFFER_MS", "PS2_DECODE_MIN_COVERAGE"}) {
        char *value = reinterpret_cast<char *>(EM_ASM_PTR({
            const value = Module.ENV[UTF8ToString($0)];
            return value === undefined ? 0 : stringToNewUTF8(value);
        }, key));
        if (value) {
            setenv(key, value, 1);
            std::free(value);
        }
    }
    if (const char *buffer = std::getenv("PS2_AUDIO_BUFFER_MS")) {
        char *end = nullptr;
        const auto value = std::strtoul(buffer, &end, 10);
        if (end != buffer && *end == '\0') g_audio_target_ms = static_cast<std::uint32_t>(std::clamp<unsigned long>(value, 80, 200));
    }
    EM_ASM({ Module.audioBufferMs = $0; }, g_audio_target_ms.load());
    g_season_roster = EM_ASM_INT({ return Module.applyStockRoster ? 1 : 0; });
    static Launch launch;
    for (int i = 2; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--arg" && i + 1 < argc) launch.args.push_back(argv[++i]);
        else if (a == "--frames" && i + 1 < argc) ps2::g_options.max_frames = std::strtoull(argv[++i], nullptr, 10);
        else if (a == "--widescreen") ps2::set_widescreen(true);
        else if (a == "--press" && i + 1 < argc) {
            ps2::Press press;
            if (ps2::parse_press(argv[++i], press)) ps2::g_options.presses.push_back(press);
        }
    }
    if (launch.args.empty()) {
        std::string boot = "/game/core.elf";
        if (std::FILE *f = std::fopen("/game/boot.txt", "rb")) {
            char text[256] = {};
            const std::size_t n = std::fread(text, 1, sizeof text - 1, f);
            std::fclose(f);
            std::string line(text, n);
            line.erase(line.find_last_not_of(" \r\n\t") + 1);
            if (!line.empty()) boot = line;
        }
        launch.args.push_back(boot);
    }
    g_disc_size = static_cast<std::uint64_t>(ps2web_disc_size());
    g_disc_url = ps2web_disc_url();
    g_state_url = ps2web_state_url();
    g_state_file = ps2web_state_file();
    ps2::g_options.on_vblank = on_vblank;
    // Local discs must never upload derived programs to the hosting server.
    if (!EM_ASM_INT({ return Module.discFile ? 1 : 0; })) {
        ps2::g_options.on_vu_program = [](const std::string &name, const std::uint8_t *code, std::size_t size) {
            static bool unsupported = false;
            if (unsupported) return;
            const int status = ps2web_save_program(name.c_str(), code, static_cast<int>(size));
            if (status == 200 || status == 201) std::fprintf(stderr, "[web] saved VU1 program %s\n", name.c_str());
            else unsupported = true;
        };
        ps2::g_options.on_miss = [](const std::string &token) {
            static bool unsupported = false;
            if (unsupported) return;
            const int status = ps2web_save_entry(token.c_str());
            if (status == 200 || status == 201) std::fprintf(stderr, "[web] saved entry point %s\n", token.c_str());
            else unsupported = true;
        };
    }
    if (!EM_ASM_INT({ return Module.noCard ? 1 : 0; })) {
        ps2::g_options.memcard_path = "/memcard/Mcd001.ps2";
        ps2::g_options.on_memcard_saved = [] { MAIN_THREAD_ASYNC_EM_ASM({ if (Module.ps2CardSaved) Module.ps2CardSaved(); }); };
    }
    ps2::set_audio_sink(push_audio);
    register_generated_code();
    register_generated_vu();

    ps2::init_graphics();
    const bool no_surface = EM_ASM_INT({ return Module.noSurface ? 1 : 0; });
    bool copy = EM_ASM_INT({ return Module.presentCopy ? 1 : 0; });
    bool surface = false;
    if (!copy && !no_surface) {
        ps2::WindowTarget target;
        target.kind = ps2::WindowTarget::Canvas;
        target.selector = "#canvas";
        target.width = static_cast<std::uint32_t>(EM_ASM_INT({ return Module.canvas.width; }));
        target.height = static_cast<std::uint32_t>(EM_ASM_INT({ return Module.canvas.height; }));
        surface = ps2::attach_window(target);
    }
    copy = copy || (!surface && !no_surface);
    EM_ASM({
        Module.videoEffectsAvailable = !!$0;
        if (Module.refreshVideoControls) Module.refreshVideoControls();
    }, surface);
    std::fprintf(stderr, "[web] %s\n", surface ? "presenting through WebGPU" : copy ? "presenting through a 2D canvas copy" : "not presenting");

    ps2::start_render_thread();
    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setstacksize(&attr, 16u << 20);
    if (!std::getenv("PS2_NO_VU_THREAD")) {
        ps2::start_vu_thread();
        pthread_t vu_thread;
        if (pthread_create(&vu_thread, &attr, [](void *) -> void * {
                ps2::run_vu_thread();
                return nullptr;
            }, nullptr) != 0) {
            std::fprintf(stderr, "[web] cannot start the VU thread\n");
            return 1;
        }
    }
    ps2web_share_disc();
    pthread_t thread;
    if (pthread_create(&thread, &attr, emulate, &launch) != 0) {
        std::fprintf(stderr, "[web] cannot start the emulation thread\n");
        return 1;
    }
    const std::function<void(const std::uint32_t *, std::uint32_t, std::uint32_t)> blit = [](const std::uint32_t *rgba, std::uint32_t width, std::uint32_t height) {
        ps2web_update_copy(rgba, static_cast<int>(width), static_cast<int>(height));
        ps2web_redraw_copy(ps2::widescreen());
    };
    const std::function<void(const std::uint32_t *, std::uint32_t, std::uint32_t)> streamed = [copy, &blit](const std::uint32_t *rgba, std::uint32_t width, std::uint32_t height) {
        if (copy) blit(rgba, width, height);
        if (g_streaming.load()) ps2web_stream_frame(rgba, static_cast<int>(width), static_cast<int>(height));
    };
    const std::function<void(const std::uint32_t *, std::uint32_t, std::uint32_t)> none;
    const std::function<void()> wait_shown = [] {
        static int since_skip = 0;
        static double last_present = 0.0;
        static const double catchup_limit = []() {
            const char *budget = std::getenv("PS2_WEB_CATCHUP_MS");
            return budget ? std::clamp(std::atof(budget), 0.0, 100.0) : 8.0;
        }();
        static double window_start = 0.0, window_gpu = 0.0, gpu_load = 1.0;
        const double start = emscripten_get_now();
        if (start - window_start > 500.0) {
            const double gpu = ps2::gpu_busy_ms();
            gpu_load = window_start > 0.0 ? (gpu - window_gpu) / (start - window_start) : 1.0;
            window_start = start;
            window_gpu = gpu;
        }
        const double low_audio = std::max(40.0, static_cast<double>(g_audio_target_ms.load(std::memory_order_relaxed)) - 40.0);
        // Two consecutive heavy submissions can miss the next refresh.
        // Only borrow a refresh for audio when there is headroom for both.
        const double elapsed = start - last_present;
        if (++since_skip > 8 && elapsed < catchup_limit && gpu_load < 0.8 && g_audio.active.load() == kAudioPacing && audio_queued_ms() < low_audio) {
            since_skip = 0;
            last_present = start;
            return;
        }
        ps2web_wait_shown();
        last_present = emscripten_get_now();
        g_render_idle.store(g_render_idle.load() + last_present - start);
    };
    // Opt-in wall-time accounting: yields and presentation waits are not CPU
    // work. Keep their cost separate before tuning the render budget.
    const bool profile_loop = std::getenv("PS2_WEB_LOOP_PROFILE") != nullptr;
    double profile_start = profile_loop ? emscripten_get_now() : 0.0;
    double disc_ms = 0.0, render_ms = 0.0, shown_ms = 0.0, notify_ms = 0.0, yield_ms = 0.0, empty_ms = 0.0;
    unsigned presents = 0, slices = 0;
    for (;;) {
        // Disc requests wake this thread without posting a GS command. Take
        // the wake token before checking those requests; a request arriving
        // between service_disc() and an empty-ring wait must not sleep 50 ms.
        const std::uint32_t wake_epoch = ps2::render_work_epoch();
        double phase_start = profile_loop ? emscripten_get_now() : 0.0;
        service_disc();
        if (profile_loop) {
            const double now = emscripten_get_now();
            disc_ms += now - phase_start;
            phase_start = now;
        }
        const double idle_before = profile_loop ? g_render_idle.load() : 0.0;
        std::uint64_t submitted_field = 0;
        const ps2::Rendered rendered = ps2::render_pending(surface, g_streaming.load() ? streamed : copy ? blit : none,
                                                           wait_shown, 6.0, &submitted_field);
        if (profile_loop) {
            const double now = emscripten_get_now(), shown = g_render_idle.load() - idle_before;
            shown_ms += shown;
            render_ms += now - phase_start - shown;
            phase_start = now;
            if (rendered == ps2::Rendered::presented) ++presents;
            if (rendered == ps2::Rendered::busy) ++slices;
        }
        if (rendered == ps2::Rendered::presented) ps2web_frame_done(static_cast<double>(submitted_field));
        if (profile_loop) {
            const double now = emscripten_get_now();
            notify_ms += now - phase_start;
            phase_start = now;
        }
        if (rendered != ps2::Rendered::idle) {
            ps2::browser_yield();
            if (profile_loop) yield_ms += emscripten_get_now() - phase_start;
        } else {
            const double start = emscripten_get_now();
            ps2::wait_render_work(50, wake_epoch);
            g_render_idle.store(g_render_idle.load() + emscripten_get_now() - start);
            if (profile_loop) empty_ms += emscripten_get_now() - phase_start;
        }
        if (profile_loop) {
            const double now = emscripten_get_now();
            if (now - profile_start >= 1000.0) {
                std::fprintf(stderr, "[web-loop] field %llu span %.2f ms disc %.2f render %.2f shown %.2f notify %.2f yield %.2f empty %.2f presents %u slices %u\n",
                             static_cast<unsigned long long>(ps2::frames_run()), now - profile_start,
                             disc_ms, render_ms, shown_ms, notify_ms, yield_ms, empty_ms, presents, slices);
                profile_start = now;
                disc_ms = render_ms = shown_ms = notify_ms = yield_ms = empty_ms = 0.0;
                presents = slices = 0;
            }
        }
    }
}
