#include "gs/gs.hpp"
#include "gs/gpu/gpu.hpp"
#include "gs/raster.hpp"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace {
struct BilinearCase { std::uint32_t colors[4], expected[256]; };
#include "gs_bilinear_golden.hpp"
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
    std::vector<std::uint32_t> initial(kMemorySize / 4), palette(512);
    std::vector<std::uint8_t> actual(kMemorySize);
    unsigned cases = 0, pattern = 0;
    for (const auto &test : kBilinearCases) {
        for (unsigned mode = 0; mode < 5; ++mode) {
            std::memset(memory(), 0, kMemorySize); raster::reset();
            const bool fixed = mode == 0 || mode == 4;
            const int x0 = mode == 3 ? -1 : mode == 4 ? 63 : 7;
            const int y0 = mode == 3 ? -1 : mode == 4 ? 31 : 11;
            for (unsigned corner = 0; corner < 4; ++corner)
                write_pixel(PSMCT32, 256, 1, (x0 + (corner & 1)) & 63, (y0 + (corner >> 1)) & 31, test.colors[corner]);
            State s{};
            s.prim = (1u << 4) | (fixed ? 1u << 8 : 0); // textured points
            s.prmodecont = s.colclamp = 1;
            auto &c = s.ctx[0];
            c.frame = 1ull << 16; c.zbuf = 1ull << 32;
            c.scissor = (15ull << 16) | (15ull << 48);
            c.tex0 = 256 | (1ull << 14) | (6ull << 26) | (5ull << 30) | (1ull << 34) | (1ull << 35);
            c.tex1 = (1u << 5) | (1u << 6);
#ifdef PS2_GPU
            if (use_gpu) {
                std::memcpy(initial.data(), memory(), kMemorySize);
                gpu::write_state(initial, 1, palette);
            }
#endif
            ++g_setup_generation;
            for (unsigned fy = 0; fy < 16; ++fy) for (unsigned fx = 0; fx < 16; ++fx) {
                Vertex v{}; v.x = fx * 16; v.y = fy * 16;
                v.r = v.g = v.b = v.a = 128; v.q = mode == 1 ? 0.5f : 2.0f;
                const float sub = mode == 2 || mode == 3 ? 1.0f / 64 : 0;
                const float u = x0 + 0.5f + fx / 16.0f + sub, t = y0 + 0.5f + fy / 16.0f + sub;
                if (fixed) { v.u = static_cast<unsigned>(u * 16); v.v = static_cast<unsigned>(t * 16); }
                v.s = u * v.q / 64; v.t = t * v.q / 32;
#ifdef PS2_GPU
                if (use_gpu) gpu::draw(s, &v, 1);
                else
#endif
                    raster::draw(s, &v, 1);
            }
#ifdef PS2_GPU
            if (use_gpu) { gpu::flush(); gpu::download(actual.data()); }
#endif
            for (unsigned fy = 0; fy < 16; ++fy) for (unsigned fx = 0; fx < 16; ++fx) {
                std::uint32_t value;
                if (use_gpu) std::memcpy(&value, actual.data() + address32(0, 1, fx, fy), 4);
                else value = read_pixel(PSMCT32, 0, 1, fx, fy);
                const auto expected = test.expected[fy * 16 + fx];
                if (value != expected) {
                    std::fprintf(stderr, "%s filter pattern %u mode %u fraction %u/%u expected %08X got %08X\n",
                                 use_gpu ? "GPU" : "CPU", pattern, mode, fx, fy, expected, value);
                    return 1;
                }
                ++cases;
            }
        }
        ++pattern;
    }
#ifdef PS2_GPU
    if (use_gpu) gpu::stats();
#endif
    std::printf("%u %s bilinear samples match independent SIMD reference across UV/STQ, subfractions and wrap edges\n", cases, use_gpu ? "GPU" : "CPU");
}
