#include "gs/gs.hpp"
#include "gs/gpu/gpu.hpp"
#include "gs/raster.hpp"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace {
struct FogCase { std::uint32_t source, color, expected[256], fractional[256]; };
#include "gs_fog_golden.hpp"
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
    for (const auto &test : kFogCases) {
        for (unsigned textured = 0; textured < 2; ++textured) for (unsigned gradient = 0; gradient < 4; ++gradient) {
            const bool modulate = gradient == 3;
            if (modulate && !textured) continue;
            const bool triangle = gradient >= 2;
            std::memset(memory(), 0, kMemorySize); raster::reset();
            State s{}; s.prim = (triangle ? 3 : gradient) | (1u << 5) | (textured ? (1u << 4) | (1u << 8) : 0); s.prmodecont = s.colclamp = 1;
            s.fogcol = test.color;
            const unsigned stride = gradient ? 4 : 1;
            auto &c = s.ctx[0]; c.frame = static_cast<std::uint64_t>(stride) << 16; c.zbuf = 1ull << 32;
            if (modulate) c.zbuf |= std::uint64_t(PSMZ16S & 15u) << 24;
            c.scissor = gradient ? 255ull << 16 : (15ull << 16) | (15ull << 48);
            if (textured) {
                write_pixel(PSMCT32, 256, 1, 0, 0, test.source);
                c.tex0 = 256 | (1ull << 14) | (1ull << 34) | (modulate ? 0 : (1ull << 35));
            }
#ifdef PS2_GPU
            if (use_gpu) {
                std::memcpy(initial.data(), memory(), kMemorySize);
                gpu::write_state(initial, 1, palette);
            }
#endif
            ++g_setup_generation;
            for (unsigned f = 0; f < 256; ++f) {
                Vertex vertices[3] = {};
                auto &v = vertices[0]; v.x = (f & 15) * 16; v.y = (f >> 4) * 16;
                v.r = test.source; v.g = test.source >> 8; v.b = test.source >> 16; v.a = test.source >> 24;
                if (modulate) {
                    // Neutral 128/128 modulation gives the DECAL reference
                    // colors while exercising the fog MODULATE pipeline.
                    v.r = v.g = v.b = v.a = 128;
                } else if (textured) {
                    v.r ^= 0x55; v.g ^= 0x55; v.b ^= 0x55; v.a ^= 0x55;
                }
                v.f = f;
                if (gradient) {
                    v.x = v.y = v.f = 0;
                    vertices[1] = v; vertices[1].x = 256 * 16; vertices[1].f = 255;
                    vertices[2] = v; vertices[2].y = 16 * 16;
                }
#ifdef PS2_GPU
                if (use_gpu) gpu::draw(s, vertices, triangle ? 3 : gradient ? 2 : 1);
                else
#endif
                    raster::draw(s, vertices, triangle ? 3 : gradient ? 2 : 1);
                if (gradient) break;
            }
#ifdef PS2_GPU
            if (use_gpu) { gpu::flush(); gpu::download(actual.data()); }
#endif
            for (unsigned f = 0; f < 256; ++f) {
                std::uint32_t value;
                const auto x = gradient ? f : f & 15, y = gradient ? 0 : f >> 4;
                if (use_gpu) std::memcpy(&value, actual.data() + address32(0, stride, x, y), 4);
                else value = read_pixel(PSMCT32, 0, stride, x, y);
                const auto expected = gradient ? test.fractional[f] : test.expected[f];
                if (value != expected) {
                    std::fprintf(stderr, "%s fog pattern %u textured %u gradient %u factor %u expected %08X got %08X\n", use_gpu ? "GPU" : "CPU", pattern, textured, gradient, f, expected, value);
                    return 1;
                }
                ++cases;
            }
        }
        ++pattern;
    }
    std::printf("%u %s fog samples match independent SIMD RGB/alpha reference\n", cases, use_gpu ? "GPU" : "CPU");
}
