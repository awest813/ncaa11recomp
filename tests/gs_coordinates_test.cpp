#include "gs/gs.hpp"
#include "gs/gpu/gpu.hpp"
#include "gs/raster.hpp"
#include <bit>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace {
struct CoordinateCase {
    unsigned u, v, nearest[4], linear[4];
    int nearest_u, nearest_v, base_u, base_v;
    unsigned fraction_u, fraction_v;
};
#include "gs_coordinates_golden.hpp"
unsigned texel(unsigned x, unsigned y) {
    return ((x * 31 + y * 19) & 255) | (((x * 7 + y * 37) & 255) << 8) |
           (((x * 59 + y * 3) & 255) << 16) | (((128 + x * 13 + y * 5) & 255) << 24);
}
}

int main(int argc, char **argv) {
    using namespace ps2::gs;
    const bool use_gpu = argc == 2 && std::strcmp(argv[1], "--gpu") == 0;
    setenv("PS2_GS", use_gpu ? "gpu" : "cpu", 1); init();
#ifdef PS2_GPU
    if (use_gpu && gpu::mode() == gpu::Mode::off) return 77;
#else
    if (use_gpu) return 77;
#endif
    std::vector<std::uint32_t> initial(kMemorySize / 4), palette(512);
    std::vector<unsigned char> actual(kMemorySize);
    unsigned cases = 0;
    // Ordinary, extreme and repeated extreme batches all exercise the same
    // coordinate conversion with both pre-decoded and direct sampling.
    for (unsigned wrap = 0; wrap < 4; ++wrap) for (unsigned linear = 0; linear < 2; ++linear)
    for (float q : {0.5f, 2.0f}) for (unsigned batch = 0; batch < 10; ++batch) {
        std::memset(memory(), 0, kMemorySize); raster::reset();
        for (unsigned y = 0; y < 8; ++y) for (unsigned x = 0; x < 8; ++x) write_pixel(PSMCT32, 256, 1, x, y, texel(x, y));
        State s{}; s.prim = 1u << 4; s.prmodecont = s.colclamp = 1;
        auto &c = s.ctx[0]; c.frame = 1ull << 16; c.zbuf = 1ull << 32;
        c.scissor = (63ull << 16) | (31ull << 48);
        c.tex0 = 256 | (1ull << 14) | (3ull << 26) | (3ull << 30) | (1ull << 34) | (1ull << 35);
        c.tex1 = linear ? (1u << 5) | (1u << 6) : 0;
        c.clamp = wrap | (wrap << 2) | (static_cast<std::uint64_t>(wrap == 3 ? 3 : 2) << 4) |
            (static_cast<std::uint64_t>(wrap == 3 ? 4 : 5) << 14) | (static_cast<std::uint64_t>(wrap == 3 ? 3 : 2) << 24) |
            (static_cast<std::uint64_t>(wrap == 3 ? 4 : 5) << 34);
#ifdef PS2_GPU
        if (use_gpu) { std::memcpy(initial.data(), memory(), kMemorySize); gpu::write_state(initial, 1, palette); }
#endif
        ++g_setup_generation;
        std::vector<const CoordinateCase *> selected;
        for (const auto &test : kCoordinateCases) {
            const float u = std::bit_cast<float>(test.u), v = std::bit_cast<float>(test.v);
            const bool ordinary = u >= -16.01f && u <= 16.01f && v >= -16.01f && v <= 16.01f;
            if (batch < 2) {
                if (ordinary != (batch == 0)) continue;
                selected.push_back(&test);
            } else if ((batch == 2 && u == 65536) || (batch == 3 && u == -65536) ||
                       (batch == 4 && u == 32768) || (batch == 5 && u == -32768) ||
                       (batch == 6 && u == -32767.5f) || (batch == 7 && u == 32767.5f) ||
                       (batch == 8 && u == 1024) || (batch == 9 && u == -1024)) {
                selected.assign(128, &test); break;
            }
        }
        if (selected.empty()) return 1;
        for (unsigned i = 0; i < selected.size(); ++i) {
            Vertex v{}; v.x = (i % 64) * 16; v.y = (i / 64) * 16;
            v.r = v.g = v.b = v.a = 128; v.q = q;
            v.s = std::bit_cast<float>(selected[i]->u) * q / 8;
            v.t = std::bit_cast<float>(selected[i]->v) * q / 8;
#ifdef PS2_GPU
            if (use_gpu) gpu::draw(s, &v, 1);
            else
#endif
                raster::draw(s, &v, 1);
        }
#ifdef PS2_GPU
        if (use_gpu) { gpu::flush(); gpu::download(actual.data()); }
#endif
        for (unsigned i = 0; i < selected.size(); ++i) {
            unsigned value;
            if (use_gpu) std::memcpy(&value, actual.data() + address32(0, 1, i % 64, i / 64), 4);
            else value = read_pixel(PSMCT32, 0, 1, i % 64, i / 64);
            const auto &test = *selected[i];
            const auto expected = linear ? test.linear[wrap] : test.nearest[wrap];
            if (value != expected) {
                std::fprintf(stderr, "%s coord wrap %u linear %u batch %u bits %08X/%08X expected %08X got %08X\n",
                    use_gpu ? "GPU" : "CPU", wrap, linear, batch, test.u, test.v, expected, value); return 1;
            }
            ++cases;
        }
    }
    // Overflow can select the opposite clamped border from the float footprint.
    // A write followed by a texture read of that pixel must flush the first
    // batch, rather than sampling a stale feedback snapshot.
    for (unsigned mode = 0; mode < 2; ++mode) {
        const unsigned source_x = mode ? 7 : 0;
        constexpr unsigned red = 0x804020F0;
        std::memset(memory(), 0, kMemorySize); raster::reset();
        write_pixel(PSMCT32, 0, 1, source_x, 0, 0x80E08010);
#ifdef PS2_GPU
        if (use_gpu) { std::memcpy(initial.data(), memory(), kMemorySize); gpu::write_state(initial, 1, palette); }
#endif
        State s{}; s.prmodecont = s.colclamp = 1;
        auto &c = s.ctx[0]; c.frame = 1ull << 16; c.zbuf = 1ull << 32;
        c.scissor = (15ull << 16) | (15ull << 48);
        Vertex v{}; v.x = source_x * 16;
        v.r = static_cast<std::uint8_t>(red); v.g = static_cast<std::uint8_t>(red >> 8);
        v.b = static_cast<std::uint8_t>(red >> 16); v.a = static_cast<std::uint8_t>(red >> 24); v.q = 1;
        const auto draw = [&] {
            ++g_setup_generation;
#ifdef PS2_GPU
            if (use_gpu) gpu::draw(s, &v, 1);
            else
#endif
                raster::draw(s, &v, 1);
        };
        draw();
        s.prim = 1u << 4;
        c.tex0 = (1ull << 14) | (3ull << 26) | (3ull << 30) | (1ull << 34) | (1ull << 35);
        c.clamp = 1 | (1u << 2); c.tex1 = mode ? (1u << 5) | (1u << 6) : 0;
        v.x = 4 * 16; v.s = (mode ? -32768.0f : 65536.0f) / 8; v.t = mode ? 0.5f / 8 : 0;
        draw();
#ifdef PS2_GPU
        if (use_gpu) { gpu::flush(); gpu::download(actual.data()); }
#endif
        unsigned value;
        if (use_gpu) std::memcpy(&value, actual.data() + address32(0, 1, 4, 0), 4);
        else value = read_pixel(PSMCT32, 0, 1, 4, 0);
        if (value != red) {
            std::fprintf(stderr, "%s signed-coordinate feedback mode %u expected %08X got %08X\n", use_gpu ? "GPU" : "CPU", mode, red, value);
            return 1;
        }
        ++cases;
    }
#ifdef PS2_GPU
    if (use_gpu) gpu::stats();
#endif
    std::printf("%u %s signed 16.16 coordinate, wrap/clamp and filter samples match independent SIMD reference\n", cases, use_gpu ? "GPU" : "CPU");
}
