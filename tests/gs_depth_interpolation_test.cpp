#include "gs/gs.hpp"
#include "gs/raster.hpp"
#include "gs/gpu/gpu.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

int main(int argc, char **argv) {
    using namespace ps2::gs;
    const bool use_gpu = argc == 2 && std::strcmp(argv[1], "--gpu") == 0;
    setenv("PS2_GS", use_gpu ? "gpu" : "cpu", 1);
    init();
#ifdef PS2_GPU
    if (use_gpu && gpu::mode() == gpu::Mode::off) return 77;
#else
    if (use_gpu) return 77;
#endif
    std::vector<std::uint32_t> initial(kMemorySize / 4), palette(512);

    unsigned cases = 0;
    for (std::uint32_t color : {0x01010101u, 0x80808080u, 0xFFFFFFFFu, 0xD73F8011u})
    for (unsigned gouraud = 0; gouraud < 2; ++gouraud)
    for (unsigned varying_alpha = 0; varying_alpha < 2; ++varying_alpha)
    for (std::uint32_t depth : {1u, 8u, 0xFFFFFFu, 0xFFFFFFFFu})
    for (unsigned greater = 0; greater < 2; ++greater)
    for (unsigned sub = 0; sub < 2; ++sub)
    for (unsigned reverse = 0; reverse < 2; ++reverse) {
        std::memset(memory(), 0, kMemorySize);
        State s{};
        s.prim = 3 | (gouraud << 3); s.prmodecont = s.colclamp = 1;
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
            v[i].r = static_cast<std::uint8_t>(color);
            v[i].g = static_cast<std::uint8_t>(color >> 8);
            v[i].b = static_cast<std::uint8_t>(color >> 16);
            v[i].a = varying_alpha ? static_cast<std::uint8_t>(64 + i * 64) : static_cast<std::uint8_t>(color >> 24);
            v[i].q = 1;
        }
        if (reverse) std::swap(v[0], v[1]);
        ++g_setup_generation;
#ifdef PS2_GPU
        if (use_gpu) {
            std::memcpy(initial.data(), memory(), kMemorySize);
            gpu::write_state(initial, 1, palette);
            gpu::draw(s, v.data(), 3);
            gpu::flush();
            gpu::download(memory());
        } else
#endif
            raster::draw(s, v.data(), 3);
        // Independent integer half-space coverage in 12.4 coordinates.
        const auto edge = [](const Vertex &a, const Vertex &b, int x, int y) {
            return (std::int64_t(a.x) - x) * (std::int64_t(b.y) - y) -
                (std::int64_t(b.x) - x) * (std::int64_t(a.y) - y);
        };
        const int sign = reverse ? -1 : 1;
        unsigned checked = 0, alpha_min = 255, alpha_max = 0;
        const std::uint32_t color_mask = varying_alpha && gouraud ? 0x00FFFFFFu : 0xFFFFFFFFu;
        const std::uint32_t expected_color = varying_alpha ? (color & 0x00FFFFFFu) | 0xC0000000u : color;
        for (unsigned y = 0; y < 32; ++y) for (unsigned x = 0; x < 32; ++x) {
            // Strict interior avoids making this a raster edge-ownership test.
            if (edge(v[0], v[1], x * 16, y * 16) * sign <= 0 ||
                edge(v[1], v[2], x * 16, y * 16) * sign <= 0 ||
                edge(v[2], v[0], x * 16, y * 16) * sign <= 0) continue;
            ++checked;
            const auto z = read_pixel(PSMZ32, 32 * 32, 1, x, y);
            const auto actual = read_pixel(PSMCT32, 0, 1, x, y);
            alpha_min = std::min(alpha_min, actual >> 24);
            alpha_max = std::max(alpha_max, actual >> 24);
            if ((actual & color_mask) != (expected_color & color_mask) || z != depth) {
                std::fprintf(stderr, "%s constant depth/color mismatch: depth %u, greater %u, sub %u, winding %u, gouraud %u at %u,%u: z %u, RGBA %08x expected %08x\n",
                    use_gpu ? "GPU" : "CPU", depth, greater, sub, reverse, gouraud, x, y, z, actual, expected_color);
                return 1;
            }
        }
        if (checked < 200) return 2;
        // Constant RGB must stay exact while an independent alpha gradient varies.
        if (varying_alpha && gouraud && alpha_max - alpha_min < 32) return 3;
        ++cases;
    }
    std::printf("%u %s constant-depth/color, coplanar-test and winding cases passed\n", cases, use_gpu ? "GPU" : "CPU");
}
