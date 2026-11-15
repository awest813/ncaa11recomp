#include "gs/gs.hpp"
#include "gs/raster.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

int main() {
    using namespace ps2::gs;
    setenv("PS2_GS", "cpu", 1);
    init();
    unsigned cases = 0;
    for (std::uint32_t depth : {1u, 8u, 0xFFFFFFu, 0xFFFFFFFFu})
    for (unsigned greater = 0; greater < 2; ++greater)
    for (unsigned sub = 0; sub < 2; ++sub)
    for (unsigned reverse = 0; reverse < 2; ++reverse) {
        std::memset(memory(), 0, kMemorySize);
        State s{};
        s.prim = 3; s.prmodecont = s.colclamp = 1;
        auto &c = s.ctx[0];
        c.frame = 1ull << 16;
        c.zbuf = 32;
        c.scissor = (31ull << 16) | (31ull << 48);
        c.test = (1ull << 16) | (std::uint64_t(2 + greater) << 17);
        for (unsigned y = 0; y < 32; ++y) for (unsigned x = 0; x < 32; ++x)
            write_pixel(PSMZ32, 32 * 32, 1, x, y, depth - greater);
        std::array<Vertex, 3> v{};
        constexpr unsigned xs[] = {1, 31, 4}, ys[] = {2, 5, 29};
        for (unsigned i = 0; i < 3; ++i) {
            v[i].x = xs[i] * 16 + sub * 7;
            v[i].y = ys[i] * 16 + sub * 3;
            v[i].z = depth;
            v[i].r = v[i].g = v[i].b = v[i].a = 128;
            v[i].q = 1;
        }
        if (reverse) std::swap(v[0], v[1]);
        ++g_setup_generation;
        raster::draw(s, v.data(), 3);
        // Independent integer half-space coverage in 12.4 coordinates.
        const auto edge = [](const Vertex &a, const Vertex &b, int x, int y) {
            return (std::int64_t(a.x) - x) * (std::int64_t(b.y) - y) -
                (std::int64_t(b.x) - x) * (std::int64_t(a.y) - y);
        };
        const int sign = reverse ? -1 : 1;
        unsigned checked = 0;
        for (unsigned y = 0; y < 32; ++y) for (unsigned x = 0; x < 32; ++x) {
            // Strict interior avoids making this a raster edge-ownership test.
            if (edge(v[0], v[1], x * 16, y * 16) * sign <= 0 ||
                edge(v[1], v[2], x * 16, y * 16) * sign <= 0 ||
                edge(v[2], v[0], x * 16, y * 16) * sign <= 0) continue;
            ++checked;
            const auto z = read_pixel(PSMZ32, 32 * 32, 1, x, y);
            const auto color = read_pixel(PSMCT32, 0, 1, x, y);
            if (!color || z != depth) {
                std::fprintf(stderr, "Constant-depth mismatch: depth %u, greater %u, sub %u, winding %u at %u,%u: z %u, color %08x\n",
                    depth, greater, sub, reverse, x, y, z, color);
                return 1;
            }
        }
        if (checked < 200) return 2;
        ++cases;
    }
    std::printf("%u constant-depth, coplanar-test and winding cases passed\n", cases);
}
