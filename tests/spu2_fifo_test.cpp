#include "iop/iop.hpp"
#include "iop/spu2.hpp"
#include "spu2_test_setup.hpp"
#include <array>
#include <cstdint>
#include <cstdio>
#include <vector>

namespace {
struct FifoCase { unsigned mode, pitch, filter, shift; std::array<std::uint32_t, 2> pcm; std::array<unsigned, 4> registers; };
#include "spu2_fifo_golden.hpp"
void write(unsigned at, unsigned value) { ps2::iop::spu2::write(at, value, 2); }
unsigned read(unsigned at) { return ps2::iop::spu2::read(at, 2); }
std::vector<std::int16_t> capture(unsigned n = 32) {
    std::vector<std::int16_t> pcm;
    ps2::iop::spu2::set_sink([&](const std::int16_t *p, std::size_t count) { pcm.insert(pcm.end(), p, p + count * 2); });
    ps2::iop::run(768ull * n * 8 + 8);
    ps2::iop::spu2::set_sink({});
    return pcm;
}
unsigned checksum(const std::vector<std::int16_t> &pcm) {
    unsigned crc = ~0u;
    for (auto sample : pcm) for (unsigned shift : {0u, 8u}) {
        crc ^= (static_cast<std::uint16_t>(sample) >> shift) & 255;
        for (unsigned bit = 0; bit < 8; ++bit) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1)));
    }
    return ~crc;
}
void setup(unsigned core, const FifoCase &test, bool key = true) {
    ps2::iop::reset(); connect_spu_test_mixer();
    const unsigned mode = test.mode;
    const unsigned blocks = mode == 0 || mode == 5 ? 1 : mode == 3 || mode == 4 ? 3 : 2;
    auto *ram = ps2::iop::spu2::ram();
    for (unsigned b = 0; b < blocks; ++b) {
        const unsigned flags = mode == 0 ? 1 : mode == 1 ? (b == 1 ? 1 : 0) : mode == 2 ? (b == 0 ? 4 : 3) :
            mode == 3 ? (b == 0 ? 4 : b == 1 ? 2 : 1) : mode == 4 ? (b == 0 ? 4 : b == 2 ? 3 : 0) : 7;
        ram[0x4000 + b * 8] = (flags << 8) | (test.filter << 4) | test.shift;
        for (unsigned w = 0; w < 7; ++w) {
            unsigned value = 0;
            for (unsigned k = 0; k < 4; ++k) {
                const unsigned i = b * 28 + w * 4 + k;
                value |= (((i * 7 + 3) % 16 + 8) % 16) << (k * 4);
            }
            ram[0x4001 + b * 8 + w] = value;
        }
    }
    const unsigned base = core * 0x400;
    write(base, 0x3FFF); write(base + 2, 0x3FFF); write(base + 4, test.pitch);
    write(base + 6, 0x00FF); write(base + 8, 0x1FC0);
    write(base + 0x1C0, 0); write(base + 0x1C2, 0x4000);
    write(base + 0x1C4, 0); write(base + 0x1C6, 0x4000);
    if (key) write(base + 0x1A0, 1);
}
}
int main() {
    unsigned cases = 0;
    for (unsigned core : {0u, 1u}) for (const auto &test : kFifoCases) {
        setup(core, test);
        const unsigned base = core * 0x400;
        std::vector<std::int16_t> pcm;
        for (unsigned batch = 0; batch < 4; ++batch) {
            if (batch == 1 && test.mode == 4) write(base + 0x1C6, 0x4008);
            if (batch == 1 && test.mode == 5) ps2::iop::spu2::ram()[0x4000] = 0x0100;
            const auto next = capture(); pcm.insert(pcm.end(), next.begin(), next.end());
            const unsigned nax = read(base + 0x1C8) << 16 | read(base + 0x1CA);
            const unsigned lsa = read(base + 0x1C4) << 16 | read(base + 0x1C6);
            const unsigned packed = nax | ((read(base + 0x340) & 1) << 20) | (((lsa - 0x4000) / 8) << 21);
            if (packed != test.registers[batch]) {
                std::fprintf(stderr, "FIFO core %u mode %u pitch %04X filter %u shift %u batch %u: expected registers %06X, got %06X\n",
                    core, test.mode, test.pitch, test.filter, test.shift, batch, test.registers[batch], packed); return 1;
            }
        }
        if (pcm.size() != 256 || checksum(pcm) != test.pcm[core]) {
            std::fprintf(stderr, "FIFO core %u mode %u pitch %04X filter %u shift %u: expected PCM %08X, got %08X\n",
                core, test.mode, test.pitch, test.filter, test.shift, test.pcm[core], checksum(pcm)); return 1;
        }
        ++cases;
    }
    for (unsigned core : {0u, 1u}) {
        FifoCase zero_pitch{2, 0, 0, 0, {}, {}};
        setup(core, zero_pitch);
        const unsigned other = 1 - core, base = core * 0x400;
        write(other * 0x400 + 0x19C, 0); write(other * 0x400 + 0x19E, 0x4005); write(other * 0x400 + 0x19A, 0x40);
        capture(64);
        if (read(base + 0x1CA) != 0x4005 || (read(0x7C2) & (4u << other))) {
            std::fprintf(stderr, "zero pitch did not fill/hold FIFO without fetching word five\n"); return 1;
        }
        write(base + 4, 0x1000); capture(32);
        if (!(read(0x7C2) & (4u << other))) { std::fprintf(stderr, "word fetch failed to interrupt other core\n"); return 1; }
        ++cases;
        write(base + 0x1CA, 0x401F);
        if (read(base + 0x1CA) != 0x4019) return 1; // NAX writes align and select first data word
        ++cases;
        zero_pitch.pitch = 0x1000; setup(core, zero_pitch, false);
        write(base + 0x1CA, 0x4000);
        write(other * 0x400 + 0x19C, 0); write(other * 0x400 + 0x19E, 0x4003); write(other * 0x400 + 0x19A, 0x40);
        const auto silent = capture();
        for (auto sample : silent) if (sample) return 1;
        if (!(read(0x7C2) & (4u << other)) || read(base + 0xA)) return 1;
        ++cases;
        // Both cores can watch the same decoder fetch on a stopped voice.
        setup(core, zero_pitch, false);
        write(base + 0x1CA, 0x4000);
        for (unsigned target : {0u, 0x400u}) {
            write(target + 0x19C, 0); write(target + 0x19E, 0x4003); write(target + 0x19A, 0x40);
        }
        capture();
        if ((read(0x7C2) & 0xCu) != 0xCu) return 1;
        ++cases;
    }
    std::printf("%u scheduled ADPCM FIFO, Gaussian startup, end/loop, address and cross-core IRQ cases passed\n", cases);
}
