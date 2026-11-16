#include "iop/iop.hpp"
#include "iop/spu2.hpp"
#include "spu2_test_setup.hpp"
#include "ps2/state.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <vector>

namespace {
using PCM = std::vector<std::int16_t>;
void write(unsigned at, unsigned value) { ps2::iop::spu2::write(at, value, 2); }
void start(unsigned core, unsigned pitch) {
    using namespace ps2::iop;
    reset();
    connect_spu_test_mixer();
    auto *ram = spu2::ram();
    // Two distinct filter-zero blocks, loop-start then loop-end/repeat. This
    // exercises history at both ADPCM boundaries and the 56-sample loop seam.
    for (unsigned block = 0; block < 2; ++block) {
        const unsigned address = 0x4000 + block * 8;
        ram[address] = block ? 0x0300 : 0x0400;
        for (unsigned word = 0; word < 7; ++word) {
            unsigned packed = 0;
            for (unsigned nibble = 0; nibble < 4; ++nibble) {
                const unsigned i = block * 28 + word * 4 + nibble;
                packed |= (((i * 7 + 3) % 16 + 8) % 16) << (nibble * 4);
            }
            ram[address + 1 + word] = packed;
        }
    }
    const unsigned base = core * 0x400;
    write(base, 0x3FFF); write(base + 2, 0x3FFF); write(base + 4, pitch);
    write(base + 6, 0x00FF); write(base + 8, 0x1FC0);
    write(base + 0x1C0, 0); write(base + 0x1C2, 0x4000);
    write(base + 0x1A0, 1);
}
PCM capture(unsigned samples) {
    PCM pcm;
    ps2::iop::spu2::set_sink([&](const std::int16_t *p, std::size_t n) { pcm.insert(pcm.end(), p, p + n * 2); });
    ps2::iop::run(768ull * samples * 8 + 8);
    ps2::iop::spu2::set_sink({});
    return pcm;
}
std::uint32_t checksum(const PCM &pcm) {
    std::uint32_t crc = ~0u;
    for (auto sample : pcm) for (unsigned shift : {0u, 8u}) {
        crc ^= (static_cast<std::uint16_t>(sample) >> shift) & 255;
        for (unsigned bit = 0; bit < 8; ++bit) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1)));
    }
    return ~crc;
}
}

int main() {
    // Independent golden PCM: direct convolution over an unbounded repeating
    // source, Python floor division of EACH product by 32768, then ADSR and
    // voice/master gains (core 0 also traverses core 1). Coefficients are
    // from the documented hardware ROM,
    // cross-checked against all 256 PCSX2 SPU2 rows. No runtime helper/table
    // is imported here. 0x10 traverses all phases; 0x1001 tests discarded bits.
    constexpr std::array<unsigned, 8> pitches = {0, 0x10, 0x400, 0x800, 0x1000, 0x1001, 0x1800, 0x3FFF};
    constexpr std::array<std::uint32_t, 8> golden = {0xD8F49994, 0x6BBD1C03, 0x8422E5F3, 0xC1F14E5D, 0x01433707, 0x7FAAA9EC, 0x4FA83C6B, 0xB41168FE};
    constexpr std::array<std::uint32_t, 8> core0_golden = {0xD8F49994, 0xAC04A6C4, 0x9DE8F518, 0xF25228F7, 0x84650112, 0x58CF45E3, 0xC79D01C3, 0x2BC0BF62};
    unsigned cases = 0;
    for (unsigned core : {0u, 1u}) {
        for (unsigned i = 0; i < pitches.size(); ++i) {
            start(core, pitches[i]);
            const auto pcm = capture(2048);
            if (pcm.size() != 4096 || checksum(pcm) != (core ? golden[i] : core0_golden[i])) {
                std::fprintf(stderr, "Gaussian core %u pitch %04x: expected %08x, got %08x (%zu samples)\n", core, pitches[i], core ? golden[i] : core0_golden[i], checksum(pcm), pcm.size() / 2);
                return 1;
            }
            // Key-on must discard history from the previous playback.
            write(core * 0x400 + 0x1A0, 1);
            const auto restarted = capture(2048);
            if (restarted != pcm) { std::fprintf(stderr, "key-on retained old history\n"); return 1; }
            ++cases;
        }
        // After 64 outputs this pitch lands just beyond a loop seam. Restoring
        // without the three previous source samples would corrupt its start.
        start(core, 0xE01); capture(64);
        ps2::state::Writer current, legacy;
        current.set_version(9); ps2::iop::state(current);
        legacy.set_version(8); ps2::iop::state(legacy);
        const auto expected = capture(64);
        ps2::state::Reader reader(current.out.data(), current.out.size());
        reader.set_version(9); ps2::iop::state(reader);
        if (capture(64) != expected) { std::fprintf(stderr, "snapshot lost Gaussian history\n"); return 1; }
        ps2::state::Reader old(legacy.out.data(), legacy.out.size());
        old.set_version(8); ps2::iop::state(old);
        const auto migrated = capture(64);
        if (migrated == expected || !std::equal(migrated.begin() + 8, migrated.end(), expected.begin() + 8)) {
            std::fprintf(stderr, "legacy history migration did not converge after four outputs\n"); return 1;
        }
        ++cases;
    }
    std::printf("%u scheduled Gaussian pitch/phase, block/loop, key-on and snapshot cases passed\n", cases);
}
