#include "iop/iop.hpp"

#include <array>
#include <cstdio>
#include <random>

namespace ps2::iop {
void execute(Cpu &, std::int64_t &);
}

int main() {
    using namespace ps2::iop;
    constexpr std::uint32_t scale[] = {
        0x8e03001c, 0x8cc20000, 0, 0x00620018, 0x24c60004, 0x2484ffff,
        0x00001812, 0x00031a03, 0xace30000, 0x1480fff6, 0x24e70004,
    };
    constexpr std::uint32_t mix[] = {
        0x00051080, 0x24a50001, 0x8e04001c, 0x8ce30000, 0x00441021, 0x8c440000,
        0x00b1102a, 0x00641821, 0xace30000, 0x1440fff6, 0x24e70004,
    };
    constexpr std::uint32_t filter[] = {
        0x8ca30000, 0x8ca20004, 0, 0x00620018, 0x8ca40008, 0x00001812,
        0x8cc20000, 0, 0x00820018, 0x2508ffff, 0x24c60004, 0x00002012,
        0x00641821, 0x00031a83, 0xaca30000, 0xace30000, 0x1500ffef, 0x24e70004,
    };
    constexpr std::uint32_t stereo[] = {
        0x8d050000, 0x8e03002c, 0x00000000, 0x00a30018, 0x8d420000, 0x00002812,
        0x000529c3, 0x00a22821, 0xafa50018, 0x8d020004, 0x00000000, 0x00430018,
        0x00001012, 0x8e040030, 0x00000000, 0x00a40018, 0x8d430004, 0x000211c3,
        0x00431021, 0xafa2001c, 0x8d030000, 0x00002012, 0x000421c3, 0x00832021,
        0xad240000, 0x8e030030, 0x00000000, 0x00430018, 0x254a0008, 0x8d030004,
        0x00001012, 0x000211c3, 0x00431021, 0xad220004, 0xad050000, 0x8fa2001c,
        0x25290008, 0xad020004, 0x012c102b, 0x1440ffd8, 0x25080008,
    };
    constexpr std::uint32_t convert[] = {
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
    constexpr std::uint32_t copy[] = {
        0x8ca80000, 0x8ca90004, 0x8caa0008, 0x8cab000c, 0x8cac0010, 0x8cad0014,
        0x8cae0018, 0x8caf001c, 0xac880000, 0xac890004, 0xac8a0008, 0xac8b000c,
        0xac8c0010, 0xac8d0014, 0xac8e0018, 0xac8f001c, 0x8ca80020, 0x8ca90024,
        0x8caa0028, 0x8cab002c, 0x8cac0030, 0x8cad0034, 0x8cae0038, 0x8caf003c,
        0xac880020, 0xac890024, 0xac8a0028, 0xac8b002c, 0xac8c0030, 0xac8d0034,
        0xac8e0038, 0xac8f003c, 0x20c6ffc0, 0x20a50040, 0x04c1ffdd, 0x20840040,
    };
    constexpr unsigned code = 4096;
    std::mt19937 random(112011);
    std::array<std::uint8_t, 8192> initial{}, expected{};
    for (unsigned trial = 0; trial < 18432; ++trial) {
        for (unsigned i = 0; i < initial.size(); i += 4) {
            const std::uint32_t word = random();
            std::memcpy(initial.data() + i, &word, 4);
        }
        const bool scaling = trial % 2 == 0;
        std::memcpy(initial.data() + code, scaling ? scale : mix, sizeof scale);
        std::memset(initial.data() + code + sizeof scale, 0, 512);
        // A changed program at the same address must execute its new instruction.
        if (trial % 13 == 0) initial[code + (scaling ? 8 : 28)] ^= scaling ? 0x21 : 0x04;

        Cpu reference{};
        for (auto &reg : reference.r) reg = random();
        reference.r[0] = 0;
        reference.hi = random();
        reference.lo = random();
        reference.pc = code + (trial % 3 == 0 ? 0x80000000u : 0);
        reference.npc = reference.pc + (trial % 31 == 0 ? 8 : 4);
        const unsigned samples = 1 + random() % 64;
        reference.r[4] = samples;
        reference.r[5] = random() % 8;
        reference.r[17] = reference.r[5] + samples;
        reference.r[6] = 512 + trial % 4;
        reference.r[7] = trial % 3 == 0 ? reference.r[6] + 4 : 1024;
        const bool overwrite_param = trial % 7 == 0;
        if (overwrite_param && !scaling) {
            // Modify the source base on the first iteration, then keep
            // subsequent accesses inside this synthetic RAM fixture.
            reference.r[7] = 1024;
            std::memset(initial.data() + reference.r[6], 0, 320);
            const std::uint32_t delta = 4;
            std::memcpy(initial.data() + reference.r[6], &delta, 4);
        }
        reference.r[16] = overwrite_param ? reference.r[7] - 28 : 1500;
        const std::uint32_t param = scaling ? random() : reference.r[6] - reference.r[5] * 4;
        std::memcpy(initial.data() + reference.r[16] + 28, &param, 4);

        unsigned ticks = random() % (samples * 11 + 12);
        if (trial >= 14336) {
            std::memcpy(initial.data() + code, copy, sizeof copy);
            const unsigned blocks = 1 + random() % 20;
            reference.r[5] = 600 + trial % 4;
            reference.r[4] = trial % 3 ? reference.r[5] + int(random() % 161) - 80 : 2200;
            if (trial % 5 == 0) reference.r[4] |= 0x80000000u;
            reference.r[6] = (blocks - 1) * 64 + random() % 64;
            if (trial % 13 == 0) initial[code + 4] ^= 4;
            if (trial % 17 == 0) {
                reference.r[4] = code | 0x80000000u;
                reference.npc = reference.pc + 4;
                std::memset(initial.data() + reference.r[5], 0, blocks * 64);
            }
            ticks = random() % (blocks * 36 + 1);
            if (trial % 17 == 0 && ticks > 72) ticks = 72;
        } else if (trial >= 10240) {
            constexpr unsigned entry = 0x66c08;
            std::memcpy(g_ram + entry, convert, sizeof convert);
            std::memset(g_ram + entry + sizeof convert, 0, 256);
            reference.pc = entry;
            reference.npc = entry + 4;
            reference.r[5] = (trial % 13 ? 1600 : 512) + trial % 4;
            reference.r[9] = 512 + trial % 4;
            reference.r[10] = 2700 + trial % 4;
            reference.r[13] = (samples - 1) * 4 + trial % 4;
            // Most samples fit. Exercise partial runs ending in saturation too.
            for (unsigned i = 0; i < samples * 2 + 1; ++i) {
                std::int32_t acc = int(random() % 4096) - 2048;
                if (i == samples && trial % 11 == 0) acc = (trial & 1) ? 0x40000000 : -0x40000000;
                if (i < 3 && trial % 17 == 0) {
                    const std::int16_t edge = (i & 1) ? 32767 : -32768;
                    std::memcpy(initial.data() + reference.r[10] + i * 2, &edge, 2);
                    acc = 0;
                }
                std::memcpy(initial.data() + reference.r[9] + i * 4, &acc, 4);
            }
            ticks = random() % (samples * 51 + 1);
        } else if (trial >= 6144) {
            std::memcpy(initial.data() + code, stereo, sizeof stereo);
            reference.r[8] = 512 + trial % 4;
            reference.r[9] = trial % 3 ? 1200 : reference.r[8] + 4;
            reference.r[10] = trial % 7 ? 2000 : reference.r[9] - 4;
            reference.r[16] = (trial % 5 ? 2800 : reference.r[9]) - 44;
            reference.r[29] = (trial % 11 ? 3000 : reference.r[8] + 4) - 24;
            if (trial % 17 == 0) {
                reference.r[9] = 0x80000000u + code;
                reference.r[10] = 2000;
                std::memset(initial.data() + code + sizeof stereo, 0, initial.size() - code - sizeof stereo);
                std::memset(initial.data() + 512, 0, 520);
                std::memset(initial.data() + 2000, 0, 520);
            }
            reference.r[12] = reference.r[9] + samples * 8 - trial % 8;
            if (trial % 13 == 0) initial[code + 24] ^= 0x40;
            ticks = random() % (samples * 41 + 42);
            // Stop after revisiting the overwritten entry point.
            if (trial % 17 == 0 && ticks > 82) ticks = 82;
        } else if (trial >= 4096) {
            std::memcpy(initial.data() + code, filter, sizeof filter);
            reference.r[5] = 1500;
            reference.r[6] = 512 + trial % 4;
            reference.r[7] = 1024;
            reference.r[8] = samples;
            if (trial % 5 == 0) reference.r[7] = reference.r[6] + 4;
            if (trial % 7 == 0) reference.r[7] = reference.r[5] + 4;
            if (trial % 11 == 0) reference.r[6] = reference.r[5];
            if (trial % 13 == 0) initial[code + 52] ^= 0x40; // change the shift
            if (trial % 17 == 0) {
                // Overwrite the first instruction through a RAM alias.
                reference.r[7] = 0x80000000u + code;
                std::memset(initial.data() + reference.r[5], 0, 12);
            }
            ticks = random() % (samples * 18 + 19);
        }
        Cpu actual = reference;
        std::memcpy(g_ram, initial.data(), initial.size());
        // One tick cannot run a compiled iteration. This supplies an
        // independent reference for every register and the written RAM.
        for (unsigned i = 0; i < ticks; ++i) {
            std::int64_t one = 1;
            execute(reference, one);
        }
        std::memcpy(expected.data(), g_ram, expected.size());
        std::memcpy(g_ram, initial.data(), initial.size());
        std::int64_t budget = ticks;
        execute(actual, budget);
        if (budget != -1 || std::memcmp(&reference, &actual, sizeof actual) ||
            std::memcmp(expected.data(), g_ram, expected.size())) {
            std::fprintf(stderr, "IOP mixer mismatch in trial %u at budget %u\n", trial, ticks);
            return 1;
        }
    }
    std::puts("18432 IOP mixer register, cycle and RAM comparisons passed");
}
