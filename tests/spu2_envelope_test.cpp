#include "iop/iop.hpp"
#include "iop/spu2.hpp"
#include "spu2_test_setup.hpp"
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <vector>

namespace {
void write(unsigned at, unsigned value) { ps2::iop::spu2::write(at, value, 2); }
// Use the magnitude of the attenuation, rounded upward. This independently
// expresses the hardware's signed fixed-point floor without shifting negatives.
int attenuate(int level, unsigned shift) {
    const int magnitude = 8 * (1 << std::max(0, 11 - static_cast<int>(shift)));
    return std::max(0, level - (magnitude * level + 32767) / 32768);
}
int scale(int sample, int gain) { return static_cast<int>((static_cast<std::int64_t>(sample) * gain) >> 15); }
void start(unsigned core) {
    using namespace ps2::iop;
    reset();
    connect_spu_test_mixer();
    auto *ram = spu2::ram();
    ram[0x4000] = 0x0700; // constant +4096, looping, filter/shift zero
    for (unsigned i = 1; i < 8; ++i) ram[0x4000 + i] = 0x1111;
    const unsigned base = core * 0x400;
    write(base, 0x3FFF); write(base + 2, 0x3FFF); write(base + 4, 0x1000);
    write(base + 6, 0x00FF); write(base + 8, 0x1FC0);
    write(base + 0x1C0, 0); write(base + 0x1C2, 0x4000);
    write(base + 0x1A0, 1);
    run(768ull * 64 * 8 + 8); // Deliver the warm-up block before attaching the release sink.
}
}

int main() {
    using namespace ps2::iop;
    unsigned cases = 0;
    for (unsigned core : {0u, 1u}) for (unsigned shift : {11u, 5u, 0u}) for (int initial : {32767, 4095, 127, 1}) {
        start(core);
        const unsigned base = core * 0x400;
        std::vector<int> levels;
        for (int level = initial; level > 0;) {
            level = attenuate(level, shift);
            levels.push_back(level);
        }
        std::vector<std::int16_t> pcm;
        spu2::set_sink([&](const std::int16_t *p, std::size_t n) { pcm.insert(pcm.end(), p, p + 2 * n); });
        write(base + 8, 0x1FE0 | shift); // stable sustain, exponential release
        write(base + 0xA, initial);
        write(base + 0x1A4, 1);
        const auto samples = ((levels.size() + 31) / 32 + 2) * 32;
        run(768ull * samples * 8);
        spu2::set_sink({});
        if (pcm.size() < samples * 2 || spu2::read(base + 0xA, 2) != 0) {
            std::fprintf(stderr, "release core %u shift %u initial %d never reached silence: ENVX=%u\n", core, shift, initial, spu2::read(base + 0xA, 2));
            return 1;
        }
        for (std::size_t i = 0; i < pcm.size() / 2; ++i) {
            const int level = i < levels.size() ? levels[i] : 0;
            int expected = scale(scale(scale(4077, level), 32766), 32766);
            if (!core) expected = scale(scale(expected, 32767), 32766);
            if (pcm[2 * i] != expected || pcm[2 * i + 1] != expected) {
                std::fprintf(stderr, "release core %u shift %u initial %d sample %zu expected %d, got %d/%d\n", core, shift, initial, i, expected, pcm[2 * i], pcm[2 * i + 1]);
                return 1;
            }
        }
        ++cases;
    }
    for (unsigned core : {0u, 1u}) {
        const unsigned base = core * 0x400;
        start(core);
        // Fast attack, exponential decay shift 11, lowest sustain target 2048.
        write(base + 6, 0x00B0); write(base + 0x1A0, 1);
        run(768ull * 64 * 8);
        write(base + 0xA, 32767);
        int level = 32767; unsigned count = 0;
        while (level > 2048) { level = attenuate(level, 11); ++count; }
        run(768ull * (((count + 31) / 32 + 2) * 32) * 8);
        if (spu2::read(base + 0xA, 2) != 2048) {
            std::fprintf(stderr, "decay core %u failed to reach sustain: ENVX=%u\n", core, spu2::read(base + 0xA, 2));
            return 1;
        }
        ++cases;
        start(core);
        write(base + 0xA, 32767);
        write(base, 0xE02C); // exponential decreasing voice-volume sweep, shift 11
        write(base + 2, 0);
        level = 32766; count = 0;
        while (level) { level = attenuate(level, 11); ++count; }
        run(768ull * (((count + 31) / 32 + 2) * 32) * 8);
        if (spu2::read(base + 0xC, 2) != 0) {
            std::fprintf(stderr, "sweep core %u failed to reach silence: VOLXL=%u\n", core, spu2::read(base + 0xC, 2));
            return 1;
        }
        ++cases;
    }
    std::printf("%u scheduled SPU2 exponential release PCM, decay and volume-sweep cases passed\n", cases);
}
