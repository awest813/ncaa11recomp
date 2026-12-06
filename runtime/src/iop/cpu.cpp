#include "iop.hpp"
#include "kernel.hpp"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace ps2::iop {

alignas(64) std::uint8_t g_ram[kRamSize + 16];
Cpu g_cpu;

namespace {

inline std::int32_t simm(std::uint32_t w) { return static_cast<std::int16_t>(w & 0xFFFFu); }

std::vector<std::uint8_t> g_probes;

bool load_probes() {
    const char *spec = std::getenv("PS2_IOP_PROBE");
    if (!spec) return false;
    g_probes.assign(kRamSize / 32, 0);
    for (const char *p = spec; *p;) {
        char *end = nullptr;
        const std::uint32_t a = static_cast<std::uint32_t>(std::strtoul(p, &end, 16)) & (kRamSize - 1);
        g_probes[a >> 5] |= static_cast<std::uint8_t>(1u << ((a >> 2) & 7u));
        p = *end ? end + 1 : end;
    }
    return true;
}

void probe(const Cpu &c, std::uint32_t pc) {
    const kernel::Thread *t = kernel::current();
    std::fprintf(stderr, "[iop-probe] 0x%08X a0 %08X a1 %08X a2 %08X a3 %08X v0 %08X v1 %08X s0 %08X s1 %08X ra %08X thread %d time %llu\n", pc, c.r[4], c.r[5], c.r[6],
                 c.r[7], c.r[2], c.r[3], c.r[16], c.r[17], c.r[31], t ? t->id : 0, static_cast<unsigned long long>(kernel::now()));
    static const char *reg = std::getenv("PS2_IOP_PROBE_MEM");
    if (reg) {
        const std::uint32_t base = phys(c.r[std::atoi(reg) & 31]);
        if (base + 64 <= kRamSize) {
            std::fprintf(stderr, "[iop-probe]   r%s:", reg);
            for (std::uint32_t i = 0; i < 16; ++i) std::fprintf(stderr, " %08X", ram32(base + i * 4));
            std::fprintf(stderr, "\n");
        }
    }
}

void bad(Cpu &c, std::uint32_t pc, std::uint32_t w) {
    std::fprintf(stderr, "[iop] unknown instruction %08X at 0x%08X (ra 0x%08X)\n", w, pc, c.r[31]);
    kernel::fault("unknown instruction");
}

}

std::uint32_t fetch(std::uint32_t pc) {
    const std::uint32_t p = phys(pc);
    if (p < 0x00800000u) return ram32(p);
    return kernel::fetch_special(pc);
}

#ifdef PS2_IOP_MIXER
static bool mixer_ram_fits(std::uint32_t address, std::size_t bytes) {
    const auto at = phys(address);
    return at < kRamSize && bytes <= kRamSize - at;
}

// SNDDRV loads eight words before each group of eight stores. Keeping both
// transfers separate preserves the guest result even when buffers overlap.
static bool run_audio_copy(Cpu &c, std::int64_t &budget) {
    constexpr std::uint32_t code[] = {
        0x8ca80000, 0x8ca90004, 0x8caa0008, 0x8cab000c, 0x8cac0010, 0x8cad0014,
        0x8cae0018, 0x8caf001c, 0xac880000, 0xac890004, 0xac8a0008, 0xac8b000c,
        0xac8c0010, 0xac8d0014, 0xac8e0018, 0xac8f001c, 0x8ca80020, 0x8ca90024,
        0x8caa0028, 0x8cab002c, 0x8cac0030, 0x8cad0034, 0x8cae0038, 0x8caf003c,
        0xac880020, 0xac890024, 0xac8a0028, 0xac8b002c, 0xac8c0030, 0xac8d0034,
        0xac8e0038, 0xac8f003c, 0x20c6ffc0, 0x20a50040, 0x04c1ffdd, 0x20840040,
    };
    constexpr int cycles = sizeof code / sizeof code[0];
    auto *r = c.r;
    if (budget < cycles - 1 || c.npc != c.pc + 4 || kernel::switch_pending() ||
        static_cast<std::int32_t>(r[6]) < 0 || !mixer_ram_fits(c.pc, sizeof code) ||
        std::memcmp(ram_ptr(c.pc), code, sizeof code)) return false;
    const auto count = std::min<std::int64_t>(1 + r[6] / 64, 1 + (budget - (cycles - 1)) / cycles);
    if (count > kRamSize / 64) return false;
    const auto bytes = static_cast<std::size_t>(count) * 64;
    if (!mixer_ram_fits(r[4], bytes) || !mixer_ram_fits(r[5], bytes) ||
        (phys(r[4]) < phys(c.pc) + sizeof code && phys(c.pc) < phys(r[4]) + bytes)) return false;
    auto *dst = ram_ptr(r[4]);
    const auto *src = ram_ptr(r[5]);
    if (phys(r[4]) + bytes <= phys(r[5]) || phys(r[5]) + bytes <= phys(r[4])) {
        std::memcpy(r + 8, src + bytes - 32, 32);
        std::memcpy(dst, src, bytes);
    } else {
        for (std::size_t at = 0; at < bytes; at += 32) {
            std::memcpy(r + 8, src + at, 32);
            std::memcpy(dst + at, r + 8, 32);
        }
    }
    r[4] += bytes;
    r[5] += bytes;
    r[6] -= bytes;
    r[0] = 0;
    if (static_cast<std::int32_t>(r[6]) < 0) c.pc += sizeof code;
    c.npc = c.pc + 4;
    budget -= count * cycles - 1;
    return true;
}

// This IRX loop filters a stream of samples using the previous output.
// Both stores precede the next iteration's loads, including aliased buffers.
static bool run_feedback_filter(Cpu &c, std::int64_t &budget) {
    constexpr std::uint32_t code[] = {
        0x8ca30000, 0x8ca20004, 0x00000000, 0x00620018, 0x8ca40008, 0x00001812,
        0x8cc20000, 0x00000000, 0x00820018, 0x2508ffff, 0x24c60004, 0x00002012,
        0x00641821, 0x00031a83, 0xaca30000, 0xace30000, 0x1500ffef, 0x24e70004,
    };
    constexpr int cycles = sizeof code / sizeof code[0];
    auto *r = c.r;
    if (budget < cycles - 1 || c.npc != c.pc + 4 || kernel::switch_pending() ||
        !mixer_ram_fits(c.pc, sizeof code) || std::memcmp(ram_ptr(c.pc), code, sizeof code)) return false;
    const auto count = std::min<std::int64_t>(r[8], 1 + (budget - (cycles - 1)) / cycles);
    if (!count || count > kRamSize / 4) return false;
    const auto bytes = static_cast<std::size_t>(count) * 4;
    if (!mixer_ram_fits(r[5], 12) || !mixer_ram_fits(r[6], bytes) || !mixer_ram_fits(r[7], bytes)) return false;
    const auto writes_code = [&](std::uint32_t address, std::size_t size) {
        return phys(address) < phys(c.pc) + sizeof code && phys(c.pc) < phys(address) + size;
    };
    if (writes_code(r[5], 4) || writes_code(r[7], bytes)) return false;

    for (std::int64_t i = 0; i < count; ++i) {
        const auto feedback = ram32(r[5]) * ram32(r[5] + 4);
        const auto gain = static_cast<std::int32_t>(ram32(r[5] + 8));
        r[2] = ram32(r[6]);
        const auto product = static_cast<std::int64_t>(gain) * static_cast<std::int32_t>(r[2]);
        c.hi = static_cast<std::uint64_t>(product) >> 32;
        c.lo = static_cast<std::uint32_t>(product);
        r[4] = c.lo;
        r[3] = static_cast<std::int32_t>(feedback + r[4]) >> 10;
        set_ram32(r[5], r[3]);
        set_ram32(r[7], r[3]);
        r[6] += 4;
        r[7] += 4;
    }
    r[8] -= static_cast<std::uint32_t>(count);
    r[0] = 0;
    if (!r[8]) c.pc += sizeof code;
    c.npc = c.pc + 4;
    budget -= count * cycles - 1;
    return true;
}

// Convert the mixer accumulator and interpolate the two samples between inputs.
// The guest takes 51 instructions on the common, unclipped path. Run clipped
// iterations in the interpreter so each saturation branch keeps its cycle cost.
static bool run_pcm_conversion(Cpu &c, std::int64_t &budget) {
    constexpr std::uint32_t code[] = {
        0x8d220000, 0x85440000, 0x000211c3, 0x00823021, 0x28c38000, 0x10600003,
        0x24037fff, 0x08019b11, 0xa4ac0000, 0x0066102a, 0x10400003, 0x00000000,
        0x08019b11, 0xa4a30000, 0xa4a60000, 0x8d230004, 0xad200000, 0x85440002,
        0x000319c3, 0x00833821, 0x00c71021, 0x00022043, 0x28838000, 0x10600003,
        0x24037fff, 0x08019b23, 0xa4ac0002, 0x0064102a, 0x10400003, 0x00000000,
        0x08019b23, 0xa4a30002, 0xa4a40002, 0x28e28000, 0x10400003, 0xad200004,
        0x08019b2f, 0xa4ac0004, 0x24037fff, 0x0067102a, 0x10400003, 0x00000000,
        0x08019b2f, 0xa4a30004, 0xa4a70004, 0x85430004, 0x8d220008, 0x00e31821,
        0x000211c3, 0x00621821, 0x00032043, 0x28828000, 0x10400003, 0x24037fff,
        0x08019b40, 0xa4ac0006, 0x0064102a, 0x10400003, 0x00000000, 0x08019b40,
        0xa4a30006, 0xa4a40006, 0x254a0004, 0x25290008, 0x25adfffc, 0x05a1ffbe,
        0x24a50008,
    };
    constexpr int cycles = 51;
    auto *r = c.r;
    if (budget < cycles - 1 || c.npc != c.pc + 4 || kernel::switch_pending() ||
        static_cast<std::int32_t>(r[13]) < 0 || !mixer_ram_fits(c.pc, sizeof code) ||
        std::memcmp(ram_ptr(c.pc), code, sizeof code)) return false;
    const auto count = std::min<std::int64_t>(1 + r[13] / 4, 1 + (budget - (cycles - 1)) / cycles);
    if (count > kRamSize / 8) return false;
    const auto bytes = static_cast<std::size_t>(count) * 8;
    if (!mixer_ram_fits(r[5], bytes) || !mixer_ram_fits(r[9], bytes + 4) ||
        !mixer_ram_fits(r[10], bytes / 2 + 2)) return false;
    const auto overlaps = [](std::uint32_t a, std::size_t n, std::uint32_t b, std::size_t m) {
        return phys(a) < phys(b) + m && phys(b) < phys(a) + n;
    };
    // Precompute all four samples only when stores cannot alter a later load.
    if (overlaps(r[5], bytes, r[9], bytes + 4) || overlaps(r[5], bytes, r[10], bytes / 2 + 2) ||
        overlaps(r[9], bytes, r[10], bytes / 2 + 2) || overlaps(r[5], bytes, c.pc, sizeof code) ||
        overlaps(r[9], bytes, c.pc, sizeof code)) return false;
    const auto sample = [](std::uint32_t pcm, std::uint32_t acc) {
        std::int16_t value;
        std::memcpy(&value, ram_ptr(pcm), sizeof value);
        return value + (static_cast<std::int32_t>(ram32(acc)) >> 7);
    };
    const auto fits = [](int v) { return v >= -32768 && v <= 32767; };
    std::int64_t done = 0;
    for (; done < count; ++done) {
        const int a = sample(r[10], r[9]);
        const int b = sample(r[10] + 2, r[9] + 4);
        const int middle = (a + b) >> 1;
        const int last = (b + sample(r[10] + 4, r[9] + 8)) >> 1;
        if (!fits(a) || !fits(b) || !fits(middle) || !fits(last)) break;
        const std::int16_t out[] = {static_cast<std::int16_t>(a), static_cast<std::int16_t>(middle),
                                    static_cast<std::int16_t>(b), static_cast<std::int16_t>(last)};
        std::memcpy(ram_ptr(r[5]), out, sizeof out);
        std::memset(ram_ptr(r[9]), 0, 8);
        r[2] = 0;
        r[3] = 32767;
        r[4] = last;
        r[6] = a;
        r[7] = b;
        r[5] += 8;
        r[9] += 8;
        r[10] += 4;
        r[13] -= 4;
    }
    if (!done) return false;
    r[0] = 0;
    if (static_cast<std::int32_t>(r[13]) < 0) c.pc += sizeof code;
    c.npc = c.pc + 4;
    budget -= done * cycles - 1;
    return true;
}

// Mix two interleaved channels and feed the results back into the delay buffer.
static bool run_stereo_delay(Cpu &c, std::int64_t &budget) {
    constexpr std::uint32_t code[] = {
        0x8d050000, 0x8e03002c, 0x00000000, 0x00a30018, 0x8d420000, 0x00002812,
        0x000529c3, 0x00a22821, 0xafa50018, 0x8d020004, 0x00000000, 0x00430018,
        0x00001012, 0x8e040030, 0x00000000, 0x00a40018, 0x8d430004, 0x000211c3,
        0x00431021, 0xafa2001c, 0x8d030000, 0x00002012, 0x000421c3, 0x00832021,
        0xad240000, 0x8e030030, 0x00000000, 0x00430018, 0x254a0008, 0x8d030004,
        0x00001012, 0x000211c3, 0x00431021, 0xad220004, 0xad050000, 0x8fa2001c,
        0x25290008, 0xad020004, 0x012c102b, 0x1440ffd8, 0x25080008,
    };
    constexpr int cycles = sizeof code / sizeof code[0];
    auto *r = c.r;
    if (budget < cycles - 1 || c.npc != c.pc + 4 || kernel::switch_pending() ||
        !mixer_ram_fits(c.pc, sizeof code) || std::memcmp(ram_ptr(c.pc), code, sizeof code)) return false;
    if (r[9] >= r[12]) return false;
    const std::int64_t remaining = (static_cast<std::int64_t>(r[12] - r[9]) + 7) / 8;
    const auto count = std::min(remaining, 1 + (budget - (cycles - 1)) / cycles);
    if (count > kRamSize / 8) return false;
    const auto bytes = static_cast<std::size_t>(count) * 8;
    const auto gains = r[16] + 44, scratch = r[29] + 24;
    if (!mixer_ram_fits(gains, 8) || !mixer_ram_fits(scratch, 8) ||
        !mixer_ram_fits(r[8], bytes) || !mixer_ram_fits(r[9], bytes) || !mixer_ram_fits(r[10], bytes)) return false;
    const auto writes_code = [&](std::uint32_t address, std::size_t size) {
        return phys(address) < phys(c.pc) + sizeof code && phys(c.pc) < phys(address) + size;
    };
    if (writes_code(scratch, 8) || writes_code(r[8], bytes) || writes_code(r[9], bytes)) return false;
    const auto scaled = [](std::uint32_t sample, std::uint32_t gain) {
        return static_cast<std::int32_t>(sample * gain) >> 7;
    };
    for (std::int64_t i = 0; i < count; ++i) {
        // Scratch, input, delay memory, output, and coefficients may alias.
        const auto gain = ram32(gains);
        r[5] = scaled(ram32(r[8]), gain) + ram32(r[10]);
        set_ram32(scratch, r[5]);
        const auto right = scaled(ram32(r[8] + 4), gain);
        const auto feedback = ram32(gains + 4);
        const auto mixed_right = right + ram32(r[10] + 4);
        set_ram32(scratch + 4, mixed_right);
        r[4] = scaled(r[5], feedback) + ram32(r[8]);
        set_ram32(r[9], r[4]);
        const auto last = static_cast<std::int64_t>(static_cast<std::int32_t>(mixed_right)) *
                          static_cast<std::int32_t>(ram32(gains + 4));
        c.hi = static_cast<std::uint64_t>(last) >> 32;
        c.lo = static_cast<std::uint32_t>(last);
        r[3] = ram32(r[8] + 4);
        set_ram32(r[9] + 4, (static_cast<std::int32_t>(c.lo) >> 7) + r[3]);
        set_ram32(r[8], r[5]);
        set_ram32(r[8] + 4, ram32(scratch + 4));
        r[8] += 8;
        r[9] += 8;
        r[10] += 8;
    }
    r[0] = 0;
    r[2] = r[9] < r[12];
    if (!r[2]) c.pc += sizeof code;
    c.npc = c.pc + 4;
    budget -= count * cycles - 1;
    return true;
}

// These IOP mixer loops use normal RAM and have eleven instructions per
// sample. Check the loaded program so an IRX overlay can replace either loop.
bool run_mixer_loop(Cpu &c, std::uint32_t word, std::int64_t &budget) {
    constexpr std::uint32_t scale[] = {
        0x8e03001c, 0x8cc20000, 0x00000000, 0x00620018, 0x24c60004, 0x2484ffff,
        0x00001812, 0x00031a03, 0xace30000, 0x1480fff6, 0x24e70004,
    };
    constexpr std::uint32_t mix[] = {
        0x00051080, 0x24a50001, 0x8e04001c, 0x8ce30000, 0x00441021, 0x8c440000,
        0x00b1102a, 0x00641821, 0xace30000, 0x1440fff6, 0x24e70004,
    };
    // The interpreter already charged the first instruction in this batch.
    const bool scaling = word == scale[0];
    auto *r = c.r;
    if (budget < 10 || c.npc != c.pc + 4 || kernel::switch_pending()) return false;
    if (!mixer_ram_fits(c.pc, sizeof scale) || !mixer_ram_fits(r[16] + 28, 4) ||
        std::memcmp(ram_ptr(c.pc), scaling ? scale : mix, sizeof scale)) return false;
    const auto param = r[16] + 28;
    const auto value = ram32(param);
    if (!scaling && (static_cast<std::int32_t>(r[5]) < 0 ||
                     static_cast<std::int32_t>(r[17]) <= static_cast<std::int32_t>(r[5]))) return false;
    const auto remaining = scaling ? r[4] : r[17] - r[5];
    const auto count = static_cast<std::uint32_t>(std::min<std::int64_t>(remaining, 1 + (budget - 10) / 11));
    if (!count) return false;
    const auto source = scaling ? r[6] : value + r[5] * 4;
    const std::uint64_t bytes = static_cast<std::uint64_t>(count) * 4;
    if (bytes > kRamSize || !mixer_ram_fits(source, bytes) || !mixer_ram_fits(r[7], bytes)) return false;
    const auto dst = phys(r[7]);
    const auto overlaps = [&](std::uint32_t addr, unsigned len) {
        const auto p = phys(addr);
        return p < dst + bytes && dst < p + len;
    };
    if (overlaps(c.pc, sizeof scale) || overlaps(param, 4)) return false;
    if (scaling) {
        std::int64_t product = 0;
        for (std::uint32_t i = 0; i < count; ++i) {
            r[2] = ram32(source + i * 4);
            product = static_cast<std::int64_t>(static_cast<std::int32_t>(value)) * static_cast<std::int32_t>(r[2]);
            r[3] = static_cast<std::int32_t>(static_cast<std::uint32_t>(product)) >> 8;
            set_ram32(r[7] + i * 4, r[3]);
        }
        c.hi = static_cast<std::uint64_t>(product) >> 32;
        c.lo = static_cast<std::uint32_t>(product);
        r[4] -= count;
        r[6] += count * 4;
    } else {
        for (std::uint32_t i = 0; i < count; ++i) {
            r[4] = ram32(source + i * 4);
            r[3] = ram32(r[7] + i * 4) + r[4];
            set_ram32(r[7] + i * 4, r[3]);
        }
        r[5] += count;
        r[2] = count != remaining;
    }
    r[7] += count * 4;
    r[0] = 0;
    if (count == remaining) c.pc += sizeof scale;
    c.npc = c.pc + 4;
    budget -= static_cast<std::int64_t>(count) * 11 - 1;
    return true;
}
#endif

void execute(Cpu &c, std::int64_t &budget) {
    static const bool probing = load_probes();
    while (budget-- > 0) {
        const std::uint32_t pc = c.pc;
        if (probing) {
            const std::uint32_t a = pc & (kRamSize - 1);
            if (g_probes[a >> 5] & (1u << ((a >> 2) & 7u))) probe(c, pc);
        }
        const std::uint32_t w = fetch(pc);
#ifdef PS2_IOP_MIXER
        if (!probing && (w == 0x8e03001c || w == 0x00051080) && run_mixer_loop(c, w, budget)) continue;
        if (!probing && w == 0x8ca80000 && run_audio_copy(c, budget)) continue;
        if (!probing && w == 0x8ca30000 && run_feedback_filter(c, budget)) continue;
        if (!probing && w == 0x8d220000 && run_pcm_conversion(c, budget)) continue;
        if (!probing && w == 0x8d050000 && run_stereo_delay(c, budget)) continue;
#endif
        c.pc = c.npc;
        c.npc += 4;
        const std::uint32_t rs = (w >> 21) & 31u, rt = (w >> 16) & 31u, rd = (w >> 11) & 31u, sa = (w >> 6) & 31u;
        std::uint32_t *r = c.r;
        switch (w >> 26) {
        case 0x00:
            switch (w & 63u) {
            case 0x00: r[rd] = r[rt] << sa; break;
            case 0x02: r[rd] = r[rt] >> sa; break;
            case 0x03: r[rd] = static_cast<std::uint32_t>(static_cast<std::int32_t>(r[rt]) >> sa); break;
            case 0x04: r[rd] = r[rt] << (r[rs] & 31u); break;
            case 0x06: r[rd] = r[rt] >> (r[rs] & 31u); break;
            case 0x07: r[rd] = static_cast<std::uint32_t>(static_cast<std::int32_t>(r[rt]) >> (r[rs] & 31u)); break;
            case 0x08: c.npc = r[rs]; break;
            case 0x09: { const std::uint32_t t = r[rs]; r[rd] = pc + 8; c.npc = t; break; }
            case 0x0C:
                kernel::syscall(c, pc);
                break;
            case 0x0D:
                std::fprintf(stderr, "[iop] break at 0x%08X\n", pc);
                break;
            case 0x0F: break;
            case 0x10: r[rd] = c.hi; break;
            case 0x11: c.hi = r[rs]; break;
            case 0x12: r[rd] = c.lo; break;
            case 0x13: c.lo = r[rs]; break;
            case 0x18: {
                const std::int64_t p = static_cast<std::int64_t>(static_cast<std::int32_t>(r[rs])) * static_cast<std::int32_t>(r[rt]);
                c.lo = static_cast<std::uint32_t>(p);
                c.hi = static_cast<std::uint32_t>(static_cast<std::uint64_t>(p) >> 32);
                break;
            }
            case 0x19: {
                const std::uint64_t p = static_cast<std::uint64_t>(r[rs]) * r[rt];
                c.lo = static_cast<std::uint32_t>(p);
                c.hi = static_cast<std::uint32_t>(p >> 32);
                break;
            }
            case 0x1A: {
                const auto n = static_cast<std::int32_t>(r[rs]), d = static_cast<std::int32_t>(r[rt]);
                if (d == 0) { c.lo = n < 0 ? 1u : 0xFFFFFFFFu; c.hi = static_cast<std::uint32_t>(n); }
                else if (n == INT32_MIN && d == -1) { c.lo = static_cast<std::uint32_t>(INT32_MIN); c.hi = 0; }
                else { c.lo = static_cast<std::uint32_t>(n / d); c.hi = static_cast<std::uint32_t>(n % d); }
                break;
            }
            case 0x1B:
                if (r[rt] == 0) { c.lo = 0xFFFFFFFFu; c.hi = r[rs]; }
                else { c.lo = r[rs] / r[rt]; c.hi = r[rs] % r[rt]; }
                break;
            case 0x20: case 0x21: r[rd] = r[rs] + r[rt]; break;
            case 0x22: case 0x23: r[rd] = r[rs] - r[rt]; break;
            case 0x24: r[rd] = r[rs] & r[rt]; break;
            case 0x25: r[rd] = r[rs] | r[rt]; break;
            case 0x26: r[rd] = r[rs] ^ r[rt]; break;
            case 0x27: r[rd] = ~(r[rs] | r[rt]); break;
            case 0x2A: r[rd] = static_cast<std::int32_t>(r[rs]) < static_cast<std::int32_t>(r[rt]); break;
            case 0x2B: r[rd] = r[rs] < r[rt]; break;
            default: bad(c, pc, w); return;
            }
            break;
        case 0x01: {
            const bool link = (rt & 0x1Eu) == 0x10u;
            const bool taken = (rt & 1u) ? static_cast<std::int32_t>(r[rs]) >= 0 : static_cast<std::int32_t>(r[rs]) < 0;
            if (link) r[31] = pc + 8;
            if (taken) c.npc = pc + 4 + (static_cast<std::uint32_t>(simm(w)) << 2);
            break;
        }
        case 0x02: c.npc = (pc & 0xF0000000u) | ((w & 0x03FFFFFFu) << 2); break;
        case 0x03: r[31] = pc + 8; c.npc = (pc & 0xF0000000u) | ((w & 0x03FFFFFFu) << 2); break;
        case 0x04: if (r[rs] == r[rt]) c.npc = pc + 4 + (static_cast<std::uint32_t>(simm(w)) << 2); break;
        case 0x05: if (r[rs] != r[rt]) c.npc = pc + 4 + (static_cast<std::uint32_t>(simm(w)) << 2); break;
        case 0x06: if (static_cast<std::int32_t>(r[rs]) <= 0) c.npc = pc + 4 + (static_cast<std::uint32_t>(simm(w)) << 2); break;
        case 0x07: if (static_cast<std::int32_t>(r[rs]) > 0) c.npc = pc + 4 + (static_cast<std::uint32_t>(simm(w)) << 2); break;
        case 0x08: case 0x09: r[rt] = r[rs] + static_cast<std::uint32_t>(simm(w)); break;
        case 0x0A: r[rt] = static_cast<std::int32_t>(r[rs]) < simm(w); break;
        case 0x0B: r[rt] = r[rs] < static_cast<std::uint32_t>(simm(w)); break;
        case 0x0C: r[rt] = r[rs] & (w & 0xFFFFu); break;
        case 0x0D: r[rt] = r[rs] | (w & 0xFFFFu); break;
        case 0x0E: r[rt] = r[rs] ^ (w & 0xFFFFu); break;
        case 0x0F: r[rt] = w << 16; break;
        case 0x10:
            if (rs == 0) r[rt] = rd == 12 ? c.status : rd == 13 ? c.cause : rd == 14 ? c.epc : rd == 15 ? 0x1Fu : 0u;
            else if (rs == 4) {
                if (rd == 12) kernel::set_status(c, r[rt]);
                else if (rd == 13) c.cause = r[rt];
                else if (rd == 14) c.epc = r[rt];
            } else if ((w & 63u) == 0x10) {
                c.status = (c.status & ~0xFu) | ((c.status >> 2) & 0xFu);
            }
            break;
        case 0x20: r[rt] = static_cast<std::uint32_t>(static_cast<std::int8_t>(read8(r[rs] + static_cast<std::uint32_t>(simm(w))))); break;
        case 0x21: r[rt] = static_cast<std::uint32_t>(static_cast<std::int16_t>(read16(r[rs] + static_cast<std::uint32_t>(simm(w))))); break;
        case 0x22: {
            const std::uint32_t a = r[rs] + static_cast<std::uint32_t>(simm(w)), shift = (3u - (a & 3u)) * 8u;
            const std::uint32_t mem = read32(a & ~3u);
            r[rt] = (mem << shift) | (shift ? (r[rt] & ((1u << shift) - 1u)) : 0u);
            break;
        }
        case 0x23: r[rt] = read32(r[rs] + static_cast<std::uint32_t>(simm(w))); break;
        case 0x24: r[rt] = read8(r[rs] + static_cast<std::uint32_t>(simm(w))); break;
        case 0x25: r[rt] = read16(r[rs] + static_cast<std::uint32_t>(simm(w))); break;
        case 0x26: {
            const std::uint32_t a = r[rs] + static_cast<std::uint32_t>(simm(w)), shift = (a & 3u) * 8u;
            const std::uint32_t mem = read32(a & ~3u);
            r[rt] = (mem >> shift) | (shift ? (r[rt] & ~(0xFFFFFFFFu >> shift)) : 0u);
            break;
        }
        case 0x28: write8(r[rs] + static_cast<std::uint32_t>(simm(w)), static_cast<std::uint8_t>(r[rt])); break;
        case 0x29: write16(r[rs] + static_cast<std::uint32_t>(simm(w)), static_cast<std::uint16_t>(r[rt])); break;
        case 0x2A: {
            const std::uint32_t a = r[rs] + static_cast<std::uint32_t>(simm(w)), shift = (3u - (a & 3u)) * 8u;
            const std::uint32_t mem = read32(a & ~3u);
            write32(a & ~3u, (r[rt] >> shift) | (shift ? (mem & ~(0xFFFFFFFFu >> shift)) : 0u));
            break;
        }
        case 0x2B: write32(r[rs] + static_cast<std::uint32_t>(simm(w)), r[rt]); break;
        case 0x2E: {
            const std::uint32_t a = r[rs] + static_cast<std::uint32_t>(simm(w)), shift = (a & 3u) * 8u;
            const std::uint32_t mem = read32(a & ~3u);
            write32(a & ~3u, (r[rt] << shift) | (shift ? (mem & ((1u << shift) - 1u)) : 0u));
            break;
        }
        case 0x2F: break;
        case kHleOpcode:
            c.pc = r[31];
            c.npc = c.pc + 4;
            r[0] = 0;
            call_hle(c, w & 0x03FFFFFFu);
            r[0] = 0;
            if (kernel::switch_pending()) return;
            continue;
        default:
            bad(c, pc, w);
            return;
        }
        r[0] = 0;
        if (kernel::switch_pending()) return;
    }
}

}
