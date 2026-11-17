#include "ps2/memory.hpp"
#include "ps2/system.hpp"
#include "ps2/timing.hpp"
#include "iop/spu2.hpp"
#include "iop/iop.hpp"
#include "hw.hpp"
#include "spu2_test_setup.hpp"
#include <cmath>
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

int main(int argc, char **argv) {
    using namespace ps2;
    bool pal = false, schedule_compare = false, check_timer_at = false; std::string load, save, report;
    std::uint64_t expected_timer = UINT64_MAX, expected_timer_at = UINT64_MAX;
    for (int i = 1; i < argc; ++i) {
        if (!std::strcmp(argv[i], "--pal")) pal = true;
        else if (!std::strcmp(argv[i], "--load") && i + 1 < argc) load = argv[++i];
        else if (!std::strcmp(argv[i], "--save") && i + 1 < argc) save = argv[++i];
        else if (!std::strcmp(argv[i], "--report") && i + 1 < argc) report = argv[++i];
        else if (!std::strcmp(argv[i], "--expect-timer3") && i + 1 < argc) expected_timer = std::strtoull(argv[++i], nullptr, 10);
        else if (!std::strcmp(argv[i], "--expect-timer3-at") && i + 1 < argc) { expected_timer_at = std::strtoull(argv[++i], nullptr, 10); check_timer_at = true; }
        else if (!std::strcmp(argv[i], "--schedule-compare")) schedule_compare = true;
        else return 2;
    }
    // Independent integer anchors for long host-clock runs and index wrap.
    for (bool mode : {false, true}) {
        std::uint64_t ticks = 0;
        for (unsigned i = 0; i < 60000; ++i) ticks += timing::field_ticks(1000000000ull, mode, i);
        if (ticks != (mode ? 1200000000000ull : 1001000000000ull)) return 3;
        if (std::abs(timing::field_milliseconds(mode) * 60000 - (mode ? 1200000.0 : 1001000.0)) > 0.000001) return 4;
#ifdef __SIZEOF_INT128__
        for (std::uint64_t clock : std::array<std::uint64_t, 6>{1, 60, 1001, 294912000, 1000000000, UINT64_MAX})
            for (std::uint64_t index : std::array<std::uint64_t, 5>{0, 1, 3, 65535, UINT64_MAX}) {
                const auto phase = index % (mode ? 50u : 60000u);
                const unsigned __int128 numerator = static_cast<unsigned __int128>(clock) * (mode ? 1u : 1001u);
                const auto denominator = mode ? 50u : 60000u;
                const auto expected = static_cast<std::uint64_t>(numerator * (phase + 1) / denominator - numerator * phase / denominator);
                if (timing::field_ticks(clock, mode, index) != expected) return 8;
            }
#endif
        if (timing::field_ticks(1000000000ull, mode, UINT64_MAX) !=
            timing::field_ticks(1000000000ull, mode, UINT64_MAX % (mode ? 50 : 60000))) return 5;
    }
    setenv("PS2_GS", "cpu", 1); setenv("PS2_INTERP", "1", 1);
    g_options.pal = pal; g_options.max_frames = 600;
    if (!save.empty()) { g_options.save_state_frame = 223; g_options.save_state_path = save; }
    st32(0x10000, 0x24030023); st32(0x10004, 0x0000000C); // ExitThread -> idle clocks.
    boot(0x10000, {});
    if (!load.empty()) { if (!load_state(load)) return 6; }
    else {
        if (schedule_compare) hw::write32(0x10001820, 0);
        connect_spu_test_mixer();
        auto *ram = iop::spu2::ram(); ram[0x4000] = 0x0700;
        for (unsigned i = 1; i < 8; ++i) ram[0x4000 + i] = 0x1357u ^ (i * 0x1101u);
        const auto write = [](unsigned a, unsigned v) { iop::spu2::write(a, v, 2); };
        write(0, 0x3FFF); write(2, 0x2800); write(4, 0x1345);
        write(6, 0x00FF); write(8, 0x1FC0); write(0x1C0, 0); write(0x1C2, 0x4000); write(0x1A0, 1);
    }
    if (expected_timer != UINT64_MAX && hw::read32(0x10001800) != expected_timer) return 9;
    if (check_timer_at && scheduled_at(hw::kEventTimer3) != expected_timer_at) return 10;
    const auto initial = frame_count();
    const auto initial_iop = iop::cycles();
    const auto anchor = load.empty() ? 0 : scheduled_at(hw::kEventVblank);
    const auto ideal = [pal](std::uint64_t field) { return pal ? kEeClock * field / 50 : kEeClock * 1001 * field / 60000; };
    const auto expected_at = [&](std::uint64_t field) { return load.empty() ? ideal(field) : anchor + ideal(field) - ideal(initial + 1); };
    std::uint64_t emitted = 0, checkpoint_emitted = 0, tail_frames = 0, tail_hash = 1469598103934665603ull;
    unsigned first_bad_field = 0; std::uint64_t first_bad_time = 0;
    iop::spu2::set_sink([&](const std::int16_t *pcm, std::size_t n) {
        emitted += n;
        if (!load.empty() || frame_count() >= 223) {
            tail_frames += n;
            for (std::size_t i = 0; i < n * 2; ++i) { tail_hash ^= static_cast<std::uint16_t>(pcm[i]); tail_hash *= 1099511628211ull; }
        }
    });
    g_options.on_vblank = [&] {
        const auto frame = frame_count();
        const auto expected = expected_at(frame);
        if (now() != expected && !first_bad_field) { first_bad_field = frame; first_bad_time = now(); }
        if (frame == 223) checkpoint_emitted = emitted;
        // Simulate a late callback. Independent VBlank must not inherit it.
        g_cpu.budget -= 37;
    };
    run(); iop::spu2::set_sink({});
    // IOP jobs at the target are deferred to the next run. The 32-frame
    // batching boundary is distinct from the continuous 48 kHz sample clock.
    const auto produced = [](std::uint64_t iop) { return iop < 1 ? 0ull : ((iop - 1) / (768 * 32)) * 32; };
    const auto expected_audio = produced(expected_at(600) / 8) - produced(initial_iop);
    const auto blank_end = expected_at(600) + hblank_cycles() * 22u;
    const bool passed = !first_bad_field && emitted == expected_audio && frame_count() == 600 &&
        scheduled_at(hw::kEventVblankEnd) == blank_end && scheduled_at(hw::kEventVblankEnd + 100) == blank_end;
    std::printf("cadence %s initial %llu fields %llu audio %llu expected %llu bad_field %u bad_time %llu tail_frames %llu tail_hash %llu\n", pal ? "PAL" : "NTSC", static_cast<unsigned long long>(initial), static_cast<unsigned long long>(frame_count()), static_cast<unsigned long long>(emitted), static_cast<unsigned long long>(expected_audio), first_bad_field, static_cast<unsigned long long>(first_bad_time), static_cast<unsigned long long>(tail_frames), static_cast<unsigned long long>(tail_hash));
    if (!report.empty()) {
        auto *f = std::fopen(report.c_str(), "w"); if (!f) return 7;
        std::fprintf(f, "%llu %llu %llu %llu\n", static_cast<unsigned long long>(emitted), static_cast<unsigned long long>(checkpoint_emitted), static_cast<unsigned long long>(tail_frames), static_cast<unsigned long long>(tail_hash)); std::fclose(f);
    }
    return passed ? 0 : 1;
}
