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
    std::puts("Actual version 8/10/13 synthetic snapshots retain their audible sample windows and envelope timing");
}
