#include "iop/iop.hpp"
#include "iop/spu2.hpp"
#include "ps2/state.hpp"
#include "spu2_test_setup.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>

namespace {
using PCM = std::vector<std::int16_t>;
struct SweepCase { const char *name; int initial; unsigned reg; int final; std::array<std::uint32_t, 4> pcm; };
#include "spu2_sweep_golden.hpp"
void write(unsigned at, unsigned value) { ps2::iop::spu2::write(at, value, 2); }
int current(unsigned at) { return static_cast<std::int16_t>(ps2::iop::spu2::read(at, 2)); }
unsigned control(unsigned core, bool master) { return master ? 0x760 + core * 0x28 : core * 0x400; }
unsigned actual(unsigned core, bool master) { return control(core, master) + (master ? 0x10 : 0xC); }
void direct(unsigned at, int level) { write(at, static_cast<unsigned>(level / 2) & 0x7FFFu); }
int scale(int value, int gain) {
    const auto product = static_cast<std::int64_t>(value) * gain;
    return static_cast<int>((product - (product < 0 ? 32767 : 0)) / 32768);
}
int routed(unsigned core, bool master, int level) {
    int value = master ? scale(4075, level) : scale(scale(4076, level), 32766);
    return core ? value : scale(scale(value, 32767), 32766);
}
PCM capture(unsigned samples = 64) {
    PCM pcm;
    ps2::iop::spu2::set_sink([&](const std::int16_t *p, std::size_t n) { pcm.insert(pcm.end(), p, p + n * 2); });
    ps2::iop::run(768ull * samples * 8 + 8);
    ps2::iop::spu2::set_sink({});
    return pcm;
}
std::uint32_t checksum(const PCM &pcm) {
    std::uint32_t result = ~0u;
    for (auto sample : pcm) for (unsigned shift : {0u, 8u}) {
        result ^= (static_cast<std::uint16_t>(sample) >> shift) & 255;
        for (unsigned bit = 0; bit < 8; ++bit) result = result >> 1 ^ (0xEDB88320u & (0u - (result & 1)));
    }
    return ~result;
}
void start(unsigned core, bool audible = true) {
    using namespace ps2::iop;
    reset(); connect_spu_test_mixer();
    auto *ram = spu2::ram(); ram[0x4000] = 0x0700;
    for (unsigned i = 1; i < 8; ++i) ram[0x4000 + i] = 0x1111;
    const unsigned base = core * 0x400;
    write(base, 0x3FFF); write(base + 2, 0x3FFF); write(base + 4, 0x1000);
    write(base + 6, 0x00FF); write(base + 8, 0x1FC0);
    write(base + 0x1C0, 0); write(base + 0x1C2, 0x4000);
    if (audible) write(base + 0x1A0, 1);
    capture();
}
bool fail(const char *name, unsigned core, bool master) {
    std::fprintf(stderr, "Sweep %s core %u %s failed\n", name, core, master ? "master" : "voice"); return false;
}
}

int main() {
    unsigned cases = 0;
    for (bool master : {false, true}) for (unsigned core : {0u, 1u}) {
        const unsigned reg = control(core, master), live = actual(core, master);
        for (const auto &test : kCases) {
            start(core);
            direct(reg, test.initial); direct(reg + 2, test.initial);
            write(reg, test.reg); write(reg + 2, test.reg);
            const auto pcm = capture();
            const auto expected = test.pcm[(master ? 2 : 0) + core];
            if (pcm.size() != 128 || checksum(pcm) != expected || current(live) != test.final || current(live + 2) != test.final) {
                std::fprintf(stderr, "expected PCM %08X and level %d, got %08X and %d/%d\n", expected, test.final, checksum(pcm), current(live), current(live + 2));
                fail(test.name, core, master); return 1;
            }
            // Current-volume registers are read-only; command registers retain
            // the programmed sweep bits rather than returning current gain.
            write(live, 0x5555); write(live + 2, 0xAAAA);
            if (current(live) != test.final || current(live + 2) != test.final || ps2::iop::spu2::read(reg, 2) != test.reg) return 1;
            ++cases;
        }
        for (unsigned side : {0u, 1u}) {
            start(core);
            direct(reg, 8192); direct(reg + 2, 8192);
            direct(reg + side * 2, 4096); write(reg + side * 2, 0x802C);
            const auto pcm = capture();
            for (unsigned n = 0; n < 64; ++n) for (unsigned s = 0; s < 2; ++s)
                if (pcm[n * 2 + s] != routed(core, master, s == side ? 4096 + 7 * (n + 1) : 8192)) { fail("channel independence", core, master); return 1; }
            ++cases;
        }
        // Half a 128-sample clock, followed by a 64-sample clock: the retained
        // half-cycle produces a single step on output 32, not output 1 or 64.
        start(core); direct(reg, 4096); write(reg, 0x8048); capture();
        write(reg, 0x8044);
        const auto changed = capture(32);
        for (unsigned n = 0; n < 32; ++n)
            if (changed[n * 2] != routed(core, master, n == 31 ? 4103 : 4096)) { fail("rate change retained phase", core, master); return 1; }
        ++cases;
        // A partial clock and its current gain both survive a new snapshot.
        start(core); direct(reg, 4096); write(reg, 0x8048); capture();
        ps2::state::Writer saved; saved.set_version(11); ps2::iop::state(saved);
        const auto expected = capture(); capture();
        ps2::state::Reader restored(saved.out.data(), saved.out.size()); restored.set_version(11); ps2::iop::state(restored);
        if (capture() != expected) { fail("snapshot clock/gain", core, master); return 1; }
        ++cases;
        // No key-on is required to advance volume sweeps. The frozen rate must
        // remain frozen for longer than the slowest finite clock period.
        start(core, false); direct(reg, 4096); write(reg, 0x802C); capture();
        if (current(live) != 4544) { fail("inactive clock", core, master); return 1; }
        direct(reg, 1234); write(reg, 0x807F); capture(65536);
        if (current(live) != 1234) { fail("frozen clock", core, master); return 1; }
        ++cases;
    }
    for (unsigned core : {0u, 1u}) {
        // Construct the legacy elapsed-tick wire representation from a known
        // half-clock state. The unique POD pair identifies only that voice's
        // sweep state; the old elapsed count is 64, not the new Q15 value 16384.
        start(core, false); direct(core * 0x400, 24576); write(core * 0x400, 0x8048); capture();
        ps2::state::Writer legacy; legacy.set_version(9); ps2::iop::state(legacy);
        const std::array<std::int32_t, 2> pair = {16384, 24576};
        const auto *pattern = reinterpret_cast<const std::uint8_t *>(pair.data());
        auto found = std::search(legacy.out.begin(), legacy.out.end(), pattern, pattern + sizeof pair);
        if (found == legacy.out.end() || std::search(found + sizeof pair, legacy.out.end(), pattern, pattern + sizeof pair) != legacy.out.end()) return 1;
        const std::int32_t old_elapsed = 64; std::memcpy(&*found, &old_elapsed, sizeof old_elapsed);
        ps2::state::Reader reader(legacy.out.data(), legacy.out.size()); reader.set_version(9); ps2::iop::state(reader);
        capture(32); if (current(core * 0x400 + 0xC) != 24576) return 1;
        capture(32); if (current(core * 0x400 + 0xC) != 24583) return 1;
        ++cases;
        // Old master sweep states had no current level or clock. Migration
        // starts from the full gain rendered by that runtime; fixed gains keep
        // their actual programmed value. Exact old sweep history is unavailable.
        write(control(core, true), 0xA02C); direct(control(core, true) + 2, 8192);
        ps2::state::Writer old_master; old_master.set_version(9); ps2::iop::state(old_master);
        ps2::state::Reader old_reader(old_master.out.data(), old_master.out.size()); old_reader.set_version(9); ps2::iop::state(old_reader);
        if (current(actual(core, true)) != 32767 || current(actual(core, true) + 2) != 8192) return 1;
        capture(); if (current(actual(core, true)) != 32767 - 64 * 8) return 1;
        ++cases;
    }
    std::printf("%u scheduled SPU2 voice/master sweep PCM, phase, inactive clock, readback and snapshot cases passed\n", cases);
}
