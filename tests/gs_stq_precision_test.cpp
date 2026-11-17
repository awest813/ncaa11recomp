#include "gs/gs.hpp"
#include "gs/gpu/gpu.hpp"
#include "gs/raster.hpp"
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
    unsigned cases = 0;
    for (unsigned submitted_q : {0x3F800000u, 0x3F800001u, 0x3F8000FFu, 0x3F800100u})
    for (unsigned extent : {7u, 9u, 16u})
    for (unsigned winding = 0; winding < 2; ++winding)
    for (unsigned prim : {3u, 4u, 5u, 6u})
    for (unsigned mode = 0; mode < 2; ++mode)
    for (unsigned control = 0; control < 3; ++control) {
        std::memset(memory(), 0, kMemorySize);
        raster::reset();
        // Two solid texels straddle S/Q * 16 = 1. Values just above one
        // expose lost precision during constant-STQ interpolation. Odd areas
        // and opposite windings cannot move this constant coordinate.
        for (unsigned y = 0; y < 16; ++y) for (unsigned x = 0; x < 16; ++x)
            write_pixel(PSMCT32, 256, 1, x, y, x == 0 ? 0x80302010 : 0x80605040);
        g_state = {};
        auto &s = g_state;
        const auto attrs = 16u | (control == 2 ? 256u : 0u);
        s.prim = prim | (mode ? 0u : attrs);
        s.prmode = attrs;
        s.prmodecont = mode ? 0 : 1;
        s.colclamp = 1;
        auto &c = s.ctx[0];
        c.frame = 1ull << 16;
        c.zbuf = 1ull << 32;
        c.scissor = (31ull << 16) | (31ull << 48);
        c.tex0 = 256 | (1ull << 14) | (4ull << 26) | (4ull << 30) | (1ull << 34) | (1ull << 35);
#ifdef PS2_GPU
        if (use_gpu) {
            std::vector<std::uint32_t> initial(kMemorySize / 4), palette(512);
            std::memcpy(initial.data(), memory(), kMemorySize);
            gpu::write_state(initial, 1, palette);
        }
#endif
        ++g_setup_generation;
        write(2, 0x3E0000003D800000ull); // S = 1/16, T = 2/16
        write(3, 0); // fixed-UV control selects texel zero
        const unsigned count = prim == 6 ? 2 : 3;
        for (unsigned i = 0; i < count; ++i) {
            // The first sprite Q is deliberately different; the GS uses Q2.
            const unsigned q = prim == 6 && i == 0 ? 0x3F000000 : submitted_q;
            write(1, (std::uint64_t(q) << 32) | 0x80808080u);
            const unsigned xi = winding && prim != 6 ? 2 : 1;
            const unsigned yi = winding && prim != 6 ? 1 : 2;
            const unsigned x = i == xi ? extent * 16 : 0;
            const unsigned y = prim == 6 ? (i ? extent * 16 : 0) : (i == yi ? extent * 16 : 0);
            const unsigned z = 100 + (control == 1 ? i : 0);
            write(5, x | (std::uint64_t(y) << 16) | (std::uint64_t(z) << 32));
        }
#ifdef PS2_GPU
        if (use_gpu) { gpu::flush(); gpu::download(memory()); }
#endif
        const bool rounded = prim == 6 || control != 1;
        const bool first_texel = control == 2 || submitted_q > (rounded ? 0x3F8000FFu : 0x3F800000u);
        const unsigned expected = first_texel ? 0x80302010 : 0x80605040;
        const unsigned actual = read_pixel(PSMCT32, 0, 1, 2, 2);
        if (actual != expected) {
            std::fprintf(stderr, "%s STQ Q %08x extent %u winding %u primitive %u PRMODE %u control %u: %08x expected %08x\n", use_gpu ? "GPU" : "CPU", submitted_q, extent, winding, prim, mode, control, actual, expected);
            return 1;
        }
        if (prim == 4 || prim == 5) {
            // Shared vertices must retain submitted precision for the next kick.
            for (int i = 0; i < s.count; ++i) {
                std::uint32_t q;
                std::memcpy(&q, &s.queue[i].q, 4);
                if (q != submitted_q) return 2;
            }
        }
        ++cases;
    }
    std::printf("%u %s STQ texel-boundary, PRMODE, sprite-Q and eligibility cases passed\n", cases, use_gpu ? "GPU" : "CPU");
}
