#include "gs/gs.hpp"
#include "gs/gpu/gpu.hpp"
#include "gs/raster.hpp"
#include <algorithm>
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace {
#include "gs_texfunc_golden.hpp"
}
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
    unsigned cases = 0;
    for (unsigned flat = 0; flat < 2; ++flat)
    for (unsigned texture = 0; texture < 2; ++texture)
    for (unsigned tfx = 0; tfx < 4; ++tfx)
    for (unsigned tcc = 0; tcc < 2; ++tcc)
    for (unsigned test = 0; test < 2; ++test)
    for (unsigned reverse = 0; reverse < 2; ++reverse) {
        std::memset(memory(), 0, kMemorySize);
        raster::reset();
        write_pixel(PSMCT32, 512 + texture, 1, 0, 0, texture ? 0x80FFFFFF : 0xFFFFFFFF);
        State s{};
        s.prim = 3 | 16 | 256 | (flat ? 0 : 8);
        s.prmodecont = s.colclamp = 1;
        auto &c = s.ctx[0];
        c.frame = 1ull << 16;
        c.zbuf = 1ull << 32;
        c.scissor = (63ull << 16) | (63ull << 48);
        c.tex0 = (512 + texture) | (1ull << 14) | (std::uint64_t(tcc) << 34) | (std::uint64_t(tfx) << 35);
        c.test = test ? 1 | (6ull << 1) | (127ull << 4) : 0;
        std::array<Vertex, 3> vertices{};
        constexpr unsigned xs[] = {0, 64, 0}, ys[] = {0, 0, 64};
        constexpr unsigned rgba[] = {0x40781140, 0x41771341, 0x42761542};
        for (unsigned i = 0; i < 3; ++i) {
            auto &v = vertices[i];
            v.x = xs[i] * 16; v.y = ys[i] * 16;
            v.r = rgba[i]; v.g = rgba[i] >> 8; v.b = rgba[i] >> 16; v.a = rgba[i] >> 24;
            v.q = 1; v.f = 255;
        }
        if (reverse) std::swap(vertices[0], vertices[1]);
        ++g_setup_generation;
#ifdef PS2_GPU
        if (use_gpu) {
            std::vector<std::uint32_t> initial(kMemorySize / 4), palette(512);
            std::memcpy(initial.data(), memory(), kMemorySize);
            gpu::write_state(initial, 1, palette);
            gpu::draw(s, vertices.data(), 3);
            gpu::flush(); gpu::download(memory());
        } else
#endif
            raster::draw(s, vertices.data(), 3);
        // At (16,8), barycentric weights are exactly(5/8,1/4,1/8), giving
        // RGBA(64.5,18,119.5,64.5). Truncation before modulation also changes
        // whether textured alpha is greater than127, discarding entire pixels.
        auto expected = kExpected[flat][texture][tfx][tcc];
        if (test && expected >> 24 <= 127) expected = 0;
        const auto actual = read_pixel(PSMCT32, 0, 1, 16, 8);
        if (actual != expected) {
            std::fprintf(stderr, "%s texture-function case %u flat %u texture %u TFX %u TCC %u alpha-test %u winding %u: %08x expected %08x\n",
                use_gpu ? "GPU" : "CPU", cases, flat, texture, tfx, tcc, test, reverse, actual, expected);
            return 1;
        }
        ++cases;
    }
    std::printf("%u %s rational fractional-color, texture-function and alpha-test cases passed\n", cases, use_gpu ? "GPU" : "CPU");
}
