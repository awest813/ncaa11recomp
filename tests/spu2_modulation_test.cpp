#include "iop/iop.hpp"
#include "iop/spu2.hpp"
#include "ps2/state.hpp"
#include "ps2/state_file.hpp"
#include "spu2_test_setup.hpp"
#include <algorithm>
#include <array>
#include <cstdio>
#include <cstring>
#include <vector>

namespace {
struct ModulationCase {
    unsigned clock, mode;
    std::array<unsigned, 2> pcm;
    unsigned addresses[16][3];
};
#include "spu2_modulation_golden.hpp"
void write(unsigned at, unsigned value) { ps2::iop::spu2::write(at, value, 2); }
unsigned read(unsigned at) { return ps2::iop::spu2::read(at, 2); }
std::vector<std::int16_t> capture(unsigned frames = 32) {
    std::vector<std::int16_t> pcm;
    ps2::iop::spu2::set_sink([&](const std::int16_t *p, std::size_t n) { pcm.insert(pcm.end(), p, p + n * 2); });
    ps2::iop::run(768ull * frames * 8 + 8);
    ps2::iop::spu2::set_sink({});
    return pcm;
}
unsigned checksum(const std::vector<std::int16_t> &pcm) {
    unsigned crc = ~0u;
    for (auto sample : pcm) for (auto shift : {0u, 8u}) {
        crc ^= (static_cast<std::uint16_t>(sample) >> shift) & 255;
        for (unsigned bit = 0; bit < 8; ++bit) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1)));
    }
    return ~crc;
}
void setup(unsigned core, const ModulationCase &test, unsigned first = 0) {
    ps2::iop::reset(); connect_spu_test_mixer();
    const unsigned base = core * 0x400;
    for (unsigned voice = 0; voice < 3; ++voice) {
        auto *ram = ps2::iop::spu2::ram(); ram[0x4000 + voice * 8] = 0x0700;
        for (unsigned w = 1; w < 8; ++w) ram[0x4000 + voice * 8 + w] = voice == 0 ? 0x7777 : voice == 1 ? 0x9BDF : 0x1234;
        const unsigned slot = first + voice;
        const unsigned at = base + slot * 16;
        write(at, 0x3FFF); write(at + 2, 0x3FFF); write(at + 4, voice == 0 ? 0x800 : voice == 1 ? 0x1000 : 0x2800);
        write(at + 6, 0x00FF); write(at + 8, 0x1FC0);
        write(base + 0x1C0 + slot * 12, 0); write(base + 0x1C2 + slot * 12, 0x4000 + voice * 8);
        if (test.mode == 5) {
            write(base + 0x1C8 + slot * 12, 0); write(base + 0x1CA + slot * 12, 0x4000 + voice * 8);
        }
    }
    write(base + 0x19A, test.clock << 8);
    const auto mask = [&](unsigned at, unsigned value) {
        value <<= first;
        write(base + at, value & 0xFFFF); write(base + at + 2, value >> 16);
    };
    const unsigned noise = test.mode == 0 || test.mode == 4 || test.mode == 5 ? 7 : test.mode == 1 ? 5 : test.mode == 2 || test.mode == 6 ? 1 : 0;
    mask(0x184, noise);
    mask(0x180, test.mode >= 2 ? 7 : 0); // includes ignored voice-zero PMON
    // Only voice two is audible. Muted modulators must still drive PMON.
    mask(0x188, 4); mask(0x190, 4);
    if (test.mode != 5) mask(0x1A0, 7);
}
struct Memory : ps2::state::Stream {
    std::vector<unsigned char> data;
    std::size_t cursor = 0;
    explicit Memory(bool save, unsigned version = ps2::state::kFileVersion) : Stream(save) { set_version(version); }
    void bytes(void *value, std::size_t size) override {
        if (saving()) {
            const auto *p = static_cast<unsigned char *>(value);
            data.insert(data.end(), p, p + size);
        } else {
            if (cursor + size > data.size()) throw std::runtime_error("short modulation state");
            std::memcpy(value, data.data() + cursor, size); cursor += size;
        }
    }
};
}

int main() {
    unsigned cases = 0;
    for (unsigned core : {0u, 1u}) for (unsigned first : {0u, 15u, 21u}) for (const auto &test : kModulationCases) {
        setup(core, test, first);
        std::vector<std::int16_t> pcm;
        for (unsigned batch = 0; batch < 16; ++batch) {
            const unsigned base = core * 0x400;
            if (batch == 5 && test.mode == 4) write(base + 0x19A, (63 - test.clock) << 8);
            if (batch == 3 && test.mode == 5) {
                write(base + 0x1A0, (7u << first) & 0xFFFF); write(base + 0x1A2, (7u << first) >> 16);
            }
            if (batch == 4 && test.mode == 6) ps2::iop::spu2::ram()[0x4000] = 0x0100;
            const auto next = capture(); pcm.insert(pcm.end(), next.begin(), next.end());
            for (unsigned voice = 0; voice < 3; ++voice) {
                const auto address = read(base + 0x1C8 + (first + voice) * 12) << 16 | read(base + 0x1CA + (first + voice) * 12);
                if (address != test.addresses[batch][voice]) {
                    std::fprintf(stderr, "modulation core %u clock %u mode %u batch %u voice %u NAX expected %u got %u\n",
                                 core, test.clock, test.mode, batch, voice, test.addresses[batch][voice], address);
                    return 1;
                }
            }
        }
        if (pcm.size() != 1024 || checksum(pcm) != test.pcm[core]) {
            std::fprintf(stderr, "modulation core %u clock %u mode %u PCM expected %08X got %08X\n",
                         core, test.clock, test.mode, test.pcm[core], checksum(pcm)); return 1;
        }
        ++cases;
    }
    // Reach the first oscillator transitions at the slowest divider as well
    // as many LFSR periods at the fastest divider; short traces stay silent
    // at slow clocks and cannot qualify their long-term counter arithmetic.
    for (unsigned core : {0u, 1u}) for (const auto &test : kLongNoiseCases) {
        ModulationCase config{}; config.clock = test.clock;
        setup(core, config);
        const auto pcm = capture(131072);
        if (pcm.size() != 262144 || checksum(pcm) != test.pcm[core]) {
            std::fprintf(stderr, "long noise core %u clock %u PCM expected %08X got %08X\n",
                         core, test.clock, test.pcm[core], checksum(pcm)); return 1;
        }
        ++cases;
    }
    for (unsigned core : {0u, 1u}) {
        ModulationCase test{}; test.clock = 63; test.mode = 2;
        setup(core, test); capture(160);
        Memory saved(true); ps2::iop::state(saved);
        const auto expected = capture(96);
        Memory loaded(false); loaded.data = saved.data; ps2::iop::state(loaded);
        if (capture(96) != expected) { std::fprintf(stderr, "noise/PMON snapshot tail mismatch\n"); return 1; }
        ++cases;
        // Version 12 has neither LFSR nor OutX; appending the new fields must
        // preserve its byte layout and loading must clear unavailable history.
        Memory old(true, 12); ps2::iop::state(old);
        // Version13 adds208 bytes of noise/OutX; version16 adds134 bytes
        // for the ring cursor/output block; version17 adds36 DMA/status bytes; version18 adds8 generation bytes.
        if (saved.data.size() != old.data.size() + 208 + 134 + 36 + 8) {
            std::fprintf(stderr, "SPU2 version18 extension has an unexpected size\n"); return 1;
        }
        Memory legacy(false, 12); legacy.data = old.data; ps2::iop::state(legacy);
        if (legacy.cursor != legacy.data.size()) return 1;
        Memory migrated(true); ps2::iop::state(migrated);
        // Re-saving twice after a legacy load must initialize it identically.
        capture(32);
        legacy.cursor = 0; ps2::iop::state(legacy);
        Memory migrated_again(true); ps2::iop::state(migrated_again);
        if (migrated.data != migrated_again.data) return 1;
        ++cases;
    }
    std::printf("%u scheduled noise clocks, modulation cascades, fetch addresses and snapshot cases passed\n", cases);
}
