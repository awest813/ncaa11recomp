#include "gs/gs.hpp"
#include "gs/raster.hpp"
#include "gs/gpu/gpu.hpp"
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

// Independent rational anchors, rather than treating either renderer as truth.
// At (18,5), S/Q*32 is exactly 27, T/Q*32 is 800/57.
// After the subpixel shift, at (24,5) they are 34 and 1388/171.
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
    const auto texel = [](unsigned x, unsigned y) {
        return ((x * 31 + y * 19) & 255u) | (((x * 7 + y * 37) & 255u) << 8) |
            (((x * 59 + y * 3) & 255u) << 16) | (128u << 24);
    };
    unsigned cases = 0;
    for (unsigned sub = 0; sub < 2; ++sub) for (unsigned reverse = 0; reverse < 2; ++reverse) for (int shift = -1; shift <= 1; ++shift) {
        std::memset(memory(), 0, kMemorySize);
        raster::reset();
        for (unsigned y = 0; y < 32; ++y) for (unsigned x = 0; x < 32; ++x) write_pixel(PSMCT32, 256, 1, x, y, texel(x, y));
        State s{};
        s.prim = 3 | (1u << 3) | (1u << 4); // perspective textured triangle
        s.prmodecont = s.colclamp = 1;
        auto &c = s.ctx[0];
        c.frame = 1ull << 16;
        c.zbuf = 1ull << 32;
        c.scissor = (31ull << 16) | (31ull << 48);
        c.tex0 = 256 | (1ull << 14) | (5ull << 26) | (5ull << 30) | (1ull << 34) | (1ull << 35);
        std::array<Vertex, 3> v{};
        constexpr unsigned xs[] = {1, 31, 4}, ys[] = {2, 5, 29};
        for (unsigned i = 0; i < 3; ++i) {
            auto &p = v[i];
            p.x = xs[i] * 16 + sub * 7;
            p.y = ys[i] * 16 + sub * 3;
            p.z = 100; p.r = p.g = p.b = p.a = 128; p.f = 255;
            p.q = i == 0 ? .125f : i == 1 ? .5f : 2.f;
            p.s = ((i == 1 ? 1.25f : .0625f) + shift / 16384.f) * p.q;
            p.t = (i == 2 ? 1.5f : .125f) * p.q;
        }
        if (reverse) std::swap(v[0], v[1]);
        ++g_setup_generation;
#ifdef PS2_GPU
        if (use_gpu) {
            std::vector<std::uint32_t> initial(kMemorySize / 4), palette(512);
            std::memcpy(initial.data(), memory(), kMemorySize);
            gpu::write_state(initial, 1, palette);
            gpu::draw(s, v.data(), 3);
            gpu::download(memory());
        } else {
            raster::draw(s, v.data(), 3);
        }
#else
        raster::draw(s, v.data(), 3);
#endif
        const unsigned x = sub ? 24 : 18, u = (sub ? 34 : 27) - (shift < 0 ? 1 : 0), t = sub ? 8 : 14;
        const auto expected = texel(u & 31u, t), actual = read_pixel(PSMCT32, 0, 1, x, 5);
        if (actual != expected) {
            std::fprintf(stderr, "Perspective boundary mismatch: sub %u, winding %u, shift %d: expected %08x, got %08x\n", sub, reverse, shift, expected, actual);
            return 1;
        }
        ++cases;
    }
    std::printf("%u %s rational perspective, winding and texel-boundary cases passed\n", cases, use_gpu ? "GPU" : "CPU");
}
