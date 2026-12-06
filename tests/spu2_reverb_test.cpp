#include "iop/iop.hpp"
#include "iop/spu2.hpp"
#include "ps2/state.hpp"
#include "ps2/state_file.hpp"
#include "spu2_test_setup.hpp"
#include <array>
#include <cstdint>
#include <cstdio>
#include <vector>

namespace {
struct ReverbCase { unsigned core, source, region, profile, gates, enabled, volume; std::array<unsigned, 3> expected; };
#include "spu2_reverb_golden.hpp"
void write(unsigned at, unsigned value) { ps2::iop::spu2::write(at, value, 2); }
unsigned read(unsigned at) { return ps2::iop::spu2::read(at, 2); }
void pair(unsigned core, unsigned reg, unsigned value) { write(core * 0x400 + reg, value >> 16); write(core * 0x400 + reg + 2, value); }
unsigned update_crc(unsigned crc, unsigned byte) {
    crc ^= byte;
    for (unsigned i = 0; i < 8; ++i) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1)));
    return crc;
}
unsigned words_crc(const std::int16_t *p, unsigned count) {
    unsigned crc = ~0u;
    for (unsigned i = 0; i < count; ++i) {
        const auto value = static_cast<std::uint16_t>(p[i]);
        crc = update_crc(update_crc(crc, value & 255), value >> 8);
    }
    return ~crc;
}
std::vector<std::int16_t> capture(unsigned frames) {
    std::vector<std::int16_t> pcm;
    ps2::iop::spu2::set_sink([&](const std::int16_t *p, std::size_t n) { pcm.insert(pcm.end(), p, p + n * 2); });
    ps2::iop::run(768ull * frames * 8 + 8);
    ps2::iop::spu2::set_sink({}); return pcm;
}
int signal(unsigned n, unsigned side, unsigned core, unsigned profile) {
    if (profile) return n ? 0 : (side ? -18000 + int(core) * 6000 : 24000 - int(core) * 12000);
    return (int((n * 37 + side * 83 + core * 149) & 255) - 128) * 64;
}
void effect(unsigned core, const ReverbCase &test) {
    unsigned base = core ? 0x50000 : 0x30000;
    if (test.region == 2) base += 0x100000;
    pair(core, 0x2E0, base + (test.region == 0 ? 0 : test.region == 3 ? 0x10000 : 0xFEE0));
    write(core * 0x400 + 0x33C, (base + 0xFFFF) >> 16);
    for (unsigned i = 0; i < 22; ++i) pair(core, 0x2E4 + i * 4, kFxOffsets[test.profile][i]);
    for (unsigned i = 0; i < 10; ++i) write(0x774 + core * 0x28 + i * 2, kFxCoefficients[test.profile][i]);
    write(core * 0x400 + 0x19A, test.enabled == 1 || test.enabled == 3 ? 0x80 : 0);
    write(0x764 + core * 0x28, test.volume == 2 ? 0 : test.volume ? 0x4000 : 0x7FFF);
    write(0x766 + core * 0x28, test.volume == 2 ? 0 : test.volume ? 0xC000 : 0x4000);
}
unsigned gate_mask(unsigned gates, unsigned left, unsigned right, unsigned dry) {
    if (gates == 0) return left | right;
    if (gates == 1) return left;
    if (gates == 2) return right;
    return gates == 4 ? left | right | dry : 0;
}
void input_window(const ReverbCase &test, unsigned first) {
    if (test.source == 1 || test.source == 3) return;
    const unsigned source_core = test.source >= 2 ? 0 : test.core;
    for (unsigned core = 0; core < 2; ++core) if (core == source_core || test.source == 4)
        for (unsigned side = 0; side < 2; ++side) for (unsigned n = 0; n < 512; ++n)
            ps2::iop::spu2::ram()[0x2000 + core * 0x400 + side * 0x200 + n] =
                static_cast<std::uint16_t>(signal(first + n, side, core, test.profile));
}
void setup(const ReverbCase &test) {
    using namespace ps2::iop;
    reset(); connect_spu_test_mixer();
    for (unsigned c = 0; c < 2; ++c) for (unsigned i = 0; i < 65536; ++i)
        spu2::ram()[(c ? 0x50000 : 0x30000) + i] = static_cast<std::uint16_t>(int((i * 53 + 107) % 513) - 256);
    effect(test.core, test);
    if (test.source == 4) effect(0, test);
    const unsigned source_core = test.source >= 2 ? 0 : test.core;
    const bool voice = test.source == 1 || test.source == 3;
    if (voice) {
        const auto base = source_core * 0x400;
        auto *ram = spu2::ram(); ram[0x4000] = 0x0700;
        for (unsigned i = 1; i < 8; ++i) ram[0x4000 + i] = 0x1111;
        write(base, 0x3FFF); write(base + 2, 0x3FFF); write(base + 4, 0x1000);
        write(base + 6, 0x00FF); write(base + 8, 0x1FC0);
        pair(source_core, 0x1C0, 0x4000); write(base + 0x1A0, 1);
    } else {
        // These independent fixtures control the DSP input starting at sample0.
        // Seed clocked input RAM directly; ADMA phase is tested separately.
        input_window(test, 0);
    }
    if (test.source < 2) write(test.core * 0x400 + 0x198, voice ? gate_mask(test.gates, 0x200, 0x100, 0xC00) : gate_mask(test.gates, 0x20, 0x10, 0xC0));
    else {
        write(0x198, test.source == 4 ? 0xF0 : voice ? 0xC00 : 0xC0);
        write(0x598, gate_mask(test.gates, 2, 1, 12) | (test.source == 4 ? 0x30 | (test.gates == 4 ? 0xC0 : 0) : 0));
    }
}
}
int main() {
    unsigned cases = 0;
    for (const auto &test : kReverbCases) {
        setup(test);
        // All ten coefficients must survive register access, and EEA low writes
        // cannot shrink a programmed effect area.
        for (unsigned i = 0; i < 10; ++i)
            if (read(0x774 + test.core * 0x28 + i * 2) != kFxCoefficients[test.profile][i]) return 1;
        write(test.core * 0x400 + 0x33E, 0);
        if (read(test.core * 0x400 + 0x33E) != 0xFFFF) return 1;
        auto pcm = capture(512);
        input_window(test, 512);
        if (test.enabled >= 2) {
            write(test.core * 0x400 + 0x19A, test.enabled == 2 ? 0x80 : 0);
            if (test.source == 4) write(0x19A, test.enabled == 2 ? 0x80 : 0);
        }
        const auto second_half = capture(512); pcm.insert(pcm.end(), second_half.begin(), second_half.end());
        const auto *ram = reinterpret_cast<const std::int16_t *>(ps2::iop::spu2::ram());
        const std::array<unsigned, 3> got = {words_crc(pcm.data(), pcm.size()), words_crc(ram + 0x30000, 65536), words_crc(ram + 0x50000, 65536)};
        if (pcm.size() != 2048 || got != test.expected) {
            std::fprintf(stderr, "Reverb core %u source %u region %u profile %u gates %u enabled %u volume %u: expected %08X/%08X/%08X, got %08X/%08X/%08X\n",
                test.core, test.source, test.region, test.profile, test.gates, test.enabled, test.volume,
                test.expected[0], test.expected[1], test.expected[2], got[0], got[1], got[2]); return 1;
        }
        ++cases;
    }
    for (unsigned core : {0u, 1u}) {
        ReverbCase test{core, 0, 1, 0, 0, 1, 0, {}}; setup(test); capture(64);
        ps2::state::Writer saved; saved.set_version(ps2::state::kFileVersion); ps2::iop::state(saved);
        const auto expected = capture(256);
        // Desynchronize coefficients and both FIR histories before restoring.
        write(0x774 + core * 0x28, 0); capture(64);
        ps2::state::Reader reader(saved.out.data(), saved.out.size()); reader.set_version(ps2::state::kFileVersion); ps2::iop::state(reader);
        if (capture(256) != expected) { std::fprintf(stderr, "reverb snapshot lost coefficients, phase or FIR history\n"); return 1; }
        ++cases;
        // A read/write in either core's enabled effect area can signal the
        // other core. Disabled writeback suppresses these effect IRQs.
        for (unsigned enabled : {0u, 1u}) for (unsigned address : {0x3001Fu, 0x30120u}) {
            test.region = 0; test.enabled = enabled; setup(test);
            pair(1 - core, 0x19C, address + core * 0x20000);
            write((1 - core) * 0x400 + 0x19A, 0x40);
            capture(32);
            if (bool(read(0x7C2) & (4u << (1 - core))) != bool(enabled)) return 1;
            ++cases;
        }
    }
    // Muting an effect return must preserve the history heard on unmute.
    // Use the final core so changing its output cannot feed another effect.
    const ReverbCase unmute{1, 0, 1, 0, 0, 1, 0, {}};
    setup(unmute);
    const auto audible = capture(512);
    const auto tail = capture(256);
    for (unsigned channel : {0u, 1u}) {
        setup(unmute);
        const auto reg = 0x764u + 0x28u + 2u * channel;
        const auto gain = read(reg);
        write(reg, 0);
        const auto muted = capture(512);
        if (muted == audible || muted.size() != audible.size()) return 1;
        for (unsigned i = 1 - channel; i < muted.size(); i += 2)
            if (muted[i] != audible[i]) return 1;
        write(reg, gain);
        if (capture(256) != tail) return 1;
        ++cases;
    }
    std::printf("%u scheduled reverb DSP, wet routing, memory/IRQ and snapshot cases passed\n", cases);
}
