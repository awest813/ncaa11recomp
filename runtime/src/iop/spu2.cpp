#include "spu2.hpp"
#include "spu2_gaussian.hpp"
#include "spu2_reverb.hpp"

#include "hw.hpp"
#include "iop.hpp"
#include "kernel.hpp"

#include "ps2/state.hpp"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cmath>
#include <cstring>
#include <deque>
#include <functional>
#include <vector>

namespace ps2::iop::spu2 {

namespace {

constexpr std::uint32_t kRamWords = 1u << 20;
constexpr std::uint32_t kRamMask = kRamWords - 1;
constexpr std::uint64_t kCyclesPerSample = 768;
constexpr unsigned kBatch = 1;
constexpr unsigned kOutputFrames = 32;
constexpr unsigned kInputFrames = 512;
constexpr std::uint32_t kInputBase[2] = {0x2000u, 0x2400u};
constexpr unsigned kSpuLine = 9;
constexpr std::uint32_t kRingWords = 0x200;
static_assert(kRingWords % kBatch == 0, "a batch must not straddle the ring end");

enum Phase { kOff, kAttack, kDecay, kSustain, kRelease };

struct Envelope {
    int counter = 0; // Q15 phase clock; versions through 13 stored elapsed ticks
    std::int32_t level = 0;

    static int increment(int rate, bool exponential, std::int32_t level) {
        int value = 0x8000 >> std::max(0, (rate >> 2) - 11);
        if (exponential && level > 0x6000) value >>= 2;
        return std::max(1, value);
    }

    void step(int rate, bool decrease, bool exponential) {
        const int shift = rate >> 2;
        counter += increment(rate, exponential && !decrease, level);
        if (counter < 0x8000) return;
        counter = 0;
        int delta = (decrease ? -8 + (rate & 3) : 7 - (rate & 3)) * (1 << std::max(0, 11 - shift));
        if (exponential && decrease) {
            // Signed fixed-point attenuation floors the product. Truncating
            // toward zero leaves quiet release/decay tails stuck above zero.
            const int product = delta * level;
            delta = (product - (product < 0 ? 0x7FFF : 0)) / 0x8000;
        }
        level = std::clamp(level + delta, 0, 0x7FFF);
    }
};

struct Sweep {
    int counter = 0; // Q15 volume-slide clock accumulator
    std::int32_t level = 0;

    void set(std::uint16_t reg) {
        if (!(reg & 0x8000u)) level = static_cast<std::int16_t>(reg << 1);
    }

    std::int32_t advance(std::uint16_t reg) {
        if (!(reg & 0x8000u)) { set(reg); return level; }
        const unsigned rate = reg & 0x7Fu, shift = rate >> 2;
        const bool down = reg & 0x2000u, exponential = reg & 0x4000u, negative = reg & 0x1000u;
        int interval = 1 << std::max(0, static_cast<int>(shift) - 11);
        const int step = static_cast<int>(rate & 3u);
        int delta = (down ? -8 + step : 7 - step) * (1 << std::max(0, 11 - static_cast<int>(shift)));
        if (exponential && !down && level > 0x6000) interval *= 4;
        if (exponential && down) {
            const int product = delta * level;
            // A sweep's scaled delta is signed 16-bit hardware arithmetic.
            delta = static_cast<std::int16_t>((product - (product < 0 ? 0x7FFF : 0)) / 0x8000);
        } else if (negative) delta = -delta;
        const int increment = rate == 0x7F ? 0 : std::max(1, 0x8000 / interval);
        counter += increment;
        if (counter >= 0x8000) {
            counter = 0;
            const int low = down && (exponential || !negative) ? 0 : -32768;
            const int high = down && negative && !exponential ? 0 : 32767;
            level = std::clamp(level + delta, low, high);
        }
        return level;
    }

    void migrate(std::uint16_t reg) {
        // Versions 2–9 stored elapsed samples, not a fractional sweep clock.
        if (!(reg & 0x8000u)) { counter = 0; set(reg); return; }
        int interval = 1 << std::max(0, static_cast<int>((reg & 0x7Fu) >> 2) - 11);
        if ((reg & 0x4000u) && !(reg & 0x2000u) && level > 0x6000) interval *= 4;
        counter = static_cast<int>(std::min<std::int64_t>(0x7FFF, static_cast<std::int64_t>(counter) * (0x8000 / interval)));
    }
};
static_assert(sizeof(Sweep) == sizeof(Envelope) && alignof(Sweep) == alignof(Envelope), "retain legacy voice layout");

struct Voice {
    std::uint16_t voll = 0, volr = 0, pitch = 0, adsr1 = 0, adsr2 = 0;
    Sweep vol[2];
    std::uint32_t ssa = 0, lsax = 0, next = 0, block[2] = {};
    bool lsax_written = false, key_on = false, end = false;
    Phase phase = kOff;
    Envelope env;
    std::int16_t buffer[56] = {};
    std::int32_t s1 = 0, s2 = 0;
    std::uint32_t position = 0;
};

struct Transfer {
    std::uint32_t madr = 0, bytes = 0;
    int channel = -1;
};

struct Core {
    Voice voices[24];
    std::uint16_t attr = 0, admas = 0;
    std::uint32_t irqa = 0x800u, tsa = 0;
    std::uint16_t mvol[2] = {0x3FFF, 0x3FFF}, bvol[2] = {0x7FFF, 0x7FFF}, avol[2] = {0x7FFF, 0x7FFF}, evol[2] = {};
    bool irq = false;
    std::int16_t input[kInputFrames][2] = {};
    unsigned input_read = 0, input_count = 0;
    std::deque<Transfer> transfers;
    std::uint16_t regs[0x200] = {};
};

std::vector<std::uint16_t> g_ram(kRamWords);
Core g_cores[2];
std::uint32_t g_statx_settling[2] = {};
struct DecodeFifo {
    std::int16_t samples[32] = {};
    unsigned head = 0, count = 0;
    std::uint16_t header = 0, reserved = 0;
};
static_assert(sizeof(DecodeFifo) == 76, "stable decoder snapshot layout");
DecodeFifo g_decode[2][24];
// Retained for versions 9/10 and their audible-window migration.
std::int16_t g_sample_history[2][24][3] = {};
Sweep g_master_volume[2][2];
ReverbState g_effects[2];
std::uint32_t g_effect_clock = 0;
struct NoiseState { std::uint32_t counter = 0, shift = 0; };
NoiseState g_noise[2];
std::int32_t g_voice_output[2][24] = {};

std::int16_t clock_noise(NoiseState &state, unsigned clock) {
    // Shared per-core LFSR, clocked even when no voice selects noise. The
    // six-bit ATTR clock has a coarse divider and a fractional increment.
    constexpr unsigned fraction[4] = {0, 84, 140, 180};
    const auto extra = fraction[clock & 3];
    state.counter += 0x10000u + extra;
    if ((state.counter & 0xFFFFu) >= 210u) state.counter += 0x10000u - extra;
    const auto period = (0x8000u >> (clock >> 2)) << 16;
    if (state.counter >= period) {
        state.counter %= period;
        const unsigned feedback = 1u ^ (state.shift >> 15) ^ (state.shift >> 12) ^ (state.shift >> 11) ^ (state.shift >> 10);
        state.shift = (state.shift << 1) | (feedback & 1u);
    }
    return static_cast<std::int16_t>(state.shift);
}

unsigned voice_core(const Voice &v) { return std::less<const Voice *>{}(&v, g_cores[1].voices) ? 0 : 1; }
DecodeFifo &decoder(const Voice &v) {
    const auto core = voice_core(v);
    return g_decode[core][&v - g_cores[core].voices];
}
std::int16_t *sample_history(const Voice &v) {
    const auto core = voice_core(v);
    return g_sample_history[core][&v - g_cores[core].voices];
}
std::uint16_t g_spdif_out = 0, g_spdif_mode = 0, g_spdif_media = 0;
std::vector<std::int16_t> g_audio;
bool g_record = false;
std::function<void(const std::int16_t *, std::size_t)> g_sink;
std::uint64_t g_next_tick = 0;
bool g_tick_pending = false;
std::uint16_t g_ring_position = 0;
std::int16_t g_output[kOutputFrames * 2] = {};
std::uint32_t g_output_frames = 0;
struct InputDma {
    // Each request fills one 256-sample channel half. 0x80 selects right,
    // 0x100 selects the upper half, and 0xFFFF waits for a playback request.
    std::uint16_t write_position = 0x100;
    std::uint32_t transferred = 0;
    std::uint64_t busy_until = 0;
    std::uint32_t generation = 0;
};
InputDma g_input_dma[2];

void complete_dma_status(int core) {
    auto &status = g_cores[core].regs[0x344 / 2];
    status &= ~0x400u;
    if (g_cores[core].attr & 0x30u) status |= 0x80u;
    g_input_dma[core].busy_until = 0;
}

void check_irq(std::uint32_t address, std::uint32_t words) {
    for (Core &k : g_cores) {
        if (!(k.attr & 0x40u) || k.irq) continue;
        if (((k.irqa - address) & kRamMask) >= words) continue;
        k.irq = true;
        static const bool trace = std::getenv("PS2_TRACE_SPU2") != nullptr;
        if (trace) std::fprintf(stderr, "[spu2] core %d irq at 0x%05X (access 0x%05X+%u) time %llu\n", static_cast<int>(&k - g_cores), k.irqa, address, words,
                                static_cast<unsigned long long>(kernel::now()));
        hw::raise_interrupt(kSpuLine);
    }
}

void key_on(Voice &v, DecodeFifo &fifo) {
    v.key_on = false;
    v.lsax_written = false;
    v.end = false;
    v.next = (v.ssa & ~7u) | 1u;
    v.block[0] = v.ssa & ~7u;
    v.s1 = v.s2 = 0;
    v.position = 0;
    v.phase = kAttack;
    v.env = Envelope{};
    fifo = DecodeFifo{};
}

std::int16_t clamp16(std::int32_t v);

// The IOP cannot change IRQ registers while a sample is being mixed. A match
// still goes through check_irq, which latches each core only once.
struct MixerIrqs {
    static std::uint32_t target(const Core &core) {
        return (core.attr & 0x40u) && !core.irq ? core.irqa & kRamMask : kRamWords;
    }
    std::uint32_t first = target(g_cores[0]), second = target(g_cores[1]);

    void check(std::uint32_t address) const {
        if (address == first || address == second) check_irq(address, 1);
    }
};

void fetch_samples(Voice &v, DecodeFifo &fifo, const MixerIrqs &irqs) {
    const unsigned block = v.next & ~7u;
    const std::uint16_t header = g_ram[block];
    const unsigned flags = header >> 8;
    irqs.check(block);
    if ((flags & 4u) && !v.lsax_written) v.lsax = block;
    if (fifo.count > 12) return;
    if ((v.next & 7u) == 1) fifo.header = header;
    if (v.phase != kOff) {
        // Decode only the fetched 16-bit word: four samples, with predictor
        // history carried across words and loops. The header is latched when
        // entering a block; loop flags are observed at the decoder address.
        static constexpr int filters[5][2] = {{0, 0}, {60, 0}, {115, -52}, {98, -55}, {122, -60}};
        const unsigned shift = fifo.header & 15u, filter = (fifo.header >> 4) & 15u;
        const int a = filter < 5 ? filters[filter][0] : 0, b = filter < 5 ? filters[filter][1] : 0;
        const unsigned word = g_ram[v.next];
        for (unsigned i = 0; i < 4; ++i) {
            int sample = static_cast<std::int16_t>(((word >> (i * 4)) & 15u) << 12) >> shift;
            sample = clamp16(sample + ((v.s1 * a + v.s2 * b + 32) >> 6));
            v.s2 = v.s1; v.s1 = sample;
            fifo.samples[(fifo.head + fifo.count + i) & 31u] = static_cast<std::int16_t>(sample);
        }
    }
    fifo.count += 4;
    irqs.check(v.next);
    v.next = (v.next + 1) & kRamMask;
    if (!(v.next & 7u)) {
        if (flags & 1u) {
            v.end = true;
            v.next = v.lsax & ~7u;
            if (!(flags & 2u)) { v.phase = kOff; v.env.level = 0; }
        }
        irqs.check(v.next);
        v.next = (v.next + 1) & kRamMask; // skip the next block's header
    }
    v.block[0] = v.next & ~7u;
}

void update_envelope(Voice &v) {
    Envelope &e = v.env;
    switch (v.phase) {
    case kAttack:
        e.step((v.adsr1 >> 8) & 0x7F, false, v.adsr1 & 0x8000u);
        if (e.level >= 0x7FFF) v.phase = kDecay;
        break;
    case kDecay:
        e.step(((v.adsr1 >> 4) & 0xF) << 2, true, true);
        if (e.level <= ((v.adsr1 & 0xF) + 1) * 0x800) v.phase = kSustain;
        break;
    case kSustain:
        e.step((v.adsr2 >> 6) & 0x7F, v.adsr2 & 0x4000u, v.adsr2 & 0x8000u);
        if (!e.level) v.phase = kOff;
        break;
    case kRelease:
        e.step((v.adsr2 & 0x1F) << 2, true, v.adsr2 & 0x20u);
        if (e.level <= 0) v.phase = kOff;
        break;
    default:
        break;
    }
}

int envelope_increment(const Voice &v) {
    switch (v.phase) {
    case kAttack: return Envelope::increment((v.adsr1 >> 8) & 0x7F, v.adsr1 & 0x8000u, v.env.level);
    case kDecay: return Envelope::increment(((v.adsr1 >> 4) & 0xF) << 2, false, v.env.level);
    case kSustain: return Envelope::increment((v.adsr2 >> 6) & 0x7F, (v.adsr2 & 0xC000u) == 0x8000u, v.env.level);
    case kRelease: return Envelope::increment((v.adsr2 & 0x1F) << 2, false, v.env.level);
    default: return 0x8000;
    }
}

std::int16_t clamp16(std::int32_t v) { return static_cast<std::int16_t>(std::clamp(v, -32768, 32767)); }

std::int32_t interpolate(const Voice &v, const DecodeFifo &fifo) {
    const unsigned phase = (v.position >> 4) & 0xFFu;
    const unsigned coefficients[4] = {255u - phase, 511u - phase, 256u + phase, phase};
    std::int32_t out = 0;
    for (unsigned tap = 0; tap < 4; ++tap)
        out += (static_cast<std::int32_t>(kGaussianRom[coefficients[tap]]) * fifo.samples[(fifo.head + tap) & 31u]) >> 15;
    return out;
}

void render_voice(Voice &v, DecodeFifo &fifo, const MixerIrqs &irqs, std::int32_t (*sum)[2], std::int32_t (*wet)[2], const std::uint32_t *gates, unsigned bit, std::int16_t *raw,
                  const std::int16_t *noise, bool modulated, std::int32_t *previous, std::int32_t &last_output) {
    if (v.key_on) key_on(v, fifo);
    for (unsigned n = 0; n < kBatch; ++n) {
        // Volume sweeps keep clocking even without an active ADSR/sample.
        const auto gain_l = v.vol[0].advance(v.voll), gain_r = v.vol[1].advance(v.volr);
        fetch_samples(v, fifo, irqs);
        std::int32_t out = 0;
        if (v.phase != kOff) {
            const auto sample = noise ? noise[n] : interpolate(v, fifo);
            update_envelope(v);
            out = sample * v.env.level >> 15;
            last_output = out;
        }
        if (raw) raw[n] = clamp16(out);
        const auto step = modulated
            ? std::clamp<std::int64_t>((static_cast<std::int64_t>(v.pitch) * (32768 + previous[n])) >> 15, 0, 0x3FFF)
            : std::min<std::uint32_t>(v.pitch, 0x3FFFu);
        v.position += static_cast<std::uint32_t>(step);
        // OutX precedes voice volume/routing. A stopped voice retains its
        // last OutX, as in the independent emulator reference.
        previous[n] = last_output;
        const unsigned consumed = v.position >> 12;
        v.position &= 0xFFFu;
        fifo.head = (fifo.head + consumed) & 31u;
        fifo.count -= consumed;
        if (!out) continue;
        const std::int32_t left = out * gain_l >> 15;
        const std::int32_t right = out * gain_r >> 15;
        if (gates[0] & bit) sum[n][0] += left;
        if (gates[1] & bit) sum[n][1] += right;
        if (gates[2] & bit) wet[n][0] += left;
        if (gates[3] & bit) wet[n][1] += right;
    }
}

void feed_input(int core) {
    Core &k = g_cores[core];
    auto &dma = g_input_dma[core];
    if (k.transfers.empty() || dma.write_position == 0xFFFF) return;
    Transfer &t = k.transfers.front();
    if (!t.bytes) return; // A copied burst can still be waiting for its completion clock.
    unsigned remaining = std::min(t.bytes / 2, 0x200u);
    bool left = !(dma.write_position & 0x80);
    if (!left) remaining = std::min(remaining, 0x100u);
    while (remaining) {
        const unsigned slot = (dma.write_position & 0x100u) | (left ? 0 : 0x200u);
        // Valid ADMA blocks contain whole channel bursts. Bound an incomplete
        // final burst too, so malformed DMA lengths cannot underflow or hang.
        const auto bytes = std::min(t.bytes, 0x200u);
        std::memcpy(&g_ram[kInputBase[core] + slot], ram_ptr(t.madr), bytes);
        dma.transferred += bytes;
        t.madr += bytes; t.bytes -= bytes;
        remaining -= std::min(remaining, 0x100u);
        left = !left; dma.write_position += 0x80;
    }
    if (!(dma.write_position & 0x80)) dma.write_position = 0xFFFF;
}

void render_input(int core, const MixerIrqs &irqs, std::int32_t &left, std::int32_t &right, std::int16_t &raw_l, std::int16_t &raw_r) {
    Core &k = g_cores[core];
    auto &dma = g_input_dma[core];
    const unsigned pos = g_ring_position;
    irqs.check(kInputBase[core] + pos);
    irqs.check(kInputBase[core] + 0x200 + pos);
    raw_l = static_cast<std::int16_t>(g_ram[kInputBase[core] + pos]);
    raw_r = static_cast<std::int16_t>(g_ram[kInputBase[core] + 0x200 + pos]);
    left += raw_l * static_cast<std::int16_t>(k.bvol[0]) >> 15;
    right += raw_r * static_cast<std::int16_t>(k.bvol[1]) >> 15;
    if (dma.transferred) {
        dma.transferred -= std::min(dma.transferred, 0x180u);
        if (!dma.transferred && !k.transfers.empty() && !k.transfers.front().bytes) {
            const auto channel = k.transfers.front().channel;
            k.transfers.pop_front();
            complete_dma_status(core);
            if (channel >= 0) kernel::schedule(kernel::now(), kernel::Job{kernel::kJobDmaDone, static_cast<std::uint32_t>(channel), dma.generation});
        }
    }
    if (!(pos & 0x7Fu)) {
        if (pos == 0x100) dma.write_position = 0;
        else if (!pos) dma.write_position = 0x100;
        feed_input(core);
    }
}

std::int32_t scale_mix(std::int32_t sample, std::int32_t gain) {
    // Several loud voices can exceed 16-bit range before final saturation.
    // Their master-volume product must not wrap and invert the waveform.
    return static_cast<std::int32_t>((static_cast<std::int64_t>(sample) * gain) >> 15);
}

std::uint32_t effect_parameter(const Core &core, unsigned reg) {
    return (std::uint32_t(core.regs[reg / 2]) << 16) | core.regs[reg / 2 + 1];
}

std::int32_t reverb_filter(const std::int16_t *history, unsigned cursor, bool upsample) {
    // The 39-tap hardware filter is symmetric. All odd coefficients
    // except the center are zero. Doubling clips only the center tap.
    constexpr unsigned middle = kReverbFir.size() / 2;
    const unsigned first = cursor + 64u - kReverbFir.size();
    std::int64_t pairs = 0;
    for (unsigned tap = 0; tap < middle; tap += 2) {
        const int samples = history[(first + tap) & 63u] +
                            history[(first + 2 * middle - tap) & 63u];
        pairs += std::int64_t(samples) * kReverbFir[tap];
    }
    const auto center = history[(first + middle) & 63u];
    const std::int64_t sum = upsample ? 2 * pairs + 32767 * center
                                      : pairs + kReverbFir[middle] * center;
    return clamp16(static_cast<std::int32_t>(sum >> 15));
}

void render_reverb(int c, const MixerIrqs &irqs, const std::int32_t *input, std::int32_t *output) {
    const Core &core = g_cores[c];
    ReverbState &fx = g_effects[c];
    const auto start = effect_parameter(core, 0x2E0) & 0x3FFFFFu;
    const auto raw_end = effect_parameter(core, 0x33C) & 0x3FFFFFu;
    output[0] = output[1] = 0;
    if (start >= raw_end) return;
    const auto span = ((raw_end | 0xFFFFu) - start) + 1;
    const bool writing = core.attr & 0x80u;
    for (int channel = 0; channel < 2; ++channel) fx.input[channel][fx.cursor] = clamp16(input[channel]);
    const unsigned side = g_effect_clock & 1u;
    const auto address = [&](std::uint32_t offset) {
        const std::uint32_t relative = (g_effect_clock >> 1) + offset;
        return (start + relative % span) & kRamMask;
    };
    const auto at = [&](unsigned reg) { return address(effect_parameter(core, reg)); };
    const auto load = [&](std::uint32_t index) {
        if (writing) irqs.check(index);
        return static_cast<std::int16_t>(g_ram[index]);
    };
    const auto store = [&](std::uint32_t index, int value) {
        if (writing) { irqs.check(index); g_ram[index] = static_cast<std::uint16_t>(clamp16(value)); }
    };
    const auto coefficient = [&](unsigned i) { return static_cast<std::int16_t>(fx.coefficients[i]); };
    const unsigned same = effect_parameter(core, 0x2EC + side * 4), different = effect_parameter(core, 0x30C + side * 4);
    const auto same_old = load(address(same - 1)), diff_old = load(address(different - 1));
    const int source = scale_mix(reverb_filter(fx.input[side], fx.cursor, false), coefficient(8 + side));
    const int reflected_same = same_old + scale_mix(source + scale_mix(load(at(0x304 + side * 4)), coefficient(5)) - same_old, coefficient(0));
    const int reflected_diff = diff_old + scale_mix(source + scale_mix(load(at(side ? 0x324 : 0x328)), coefficient(5)) - diff_old, coefficient(0));
    int echo = 0;
    for (unsigned tap = 0; tap < 4; ++tap) {
        constexpr unsigned registers[4] = {0x2F4, 0x2FC, 0x314, 0x31C};
        echo += scale_mix(load(at(registers[tap] + side * 4)), coefficient(1 + tap));
    }
    int allpass[2];
    for (unsigned stage = 0; stage < 2; ++stage) {
        const auto destination = effect_parameter(core, 0x32C + stage * 8 + side * 4);
        const auto delayed = load(address(destination - effect_parameter(core, 0x2E4 + stage * 4)));
        allpass[stage] = echo - scale_mix(delayed, coefficient(6 + stage));
        echo = delayed + scale_mix(allpass[stage], coefficient(6 + stage));
    }
    // Keep all source reads ahead of the writes for this half-rate side.
    store(address(same), reflected_same); store(address(different), reflected_diff);
    store(at(0x32C + side * 4), allpass[0]); store(at(0x334 + side * 4), allpass[1]);
    fx.output[side][fx.cursor] = clamp16(echo);
    fx.output[1 - side][fx.cursor] = 0;
    fx.cursor = (fx.cursor + 1) & 63u;
    // A muted return still records every sample in its FIR history. Only
    // the final convolution is inaudible, including on the tick before unmute.
    for (int channel = 0; channel < 2; ++channel)
        if (core.evol[channel]) output[channel] = reverb_filter(fx.output[channel], fx.cursor, true);
}

// Each core streams every sample into fixed rings in SPU RAM, per core c at c*0x800: input L/R (core 1's input is core 0's
// output), voice 1, voice 3; at 0x1000+c*0x800: dry L/R, wet L/R. Those writes trip IRQA, and some games (Burnout 3:
// IRQA 0x400) use that as their audio clock. Each write follows the sample clock.
void write_rings(int core, const MixerIrqs &irqs, const std::int16_t (*rings)[kBatch]) {
    const auto pos = g_ring_position;
    for (std::uint32_t r = 0; r < 8; ++r) {
        // PS2 input lives at0x2000/0x2400. The PS1 CD input-capture areas
        // at0x000/0x200 are not written by the PS2 mixer.
        if (!core && r < 2) continue;
        const std::uint32_t at = (r < 4 ? 0u : 0x1000u) + core * 0x800u + (r & 3u) * kRingWords + pos;
        for (unsigned n = 0; n < kBatch; ++n) g_ram[at + n] = static_cast<std::uint16_t>(rings[r][n]);
        // Capture rings never cross the end of sound RAM.
        if (irqs.first - at < kBatch || irqs.second - at < kBatch) check_irq(at, kBatch);
    }
}

void tick() {
    // An MMIO access can catch up before its queued job is dispatched.
    if (!g_tick_pending || kernel::now() < g_next_tick) return;
    std::int16_t out[kBatch * 2];
    std::int32_t sum[2][kBatch][2] = {};
    std::int16_t rings[2][8][kBatch] = {};
    static const bool count = std::getenv("PS2_SPU2_COUNT") != nullptr;
    static std::uint64_t ticks = 0, active = 0, phases[5] = {};
    static const char *const mute = std::getenv("PS2_SPU2_MUTE");
    static const bool mute_music = mute && std::strcmp(mute, "music") == 0, mute_voices = mute && std::strcmp(mute, "voices") == 0;
    static const bool levels = std::getenv("PS2_SPU2_LEVELS") != nullptr;
    static double voice_energy = 0, music_energy = 0;
    static std::uint64_t level_samples = 0;
    std::int32_t voices[2][kBatch][2] = {};
    std::int32_t wet[2][kBatch][2] = {};
    const MixerIrqs irqs;
    std::int32_t master_gain[2][kBatch][2];
    for (int c = 0; c < 2; ++c) {
        const Core &core = g_cores[c];
        for (unsigned n = 0; n < kBatch; ++n)
            for (int s = 0; s < 2; ++s) master_gain[c][n][s] = g_master_volume[c][s].advance(core.mvol[s]);
        const auto mask = [&](unsigned at) { return core.regs[at / 2] | ((core.regs[at / 2 + 1] & 0xFFu) << 16); };
        const std::uint32_t gates[4] = {mask(0x188), mask(0x190), mask(0x18C), mask(0x194)};
        const auto modulation = mask(0x180), noise_mask = mask(0x184);
        std::int16_t noise[kBatch];
        std::int32_t previous[kBatch] = {};
        for (auto &value : noise) value = clock_noise(g_noise[c], (core.attr >> 8) & 63u);
        for (int i = 0; i < 24; ++i) {
            Voice &v = g_cores[c].voices[i];
            if (count && (v.key_on || v.phase != kOff)) {
                ++active;
                ++phases[v.phase];
            }
            render_voice(v, g_decode[c][i], irqs, sum[c], wet[c], gates, 1u << i, i == 1 ? rings[c][2] : i == 3 ? rings[c][3] : nullptr,
                         (noise_mask & (1u << i)) ? noise : nullptr, i && (modulation & (1u << i)), previous, g_voice_output[c][i]);
        }
        // Voice buses saturate before MMIX/input mixing and master gain.
        // Wet capture is the selected voice bus, not the reverb return.
        for (unsigned n = 0; n < kBatch; ++n) {
            rings[c][4][n] = clamp16(sum[c][n][0]);
            rings[c][5][n] = clamp16(sum[c][n][1]);
            rings[c][6][n] = clamp16(wet[c][n][0]);
            rings[c][7][n] = clamp16(wet[c][n][1]);
            for (int s = 0; s < 2; ++s) voices[c][n][s] = sum[c][n][s] = rings[c][4 + s][n];
        }
        std::int16_t unused[2];
        for (unsigned n = 0; n < kBatch; ++n)
            render_input(c, irqs, sum[c][n][0], sum[c][n][1], c ? unused[0] : rings[0][0][n], c ? unused[1] : rings[0][1][n]);
        for (unsigned n = 0; n < kBatch; ++n)
            for (int s = 0; s < 2; ++s) {
                const unsigned mmix = core.regs[0x198 / 2];
                const auto input = sum[c][n][s] - voices[c][n][s];
                const std::int32_t music = (mmix & (s ? 0x040u : 0x080u)) && !mute_music ? input : 0;
                wet[c][n][s] = ((mmix & (s ? 0x100u : 0x200u)) && !mute_voices ? rings[c][6 + s][n] : 0) +
                              ((mmix & (s ? 0x010u : 0x020u)) && !mute_music ? input : 0);
                if (!(mmix & (s ? 0x400u : 0x800u))) voices[c][n][s] = 0;
                const std::int32_t scale = master_gain[c][n][s];
                if (levels) {
                    const double v = static_cast<double>(scale_mix(voices[c][n][s], scale)), m = static_cast<double>(scale_mix(music, scale));
                    voice_energy += v * v;
                    music_energy += m * m;
                }
                if (mute_music) sum[c][n][s] = voices[c][n][s];
                else if (mute_voices) sum[c][n][s] = music;
                else sum[c][n][s] = voices[c][n][s] + music;
            }
    }
    if (levels && (level_samples += kBatch) >= 48000u * 2u) {
        std::fprintf(stderr, "[spu2] levels: voices %.0f, music %.0f, mvol core0 %04X/%04X core1 %04X/%04X\n", std::sqrt(voice_energy / static_cast<double>(level_samples * 2)),
                     std::sqrt(music_energy / static_cast<double>(level_samples * 2)), g_cores[0].mvol[0], g_cores[0].mvol[1], g_cores[1].mvol[0], g_cores[1].mvol[1]);
        voice_energy = music_energy = 0;
        level_samples = 0;
    }
    for (unsigned n = 0; n < kBatch; ++n) {
        ++g_effect_clock;
        std::int32_t external[2] = {};
        for (int c = 0; c < 2; ++c) {
            const Core &core = g_cores[c];
            std::int32_t dry[2], effect_input[2], result[2];
            for (int side = 0; side < 2; ++side) {
                const auto incoming = c ? scale_mix(external[side], static_cast<std::int16_t>(core.avol[side])) : 0;
                const auto mmix = core.regs[0x198 / 2];
                dry[side] = sum[c][n][side] + ((mmix & (side ? 4u : 8u)) ? incoming : 0);
                effect_input[side] = wet[c][n][side] + ((mmix & (side ? 1u : 2u)) ? incoming : 0);
            }
            render_reverb(c, irqs, effect_input, result);
            for (int side = 0; side < 2; ++side) {
                const auto mixed = dry[side] + scale_mix(result[side], static_cast<std::int16_t>(core.evol[side]));
                const auto sample = clamp16(scale_mix(clamp16(mixed), master_gain[c][n][side]));
                if (!c) rings[1][side][n] = external[side] = sample;
                else out[n * 2 + side] = sample;
            }
        }
    }
    write_rings(0, irqs, rings[0]);
    write_rings(1, irqs, rings[1]);
    if (count && ++ticks % 15000 == 0)
        std::fprintf(stderr, "[spu2] %.1f voices per batch (attack %.1f decay %.1f sustain %.1f release %.1f)\n", static_cast<double>(active) / ticks,
                     static_cast<double>(phases[1]) / ticks, static_cast<double>(phases[2]) / ticks, static_cast<double>(phases[3]) / ticks, static_cast<double>(phases[4]) / ticks);
    g_output[g_output_frames * 2] = out[0];
    g_output[g_output_frames * 2 + 1] = out[1];
    if (++g_output_frames == kOutputFrames) {
        if (g_record) g_audio.insert(g_audio.end(), g_output, g_output + kOutputFrames * 2);
        if (g_sink) g_sink(g_output, kOutputFrames);
        g_output_frames = 0;
    }
    g_ring_position = (g_ring_position + 1u) & (kRingWords - 1u);
    feed_input(0);
    feed_input(1);
    g_next_tick += kBatch * kCyclesPerSample;
    kernel::schedule(g_next_tick, kernel::Job{kernel::kJobSpuTick});
}

void keep_ticking() {
    if (g_tick_pending) {
        // Register and DMA accesses at a sample boundary observe that sample
        // before applying the write, matching the console-clock ordering.
        while (g_next_tick <= kernel::now()) tick();
        for (int core = 0; core < 2; ++core)
            if (g_input_dma[core].busy_until && g_input_dma[core].busy_until <= kernel::now()) complete_dma_status(core);
        return;
    }
    g_tick_pending = true;
    g_next_tick = (kernel::now() / kCyclesPerSample + 1u) * kCyclesPerSample;
    kernel::schedule(g_next_tick, kernel::Job{kernel::kJobSpuTick});
}

std::uint32_t set_hi(std::uint32_t address, std::uint32_t v) { return ((v & 0xFu) << 16) | (address & 0xFFFFu); }
std::uint32_t set_lo(std::uint32_t address, std::uint32_t v) { return (address & 0xF0000u) | (v & 0xFFFFu); }

std::uint32_t read_voice(Core &k, std::uint32_t off) {
    if (off < 0x180u) {
        const Voice &v = k.voices[off >> 4];
        switch (off & 0xFu) {
        case 0x0: return v.voll;
        case 0x2: return v.volr;
        case 0x4: return v.pitch;
        case 0x6: return v.adsr1;
        case 0x8: return v.adsr2;
        case 0xA: return static_cast<std::uint32_t>(v.env.level);
        case 0xC: return static_cast<std::uint32_t>(v.vol[0].level);
        default: return static_cast<std::uint32_t>(v.vol[1].level);
        }
    }
    const Voice &v = k.voices[(off - 0x1C0u) / 12];
    const std::uint32_t nax = v.next;
    switch ((off - 0x1C0u) % 12) {
    case 0: return v.ssa >> 16;
    case 2: return v.ssa & 0xFFFFu;
    case 4: return v.lsax >> 16;
    case 6: return v.lsax & 0xFFFFu;
    case 8: return nax >> 16;
    default: return nax & 0xFFFFu;
    }
}

void write_voice(Core &k, std::uint32_t off, std::uint32_t value) {
    if (off < 0x180u) {
        Voice &v = k.voices[off >> 4];
        switch (off & 0xFu) {
        case 0x0:
            v.voll = static_cast<std::uint16_t>(value);
            if (!(value & 0x8000u)) v.vol[0].level = static_cast<std::int16_t>(value << 1);
            break;
        case 0x2:
            v.volr = static_cast<std::uint16_t>(value);
            if (!(value & 0x8000u)) v.vol[1].level = static_cast<std::int16_t>(value << 1);
            break;
        case 0x4: v.pitch = static_cast<std::uint16_t>(value); break;
        case 0x6: v.adsr1 = static_cast<std::uint16_t>(value); break;
        case 0x8: v.adsr2 = static_cast<std::uint16_t>(value); break;
        case 0xA: v.env.level = static_cast<std::int16_t>(value); break;
        default: break;
        }
        return;
    }
    Voice &v = k.voices[(off - 0x1C0u) / 12];
    switch ((off - 0x1C0u) % 12) {
    case 0: v.ssa = set_hi(v.ssa, value); break;
    case 2: v.ssa = set_lo(v.ssa, value & 0xFFF8u); break;
    case 4: v.lsax = set_hi(v.lsax, value); v.lsax_written = true; break;
    case 6: v.lsax = set_lo(v.lsax, value & 0xFFF8u); v.lsax_written = true; break;
    case 8: v.next = set_hi(v.next & ~7u, value) | 1u; decoder(v).header = g_ram[v.next & ~7u]; break;
    default: v.next = set_lo(v.next, value & 0xFFF8u) | 1u; decoder(v).header = g_ram[v.next & ~7u]; break;
    }
}

void key(Core &k, std::uint32_t mask, bool on) {
    for (int i = 0; i < 24; ++i) {
        if (!(mask & (1u << i))) continue;
        Voice &v = k.voices[i];
        if (on) v.key_on = true;
        else if (v.key_on) v.key_on = false;
        else if (v.phase != kOff) { v.phase = kRelease; v.env.counter = 0; }
    }
}

std::uint32_t read_core(int core, std::uint32_t off) {
    Core &k = g_cores[core];
    if (off < 0x180u || (off >= 0x1C0u && off < 0x2E0u)) return read_voice(k, off);
    switch (off) {
    case 0x19A: return k.attr;
    case 0x19C: return k.irqa >> 16;
    case 0x19E: return k.irqa & 0xFFFFu;
    case 0x1A8: return k.tsa >> 16;
    case 0x1AA: return k.tsa & 0xFFFFu;
    case 0x1B0: return k.admas;
    case 0x340:
    case 0x342: {
        std::uint32_t endx = 0;
        for (int i = 0; i < 24; ++i)
            if (k.voices[i].end) endx |= 1u << i;
        return off == 0x340 ? endx & 0xFFFFu : endx >> 16;
    }
    case 0x344:
        if (!(k.regs[0x344 / 2] & 0x400u) && g_statx_settling[core]) {
            --g_statx_settling[core];
            return 0;
        }
        return k.regs[0x344 / 2];
    default: return k.regs[off >> 1];
    }
}

void write_core(int core, std::uint32_t off, std::uint32_t value) {
    Core &k = g_cores[core];
    static const bool trace = std::getenv("PS2_TRACE_SPU2") != nullptr;
    if (trace && off >= 0x180u && !(off >= 0x1C0u && off < 0x2E0u) && off != 0x1AC)
        std::fprintf(stderr, "[spu2] core %d reg 0x%03X = 0x%04X\n", core, off, value);
    if (off < 0x180u || (off >= 0x1C0u && off < 0x2E0u)) {
        write_voice(k, off, value);
        return;
    }
    if (off == 0x33E) return; // EEA low word is not writable
    k.regs[off >> 1] = static_cast<std::uint16_t>(value);
    if (off == 0x33C) k.regs[0x33E / 2] = 0xFFFF;
    switch (off) {
    case 0x19A:
        // Ready follows DMA mode, not a number of status-register reads.
        if (!(value & 0x30u) && !(k.regs[0x344 / 2] & 0x400u)) k.regs[0x344 / 2] &= ~0x80u;
        else if (!(k.attr & 0x30u) && (value & 0x30u)) k.regs[0x344 / 2] |= 0x80u;
        k.attr = static_cast<std::uint16_t>(value);
        if (!(value & 0x40u)) k.irq = false;
        break;
    case 0x19C: k.irqa = set_hi(k.irqa, value); break;
    case 0x19E: k.irqa = set_lo(k.irqa, value); break;
    case 0x1A0: key(k, value, true); break;
    case 0x1A2: key(k, value << 16, true); break;
    case 0x1A4: key(k, value, false); break;
    case 0x1A6: key(k, value << 16, false); break;
    case 0x1A8: k.tsa = set_hi(k.tsa, value); break;
    case 0x1AA: k.tsa = set_lo(k.tsa, value); break;
    case 0x1AC:
        check_irq(k.tsa, 1);
        g_ram[k.tsa] = static_cast<std::uint16_t>(value);
        k.tsa = (k.tsa + 1) & kRamMask;
        break;
    case 0x1B0:
        k.admas = static_cast<std::uint16_t>(value);
        if (!value) k.input_count = k.input_read = 0;
        break;
    case 0x340:
        for (int i = 0; i < 16; ++i) k.voices[i].end = false;
        break;
    case 0x342:
        for (int i = 16; i < 24; ++i) k.voices[i].end = false;
        break;
    default: break;
    }
}

std::uint16_t *master_reg(int core, std::uint32_t off) {
    Core &k = g_cores[core];
    switch (off) {
    case 0x0: return &k.mvol[0];
    case 0x2: return &k.mvol[1];
    case 0x4: return &k.evol[0];
    case 0x6: return &k.evol[1];
    case 0x8: return &k.avol[0];
    case 0xA: return &k.avol[1];
    case 0xC: return &k.bvol[0];
    case 0xE: return &k.bvol[1];
    default:
        if (off >= 0x14 && off <= 0x26) return &g_effects[core].coefficients[(off - 0x14) / 2];
        return nullptr;
    }
}

std::uint32_t read_global(std::uint32_t off) {
    switch (off) {
    case 0x7C0: return g_spdif_out;
    case 0x7C2: return (g_cores[0].irq ? 4u : 0u) | (g_cores[1].irq ? 8u : 0u);
    case 0x7C6: return g_spdif_mode;
    case 0x7C8: return g_spdif_media;
    default: return 0;
    }
}

void write_global(std::uint32_t off, std::uint32_t value) {
    switch (off) {
    case 0x7C0: g_spdif_out = static_cast<std::uint16_t>(value); break;
    case 0x7C6: g_spdif_mode = static_cast<std::uint16_t>(value); break;
    case 0x7C8: g_spdif_media = static_cast<std::uint16_t>(value); break;
    default: break;
    }
}

}

void reset() {
    kernel::register_job(kernel::kJobSpuTick, [](const kernel::Job &) { tick(); });
    std::fill(g_ram.begin(), g_ram.end(), 0);
    for (Core &k : g_cores) { k = Core{}; k.regs[0x344 / 2] = 0x80; }
    for (auto &core : g_master_volume)
        for (Sweep &volume : core) { volume = Sweep{}; volume.set(0x3FFF); }
    for (auto &core : g_decode) for (auto &fifo : core) fifo = DecodeFifo{};
    for (auto &core : g_cores) for (auto &voice : core.voices) voice.next = 1;
    std::memset(g_sample_history, 0, sizeof g_sample_history);
    for (auto &fx : g_effects) fx = ReverbState{};
    g_effect_clock = 0;
    for (auto &noise : g_noise) noise = NoiseState{};
    std::memset(g_voice_output, 0, sizeof g_voice_output);
    g_spdif_out = g_spdif_mode = g_spdif_media = 0;
    g_audio.clear();
    g_record = std::getenv("PS2_DUMP_AUDIO") != nullptr;
    g_next_tick = 0;
    g_tick_pending = false;
    g_ring_position = 0;
    std::memset(g_output, 0, sizeof g_output);
    g_output_frames = 0;
    for (auto &dma : g_input_dma) dma = InputDma{};
    std::memset(g_statx_settling, 0, sizeof g_statx_settling);
}

void start_clock() { keep_ticking(); }

std::uint16_t *ram() { return g_ram.data(); }

std::uint32_t read(std::uint32_t a, unsigned size) {
    keep_ticking();
    const std::uint32_t off = a & 0x7FEu;
    std::uint32_t value = 0;
    if (off < 0x760u) value = read_core((off & 0x400u) ? 1 : 0, off & 0x3FEu);
    else if (off < 0x7B0u) {
        const unsigned core = (off - 0x760u) / 0x28, reg_offset = (off - 0x760u) % 0x28;
        if (reg_offset == 0x10 || reg_offset == 0x12) value = static_cast<std::uint16_t>(g_master_volume[core][(reg_offset - 0x10) / 2].level);
        else if (const std::uint16_t *reg = master_reg(core, reg_offset)) value = *reg;
    } else value = read_global(off);
    if (size == 4) value |= read(a + 2, 2) << 16;
    return value;
}

void write(std::uint32_t a, std::uint32_t v, unsigned size) {
    keep_ticking();
    if (size == 4) {
        write(a, v & 0xFFFFu, 2);
        write(a + 2, v >> 16, 2);
        return;
    }
    const std::uint32_t off = a & 0x7FEu;
    v &= 0xFFFFu;
    if (off < 0x760u) write_core((off & 0x400u) ? 1 : 0, off & 0x3FEu, v);
    else if (off < 0x7B0u) {
        const unsigned core = (off - 0x760u) / 0x28, reg_offset = (off - 0x760u) % 0x28;
        if (std::uint16_t *reg = master_reg(core, reg_offset)) *reg = static_cast<std::uint16_t>(v);
        if (reg_offset <= 2) g_master_volume[core][reg_offset / 2].set(static_cast<std::uint16_t>(v));
    } else write_global(off, v);
}

void dma(int core, std::uint32_t madr, std::uint32_t words, bool to_spu, int channel) {
    keep_ticking();
    Core &k = g_cores[core];
    ++g_input_dma[core].generation;
    if (!words) {
        // Even an empty bus request has a completion clock. It clears ready
        // without asserting busy, and must also finish without a DMAC channel.
        k.regs[0x344 / 2] &= ~0x80u;
        g_input_dma[core].busy_until = kernel::now() + 24;
        if (channel >= 0) kernel::schedule(g_input_dma[core].busy_until, kernel::Job{kernel::kJobDmaDone, static_cast<std::uint32_t>(channel), g_input_dma[core].generation});
        return;
    }
    if (to_spu && (k.admas & (1u << core))) {
        // ADMA blocks smaller than one channel half do not fill input RAM;
        // their bus transaction still completes after its normal delay.
        if (words < 0x80) {
            if (channel >= 0) kernel::schedule(kernel::now() + 48ull * words, kernel::Job{kernel::kJobDmaDone, static_cast<std::uint32_t>(channel), g_input_dma[core].generation});
            return;
        }
        k.transfers.push_back(Transfer{madr, words * 4, channel});
        feed_input(core);
        return;
    }
    const std::uint32_t halfwords = words * 2;
    g_input_dma[core].busy_until = kernel::now() + 48ull * words;
    k.regs[0x344 / 2] = (k.regs[0x344 / 2] & ~0x80u) | 0x400u;
    if (to_spu) check_irq(k.tsa, halfwords);
    for (std::uint32_t i = 0; i < halfwords; ++i) {
        std::uint16_t *spu = &g_ram[(k.tsa + i) & kRamMask];
        std::uint8_t *iop = ram_ptr(madr + i * 2);
        if (to_spu) std::memcpy(spu, iop, 2);
        else std::memcpy(iop, spu, 2);
    }
    k.tsa = (k.tsa + halfwords) & kRamMask;
    if (channel >= 0) kernel::schedule(g_input_dma[core].busy_until, kernel::Job{kernel::kJobDmaDone, static_cast<std::uint32_t>(channel), g_input_dma[core].generation});
}

void stop_dma(int core) {
    ++g_input_dma[core].generation;
    g_cores[core].transfers.clear();
    g_input_dma[core].transferred = 0;
    g_input_dma[core].busy_until = 0;
    complete_dma_status(core);
}

bool finish_dma(int core, std::uint32_t generation) {
    if (generation != g_input_dma[core].generation) return false;
    // Pre18 jobs carry token0. Their remaining bus/refill state can still
    // reject a stale completion without inventing an unavailable generation.
    if (!generation && (g_input_dma[core].busy_until > kernel::now() ||
        !g_cores[core].transfers.empty() || g_input_dma[core].transferred)) return false;
    complete_dma_status(core);
    return true;
}

void set_sink(std::function<void(const std::int16_t *, std::size_t)> sink) { g_sink = std::move(sink); }

void dump_voices() {
    for (int c = 0; c < 2; ++c)
        for (int i = 0; i < 24; ++i) {
            const Voice &v = g_cores[c].voices[i];
            if (v.phase == kOff && !v.end) continue;
            const std::uint16_t header = g_ram[v.block[0] & kRamMask];
            std::fprintf(stderr, "[spu2] core %d voice %d phase %d ssa 0x%05X lsax 0x%05X block 0x%05X flags %X next 0x%05X pitch 0x%04X env %d end %d\n", c, i,
                         static_cast<int>(v.phase), v.ssa, v.lsax, v.block[0], header >> 8, v.next, v.pitch, v.env.level, v.end ? 1 : 0);
        }
}

void dump_audio(const char *path) {
    std::FILE *f = std::fopen(path, "wb");
    if (!f) return;
    // Reference captures include the final partial host block. Do not flush
    // the live sink or disturb the pending samples of a saved game.
    const char *tail = std::getenv("PS2_DUMP_AUDIO_TAIL");
    const unsigned pending = tail && std::strcmp(tail, "1") == 0 ? g_output_frames * 2 : 0;
    const std::uint32_t bytes = static_cast<std::uint32_t>((g_audio.size() + pending) * 2);
    const std::uint32_t header[] = {0x46464952u, 36 + bytes, 0x45564157u, 0x20746D66u, 16,         0x00020001u,
                                    48000,       48000 * 4,  0x00100004u, 0x61746164u, bytes};
    std::fwrite(header, 4, sizeof header / 4, f);
    std::fwrite(g_audio.data(), 2, g_audio.size(), f);
    if (pending) std::fwrite(g_output, 2, pending, f);
    std::fclose(f);
}

}

namespace ps2::iop::spu2 {

void state(ps2::state::Stream &s) {
    s.tag("spu2");
    s.vec(g_ram);
    for (Core &k : g_cores) {
        if (s.saving() && s.version() < 14) {
            // Legacy formats cannot represent progress accumulated at more
            // than one rate. Export whole ticks at the current rate without
            // mutating the live Q15 clock.
            Voice voices[24];
            std::memcpy(voices, k.voices, sizeof voices);
            for (auto &v : voices) v.env.counter /= envelope_increment(v);
            s.pod(voices);
        } else {
            s.pod(k.voices);
            if (s.loading() && s.version() < 14)
                for (auto &v : k.voices)
                    v.env.counter = static_cast<int>(std::clamp<std::int64_t>(
                        std::int64_t(v.env.counter) * envelope_increment(v), 0, 0x7FFF));
        }
        s.pod(k.attr);
        s.pod(k.admas);
        s.pod(k.irqa);
        s.pod(k.tsa);
        s.pod(k.mvol);
        s.pod(k.bvol);
        s.pod(k.avol);
        s.pod(k.evol);
        s.pod(k.irq);
        s.pod(k.input);
        s.pod(k.input_read);
        s.pod(k.input_count);
        s.deque(k.transfers, [&s](Transfer &t) {
            s.pod(t.madr);
            s.pod(t.bytes);
            s.pod(t.channel);
        });
        s.pod(k.regs);
    }
    s.pod(g_spdif_out);
    s.pod(g_spdif_mode);
    s.pod(g_spdif_media);
    s.pod(g_next_tick);
    s.pod(g_tick_pending);
    if (s.version() >= 9) s.pod(g_sample_history);
    else if (s.loading()) std::memset(g_sample_history, 0, sizeof g_sample_history);
    if (s.version() >= 10) s.pod(g_master_volume);
    else if (s.loading())
        for (int c = 0; c < 2; ++c) {
            for (auto &voice : g_cores[c].voices) {
                voice.vol[0].migrate(voice.voll);
                voice.vol[1].migrate(voice.volr);
            }
            for (int channel = 0; channel < 2; ++channel) {
                const auto reg = g_cores[c].mvol[channel];
                g_master_volume[c][channel] = Sweep{};
                if (reg & 0x8000u) g_master_volume[c][channel].level = 0x7FFF;
                else g_master_volume[c][channel].set(reg);
            }
        }
    if (s.version() >= 11) s.pod(g_decode);
    else if (s.loading())
        for (auto &core : g_cores) for (auto &voice : core.voices) {
            auto &fifo = decoder(voice);
            fifo = DecodeFifo{};
            const int index = static_cast<int>(voice.position >> 12);
            if (voice.phase != kOff) {
                // Retain the old audible four-tap window. Reconstruct a word-
                // aligned fetch position from the saved two-block decode buffer.
                const int end = (index + 12) & ~3;
                for (int at = index - 3; at < end; ++at)
                    fifo.samples[fifo.count++] = at < 0 ? sample_history(voice)[at + 3] : voice.buffer[at];
                voice.s1 = voice.buffer[end - 1]; voice.s2 = voice.buffer[end - 2];
                voice.next = (voice.block[end / 28] + 1 + (end % 28) / 4) & kRamMask;
            } else voice.next = (voice.block[0] + 1 + (voice.position >> 14)) & kRamMask;
            voice.block[0] = voice.next & ~7u;
            fifo.header = g_ram[voice.block[0]];
            voice.position &= 0xFFFu;
        }
    if (s.version() >= 12) { s.pod(g_effects); s.pod(g_effect_clock); }
    else if (s.loading()) {
        for (auto &fx : g_effects) fx = ReverbState{};
        constexpr auto legacy_frames = 32u;
        g_effect_clock = g_next_tick >= legacy_frames * kCyclesPerSample ? static_cast<std::uint32_t>(g_next_tick / kCyclesPerSample - legacy_frames) : 0;
    }
    if (s.version() >= 13) { s.pod(g_noise); s.pod(g_voice_output); }
    else if (s.loading()) {
        // Earlier runtimes did not generate noise or apply PMON, so their
        // historical LFSR/OutX state cannot be recovered.
        for (auto &noise : g_noise) noise = NoiseState{};
        std::memset(g_voice_output, 0, sizeof g_voice_output);
    }
    if (s.version() >= 16) {
        s.pod(g_ring_position);
        s.pod(g_output_frames);
        s.pod(g_output);
        if (s.loading() && (g_ring_position >= kRingWords || g_output_frames >= kOutputFrames))
            throw std::runtime_error("invalid SPU2 sample-clock state");
    } else if (s.loading()) {
        // Legacy states rendered whole32-frame blocks at their final deadline.
        // Retain their pending audible window and next ring write location.
        // Some imported sample deadlines precede now; catch them up once using
        // the saved DSP state, since their historical MMIO traffic is absent.
        constexpr auto legacy_cycles = 32u * kCyclesPerSample;
        g_ring_position = static_cast<std::uint16_t>((g_next_tick / legacy_cycles * 32u) & (kRingWords - 1u));
        g_output_frames = 0;
        std::memset(g_output, 0, sizeof g_output);
        if (g_tick_pending) {
            g_next_tick = g_next_tick >= 31u * kCyclesPerSample ? g_next_tick - 31u * kCyclesPerSample : 0;
            kernel::schedule(g_next_tick, kernel::Job{kernel::kJobSpuTick});
        } else keep_ticking();
    }
    if (s.version() >= 17) {
        for (auto &dma : g_input_dma) {
            s.pod(dma.write_position); s.pod(dma.transferred); s.pod(dma.busy_until);
            if (s.loading() && ((dma.write_position != 0xFFFF && (dma.write_position > 0x180 || (dma.write_position & 0x7F))) || dma.transferred > 0x400))
                throw std::runtime_error("invalid SPU2 input-DMA state");
        }
        s.pod(g_statx_settling);
        if (s.loading() && (g_statx_settling[0] > 16 || g_statx_settling[1] > 16))
            throw std::runtime_error("invalid SPU2 status settling state");
    } else if (s.loading()) {
        // Old states contain a private input FIFO rather than clocked input
        // RAM. Seed the unplayed window; subsequent refills use hardware halves.
        for (unsigned core = 0; core < 2; ++core) {
            auto &k = g_cores[core];
            g_input_dma[core] = InputDma{};
            g_input_dma[core].write_position = 0xFFFF;
            for (unsigned n = 0; n < kInputFrames; ++n) {
                const unsigned pos = (g_ring_position + n) & (kRingWords - 1);
                const unsigned source = (k.input_read + n) % kInputFrames;
                g_ram[kInputBase[core] + pos] = n < k.input_count ? static_cast<std::uint16_t>(k.input[source][0]) : 0;
                g_ram[kInputBase[core] + 0x200 + pos] = n < k.input_count ? static_cast<std::uint16_t>(k.input[source][1]) : 0;
            }
            k.input_count = k.input_read = 0;
            std::memset(k.input, 0, sizeof k.input);
        }
        std::memset(g_statx_settling, 0, sizeof g_statx_settling);
    }
    if (s.version() >= 18) {
        for (auto &dma : g_input_dma) s.pod(dma.generation);
    } else if (s.loading()) {
        // Older versions retained a read-count workaround, not STATX. Preserve
        // its pending zeros, then use mode/bus status for subsequent accesses.
        for (unsigned core = 0; core < 2; ++core) {
            g_input_dma[core].generation = 0; // Legacy pending DMA jobs have token0.
            g_cores[core].regs[0x344 / 2] = g_input_dma[core].busy_until > kernel::now() ? 0x400 : 0x80;
        }
    }
    if (s.loading() && std::getenv("PS2_TRACE_SPU2"))
        for (int c = 0; c < 2; ++c) {
            const Core &k = g_cores[c];
            std::fprintf(stderr, "[spu2] restored core %d ATTR %04X MMIX %04X VMIX L %02X%04X R %02X%04X wet L %02X%04X R %02X%04X MVOL %04X/%04X AVOL %04X/%04X BVOL %04X/%04X EVOL %04X/%04X\n",
                c, k.attr, k.regs[0x198 / 2], k.regs[0x18A / 2], k.regs[0x188 / 2], k.regs[0x192 / 2], k.regs[0x190 / 2],
                k.regs[0x18E / 2], k.regs[0x18C / 2], k.regs[0x196 / 2], k.regs[0x194 / 2],
                k.mvol[0], k.mvol[1], k.avol[0], k.avol[1], k.bvol[0], k.bvol[1], k.evol[0], k.evol[1]);
        }
}

}
