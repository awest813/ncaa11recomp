#include "iop/iop.hpp"
#include "iop/spu2.hpp"
#include "ps2/state.hpp"
#include "ps2/state_file.hpp"
#include "spu2_test_setup.hpp"
#include "spu2_envelope_clock_golden.hpp"
#include <cstdio>
#include <vector>

namespace {
using PCM = std::vector<std::int16_t>;
void write(unsigned at, unsigned value) { ps2::iop::spu2::write(at, value, 2); }
void start(unsigned core, unsigned a1, unsigned a2) {
    ps2::iop::reset(); connect_spu_test_mixer();
    auto *ram = ps2::iop::spu2::ram(); ram[0x4000] = 0x0700;
    for (unsigned i = 1; i < 8; ++i) ram[0x4000 + i] = 0x1111;
    const unsigned base = core * 0x400;
    write(base, 0x3FFF); write(base + 2, 0x3FFF); write(base + 4, 0x1000);
    write(base + 6, a1); write(base + 8, a2);
    write(base + 0x1C0, 0); write(base + 0x1C2, 0x4000);
    write(base + 0x1A0, 1);
}
PCM capture(unsigned frames) {
    PCM pcm;
    ps2::iop::spu2::set_sink([&](const std::int16_t *p, std::size_t n) { pcm.insert(pcm.end(), p, p + 2 * n); });
    ps2::iop::run(768ull * frames * 8 + 8);
    ps2::iop::spu2::set_sink({}); return pcm;
}
unsigned checksum(const PCM &pcm) {
    unsigned crc = ~0u;
    for (auto sample : pcm) for (unsigned shift : {0u, 8u}) {
        crc ^= (static_cast<unsigned>(sample) >> shift) & 255;
        for (unsigned bit = 0; bit < 8; ++bit) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1)));
    }
    return ~crc;
}
void apply(unsigned base, const EnvelopeEvent &event) {
    if (event.actions & 2) write(base + 6, event.a1);
    if (event.actions & 4) write(base + 8, event.a2);
    if (event.actions & 8) write(base + 0x1A0, 1);
    if (event.actions & 16) write(base + 0x1A4, 1);
    if (event.actions & 1) write(base + 0xA, event.env);
}
bool check(unsigned core, unsigned test, unsigned batch, unsigned level, unsigned crc, const PCM &pcm, unsigned frames) {
    const auto actual = ps2::iop::spu2::read(core * 0x400 + 0xA, 2);
    if (actual != level || pcm.size() != 2 * frames || checksum(pcm) != crc) {
        std::fprintf(stderr, "envelope core %u case %u batch %u: ENVX expected %u got %u; PCM expected %08x got %08x (%zu frames)\n", core, test, batch, level, actual, crc, checksum(pcm), pcm.size() / 2); return false;
    }
    return true;
}
}
int main() {
    unsigned cases = 0;
    for (unsigned core : {0u, 1u}) {
        unsigned test = 0;
        for (const auto &events : kEnvelopeEvents) {
            start(core, events[0].a1, events[0].a2);
            unsigned batch = 0;
            for (const auto &event : events) {
                apply(core * 0x400, event);
                if (!check(core, test, batch++, event.level, event.pcm[core], capture(32), 32)) return 1;
                ++cases;
                if (batch == 3 && test % 37 == 0) {
                    ps2::state::Writer saved; saved.set_version(ps2::state::kFileVersion); ps2::iop::state(saved);
                    ps2::state::Writer legacy; legacy.set_version(13); ps2::iop::state(legacy);
                    ps2::state::Writer unchanged; unchanged.set_version(ps2::state::kFileVersion); ps2::iop::state(unchanged);
                    if (saved.out != unchanged.out) { std::fprintf(stderr, "legacy export mutated live envelope clock\n"); return 1; }
                    const auto expected = capture(96);
                    ps2::state::Reader restored(saved.out.data(), saved.out.size());
                    restored.set_version(ps2::state::kFileVersion); ps2::iop::state(restored);
                    if (capture(96) != expected) { std::fprintf(stderr, "snapshot lost fractional envelope progress\n"); return 1; }
                    ps2::state::Reader rewind(saved.out.data(), saved.out.size());
                    rewind.set_version(ps2::state::kFileVersion); ps2::iop::state(rewind);
                    ++cases;
                }
            }
            ++test;
        }
        for (const auto &test : kSlowEnvelopes) {
            start(core, test.a1, 0x1FC0);
            if (!check(core, test.a1, 0, test.level, test.pcm[core], capture(test.frames), test.frames)) return 1;
            ++cases;
        }
    }
    std::printf("%u independent scheduled envelope PCM/ENVX batches and slow-rate trajectories passed\n", cases);
}
