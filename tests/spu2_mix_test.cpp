#include "iop/iop.hpp"
#include "iop/spu2.hpp"
#include "spu2_test_setup.hpp"
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <vector>

int main() {
    using namespace ps2::iop;
    unsigned cases = 0;
    for (int sign : {1, -1}) for (unsigned voices : {1u, 4u}) for (unsigned master_left : {0x1000u, 0x3FFFu, 0x4001u}) {
        reset();
        connect_spu_test_mixer();
        std::vector<std::int16_t> output;
        spu2::set_sink([&](const std::int16_t *p, std::size_t n) { output.insert(output.end(), p, p + n * 2); });
        const auto write = [](unsigned at, unsigned value) { spu2::write(at, value, 2); };
        // One looping ADPCM block, filter zero, shift zero: every sample is
        // exactly +/-28672. Put it beyond the SPU's streaming/output rings.
        auto *data = spu2::ram();
        data[0x4000] = 0x0700;
        for (unsigned i = 1; i < 8; ++i) data[0x4000 + i] = sign > 0 ? 0x7777 : 0x9999;
        write(0x760, master_left);
        write(0x762, 0x2000);
        for (unsigned i = 0; i < voices; ++i) {
            const unsigned v = i * 16;
            write(v, 0x3FFF); write(v + 2, 0x2000); write(v + 4, 0x1000);
            write(v + 6, 0x00FF); write(v + 8, 0x1FC0); // fast attack, stable full sustain
            write(0x1C0 + i * 12, 0); write(0x1C2 + i * 12, 0x4000);
        }
        write(0x1A0, (1u << voices) - 1u);
        run(768ull * 32 * 12 * 8);
        spu2::set_sink({});
        if (output.size() < 128 || output.size() % 2) return 2;
        const auto scale = [](std::int64_t sample, std::int64_t gain) { return (sample * gain) >> 15; };
        const auto voice = scale(sign > 0 ? 28559 : -28563, 32767);
        const std::int64_t sum_l = scale(voice, 32766) * voices, sum_r = scale(voice, 16384) * voices;
        const auto core0_l = std::clamp<std::int64_t>(scale(std::clamp<std::int64_t>(sum_l, -32768, 32767), static_cast<std::int16_t>(master_left * 2)), -32768, 32767);
        const auto core0_r = std::clamp<std::int64_t>(scale(std::clamp<std::int64_t>(sum_r, -32768, 32767), 16384), -32768, 32767);
        const auto expected_l = scale(scale(core0_l, 32767), 32766);
        const auto expected_r = scale(scale(core0_r, 32767), 32766);
        // Skip the attack, then check actual stereo PCM from the scheduled SPU.
        for (std::size_t at = 64; at < output.size(); at += 2) {
            if (output[at] != expected_l || output[at + 1] != expected_r) {
                std::fprintf(stderr, "SPU2 mix: sign %d voices %u master %04x: expected %lld/%lld, got %d/%d\n", sign, voices, master_left,
                    static_cast<long long>(expected_l), static_cast<long long>(expected_r), output[at], output[at + 1]);
                return 1;
            }
        }
        ++cases;
    }
    std::printf("%u scheduled SPU2 stereo gain, loud-mix saturation and polarity cases passed\n", cases);
}
