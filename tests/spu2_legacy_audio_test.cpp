#include "iop/iop.hpp"
#include "iop/spu2.hpp"
#include "ps2/state.hpp"
#include <zlib.h>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

std::vector<std::uint8_t> read_fixture(unsigned version, const char *kind) {
    const auto path = std::string(PS2_FIXTURE_DIR) + "/spu2-legacy-v" + std::to_string(version) + "." + kind + ".gz";
    gzFile file = gzopen(path.c_str(), "rb");
    if (!file) throw std::runtime_error("cannot open legacy fixture");
    std::vector<std::uint8_t> bytes;
    std::array<std::uint8_t, 16384> chunk;
    int n;
    while ((n = gzread(file, chunk.data(), chunk.size())) > 0) bytes.insert(bytes.end(), chunk.begin(), chunk.begin() + n);
    const auto status = gzclose(file);
    if (n < 0 || status != Z_OK) throw std::runtime_error("invalid compressed fixture");
    return bytes;
}
int main() {
    for (unsigned version : {8u, 10u, 13u}) {
        ps2::iop::reset();
        const auto state = read_fixture(version, "state"), expected = read_fixture(version, "pcm");
        ps2::state::Reader reader(state.data(), state.size()); reader.set_version(version); ps2::iop::state(reader);
        std::vector<std::int16_t> pcm;
        ps2::iop::spu2::set_sink([&](const std::int16_t *p, std::size_t n) { pcm.insert(pcm.end(), p, p + n * 2); });
        ps2::iop::run(768ull * 64 * 8 + 8);
        ps2::iop::spu2::set_sink({});
        if (pcm.size() * 2 != expected.size() || std::memcmp(pcm.data(), expected.data(), expected.size())) {
            std::fprintf(stderr, "version %u migration changed the next 64 stereo samples\n", version); return 1;
        }
    }
    for (unsigned core : {0u, 1u}) {
        const auto load = [core](const char *kind) {
            ps2::iop::reset();
            const auto bytes = read_fixture(9, (std::string(kind) + "-core" + std::to_string(core) + ".state").c_str());
            ps2::state::Reader reader(bytes.data(), bytes.size()); reader.set_version(9); ps2::iop::state(reader);
        };
        const auto advance = [](unsigned samples) { ps2::iop::run(768ull * samples * 8 + 8); };
        const auto current = [](unsigned reg) { return static_cast<std::int16_t>(ps2::iop::spu2::read(reg, 2)); };
        load("sweep");
        advance(32); if (current(core * 0x400 + 0xC) != 24576) return 2;
        advance(32); if (current(core * 0x400 + 0xC) != 24583) return 3;
        load("master");
        if (current(0x770 + core * 0x28) != 32767 || current(0x772 + core * 0x28) != 8192) return 4;
        advance(64); if (current(0x770 + core * 0x28) != 32767 - 64 * 8) return 5;
    }
    std::puts("Actual version8/9/10/13 snapshots retain audible windows, elapsed sweep clocks and master migration");
}
