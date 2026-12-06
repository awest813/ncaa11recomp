#include "iop/iop.hpp"
#include "iop/spu2.hpp"
#include "ps2/state.hpp"
#include "ps2/state_file.hpp"
#include "spu2_test_setup.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <vector>

namespace {
using PCM = std::vector<std::int16_t>;
void write(unsigned at, unsigned value) { ps2::iop::spu2::write(at, value, 2); }
int gain(int sample, int volume) {
    // Independent signed fixed-point floor, including negative-gain cases.
    const std::int64_t product = static_cast<std::int64_t>(sample) * volume;
    return static_cast<int>((product - (product < 0 ? 32767 : 0)) / 32768);
}
int dac(unsigned core, int voice) {
    int result = gain(voice, 32766);
    if (!core) result = gain(gain(result, 32767), 32766);
    return result;
}
PCM capture(unsigned count = 64) {
    PCM pcm;
    ps2::iop::spu2::set_sink([&](const std::int16_t *p, std::size_t n) { pcm.insert(pcm.end(), p, p + n * 2); });
    ps2::iop::run(768ull * count * 8 + 8);
    ps2::iop::spu2::set_sink({});
    return pcm;
}
bool stereo(const PCM &pcm, int left, int right, const char *label) {
    if (pcm.size() < 128) return false;
    for (std::size_t i = 0; i < pcm.size(); i += 2)
        if (pcm[i] != left || pcm[i + 1] != right) {
            std::fprintf(stderr, "%s sample %zu: expected %d/%d, got %d/%d\n", label, i / 2, left, right, pcm[i], pcm[i + 1]);
            return false;
        }
    return true;
}
void mask(unsigned core, unsigned reg, unsigned bits) {
    write(core * 0x400 + reg, bits & 0xFFFF);
    write(core * 0x400 + reg + 2, bits >> 16);
}
void start(unsigned core, unsigned voice) {
    using namespace ps2::iop;
    reset(); connect_spu_test_mixer();
    auto *ram = spu2::ram();
    ram[0x4000] = 0x0700;
    for (unsigned i = 1; i < 8; ++i) ram[0x4000 + i] = 0x1111;
    const unsigned base = core * 0x400, v = base + voice * 16;
    write(v, 0x3FFF); write(v + 2, 0x3FFF); write(v + 4, 0x1000);
    write(v + 6, 0x00FF); write(v + 8, 0x1FC0);
    write(base + 0x1C0 + voice * 12, 0); write(base + 0x1C2 + voice * 12, 0x4000);
    write(base + (voice < 16 ? 0x1A0 : 0x1A2), 1u << (voice % 16));
    capture();
}
}

int main() {
    using namespace ps2::iop;
    // Phase-zero Gaussian constant +4096 is +4077. Full ADSR, then voice gain.
    const int voice = gain(gain(4077, 32767), 32766);
    unsigned cases = 0;
    for (unsigned core : {0u, 1u}) for (unsigned v : {0u, 1u, 3u, 15u, 16u, 23u}) {
        start(core, v);
        for (unsigned reg : {0x188u, 0x18Cu, 0x190u, 0x194u}) mask(core, reg, 0);
        mask(core, 0x188, 1u << v);
        if (!stereo(capture(), dac(core, voice), 0, "VMIX left only")) return 1;
        mask(core, 0x188, 0); mask(core, 0x190, 1u << v);
        if (!stereo(capture(), 0, dac(core, voice), "VMIX right only")) return 1;
        mask(core, 0x190, 0); mask(core, 0x194, 1u << v);
        if (!stereo(capture(512), 0, 0, "wet-only is not a dry output")) return 1;
        // Hardware capture rings contain the wet VOICE bus even with EVOL zero
        // and effects disabled. Masking a voice must not stop ADSR/raw capture.
        const auto *ram = spu2::ram();
        for (unsigned i = 0; i < 512; ++i) {
            if (ram[0x1000 + core * 0x800 + i] || ram[0x1200 + core * 0x800 + i] ||
                ram[0x1400 + core * 0x800 + i] || static_cast<std::int16_t>(ram[0x1600 + core * 0x800 + i]) != voice) {
                std::fprintf(stderr, "wrong dry/wet capture core %u voice %u\n", core, v); return 1;
            }
            if ((v == 1 || v == 3) && static_cast<std::int16_t>(ram[(v == 1 ? 0x400 : 0x600) + core * 0x800 + i]) != gain(4077, 32767)) return 1;
        }
        if (spu2::read(core * 0x400 + v * 16 + 0xA, 2) != 32767) return 1;
        cases += 3;
    }
    for (unsigned core : {0u, 1u}) {
        start(core, 0);
        write(core * 0x400 + 0x198, 0x800); // dry voice left
        if (!stereo(capture(), dac(core, voice), 0, "MMIX voice left")) return 1;
        write(core * 0x400 + 0x198, 0x400);
        if (!stereo(capture(), 0, dac(core, voice), "MMIX voice right")) return 1;
        write(core * 0x400 + 0x198, 0x300); // wet voice only
        if (!stereo(capture(), 0, 0, "MMIX dry voice disabled")) return 1;
        cases += 3;
    }
    start(0, 0);
    write(0x598, 0); // disconnect external core-0 feed at core 1
    if (!stereo(capture(), 0, 0, "core 0 cannot bypass core 1")) return 1;
    write(0x598, 8);
    const int external = gain(voice, 32766);
    if (!stereo(capture(), dac(0, voice), 0, "external left gate")) return 1;
    write(0x598, 4);
    if (!stereo(capture(), 0, dac(0, voice), "external right gate")) return 1;
    write(0x598, 12); write(0x790, 0x4000); write(0x792, 0xC000); // AVOL signed +1/2, -1/2
    if (!stereo(capture(), gain(gain(external, 16384), 32766), gain(gain(external, -16384), 32766), "external gain/polarity")) return 1;
    write(0x788, 0); write(0x78A, 0);
    if (!stereo(capture(), 0, 0, "core 1 master gates core 0")) return 1;
    cases += 5;
    // AutoDMA is consumed independently of MMIX. Both cores have separate BVOL
    // input gains; core 1 AVOL applies to core 0 output, never its own DMA input.
    for (unsigned core : {0u, 1u}) {
        reset(); connect_spu_test_mixer();
        const unsigned base = core * 0x400;
        auto *input = reinterpret_cast<std::int16_t *>(ram_ptr(0x10000));
        std::fill_n(input, 256, 12000); std::fill_n(input + 256, 256, -9000);
        write(base + 0x1B0, 1u << core);
        write(0x76C + core * 0x28, 0x4000); write(0x76E + core * 0x28, 0xC000);
        write(base + 0x198, 0x80); // dry input left
        spu2::dma(core, 0x10000, 256, true, -1);
        // The first burst fills the upper half. Playback follows the chip's
        // global cursor, reaching that half at output256 rather than DMA issue.
        if (!stereo(capture(256), 0, 0, "unfilled initial input half")) return 1;
        if (!stereo(capture(), dac(core, gain(12000, 16384)), 0, "DMA left gate and BVOL")) return 1;
        write(base + 0x198, 0x40);
        if (!stereo(capture(), 0, dac(core, gain(-9000, -16384)), "DMA right gate and BVOL")) return 1;
        write(base + 0x198, 0);
        if (!stereo(capture(), 0, 0, "DMA dry disabled")) return 1;
        if (!stereo(capture(), 0, 0, "DMA disabled while draining")) return 1;
        write(base + 0x198, 0xC0);
        if (!stereo(capture(), 0, 0, "unfilled lower half")) return 1;
        capture(192);
        if (!stereo(capture(), dac(core, gain(12000, 16384)), dac(core, gain(-9000, -16384)), "input RAM repeats until replaced")) return 1;
        cases += 7;
    }
    // Both cores can watch the same input or capture-ring word. Only the
    // low 20 address bits reach sound RAM. The first two PS1 rings are idle.
    for (unsigned base = 0; base < 0x2800; base += 0x200) {
        reset(); connect_spu_test_mixer();
        for (unsigned core : {0u, 0x400u}) {
            write(core + 0x19C, core ? 0x10 : 0);
            write(core + 0x19E, base + 7);
            write(core + 0x19A, 0x40);
        }
        capture(4);
        if (spu2::read(0x7C2, 2) & 0xC) return 1;
        capture(8);
        const unsigned expected = base < 0x400 ? 0 : 0xC;
        if ((spu2::read(0x7C2, 2) & 0xC) != expected) {
            std::fprintf(stderr, "unexpected IRQ latches for ring base %04X\n", base);
            return 1;
        }
        ++cases;
    }
    for (unsigned words : {0u, 1u, 127u, 129u}) {
        reset(); connect_spu_test_mixer();
        std::fill_n(ram_ptr(0x10000), 1024, 0x5A);
        std::fill_n(spu2::ram()+0x2000, 0x400, 0x1234);
        write(0x1B0, 1);
        spu2::dma(0, 0x10000, words, true, -1);
        capture(32);
        const auto *input = spu2::ram()+0x2000;
        if (input[0] != 0x1234) return 1;
        if (words < 128 && (input[0x100] != 0x1234 || input[0x300] != 0x1234)) return 1;
        if (words == 129 && (input[0x100] != 0x5A5A || input[0x300] != 0x5A5A || input[0x301] != 0x5A5A || input[0x302] != 0x1234 || input[0x200] != 0x1234)) return 1;
        ++cases;
    }
    start(0, 0);
    write(0x598, 8); write(0x790, 0x4000);
    ps2::state::Writer saved;
    saved.set_version(ps2::state::kFileVersion); ps2::iop::state(saved);
    const auto expected = capture();
    write(0x598, 0); write(0x760, 0);
    if (!stereo(capture(), 0, 0, "changed routing before restore")) return 1;
    ps2::state::Reader reader(saved.out.data(), saved.out.size());
    reader.set_version(ps2::state::kFileVersion); ps2::iop::state(reader);
    if (capture() != expected) { std::fprintf(stderr, "snapshot failed to restore routing/gains\n"); return 1; }
    ++cases;
    std::printf("%u scheduled SPU2 voice/bus gates, capture, cascaded cores and DMA gain cases passed\n", cases);
}
