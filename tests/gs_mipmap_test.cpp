#include "gs/gs.hpp"
#include "gs/gpu/gpu.hpp"
#include "gs/raster.hpp"
#include <bit>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

namespace {
struct MipCase {
    std::uint64_t tex1;
    std::uint32_t q;
    std::uint64_t clamp;
    unsigned fixed, x, y;
    std::uint32_t expected;
};
#include "gs_mipmap_golden.hpp"
std::uint32_t texel(unsigned level, unsigned x, unsigned y) {
    return ((level * 29 + x * 17 + y * 7) & 255) | (((level * 11 + x * 3 + y * 31) & 255) << 8) |
        (((level * 41 + x * 13 + y * 5) & 255) << 16) | (128u << 24);
}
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
    // Hand-calculated automatic-base anchors. TH/TBW do not set MTBA spacing.
    for (unsigned context = 0; context < 2; ++context) {
        auto &c = g_state.ctx[context];
        c.tex1 = 1u << 9;
        write(6 + context, 0x3000 | (19ull << 14) | (8ull << 26) | (1ull << 30));
        const std::uint64_t expected = (0x3400ull | (2ull << 14)) |
            ((0x3500ull | (1ull << 14)) << 20) | ((0x3540ull | (1ull << 14)) << 40);
        if (c.miptbp1 != expected) return 2;
        write(0x34 + context, 0x123456789ABCDEFull);
        write(0x16 + context, 0); // TEX2 must not trigger automatic bases.
        if (c.miptbp1 != 0x123456789ABCDEFull) return 3;
        write(6 + context, (20ull << 20) | (5ull << 26));
        const std::uint64_t small = (2ull | (1ull << 14)) | ((3ull | (1ull << 14)) << 20) |
            ((4ull | (1ull << 14)) << 40);
        if ((c.miptbp1 & 0xFFFFFFFFFFFFFFFull) != small) return 4;
        c.miptbp1 = 123;
        write(6 + context, (48ull << 20) | (8ull << 26));
        if (c.miptbp1 != 123) return 5; // Z formats never trigger MTBA.
        write(6 + context, 4ull << 26);
        if (c.miptbp1 != 123) return 6; // Minimum width is 32.
        write(6 + context, 10ull << 26);
        if (c.miptbp1 != 123) return 7; // C32 maximum MTBA width is 512.
    }
    std::memset(memory(), 0, kMemorySize);
    raster::reset();
    for (unsigned level = 0; level < 7; ++level)
        for (unsigned y = 0; y < (64u >> level); ++y)
            for (unsigned x = 0; x < (64u >> level); ++x)
                write_pixel(PSMCT32, 256 * (level + 2), 1, x, y, texel(level, x, y));
    g_state = {};
    auto &s = g_state;
    s.prmodecont = s.colclamp = 1;
    auto &c = s.ctx[0];
    c.frame = 2ull << 16;
    c.zbuf = 1ull << 32;
    c.scissor = (127ull << 16) | (255ull << 48);
    c.tex0 = 512 | (1ull << 14) | (6ull << 26) | (6ull << 30) | (1ull << 34) | (1ull << 35);
    for (unsigned i = 0; i < 3; ++i) {
        c.miptbp1 |= std::uint64_t(256 * (i + 3) | (1u << 14)) << (20 * i);
        c.miptbp2 |= std::uint64_t(256 * (i + 6) | (1u << 14)) << (20 * i);
    }
#ifdef PS2_GPU
    if (use_gpu) {
        std::vector<std::uint32_t> initial(kMemorySize / 4), palette(512);
        std::memcpy(initial.data(), memory(), kMemorySize);
        gpu::write_state(initial, 1, palette);
    }
#endif
    // Repeated mixed base/mip batches exercise decode planning as well as direct
    // sampling. Each sprite has constant UV, so every strict interior pixel is
    // an independent reference anchor, not just one lucky interpolation point.
    unsigned total = 0, worst = 0;
    for (unsigned phase = 0; phase < 3; ++phase) {
        const unsigned framebuffer = phase ? 128 + (phase - 1) * 16 : 0;
        write(0x4C, framebuffer | (2ull << 16));
        for (unsigned repeat = 0; repeat < 8; ++repeat) for (const auto &test : kMipCases) {
            write(0x14, test.tex1);
            write(0x08, test.clamp);
            write(0, (phase ? 3 : 6) | 16 | (test.fixed << 8));
            const float q = std::bit_cast<float>(test.q);
            write(1, (std::uint64_t(test.q) << 32) | 0x80808080);
            write(2, std::uint64_t(std::bit_cast<std::uint32_t>(3.75f * q / 64)) |
                (std::uint64_t(std::bit_cast<std::uint32_t>(6.25f * q / 64)) << 32));
            write(3, 60 | (100ull << 16));
            const unsigned x = test.x - 2, y = test.y - 2;
            if (!phase) {
                write(5, (x * 16) | (std::uint64_t(y * 16) << 16));
                write(5, ((x + 6) * 16) | (std::uint64_t((y + 6) * 16) << 16));
            } else {
                const unsigned xs[] = {x, x + 7, x}, ys[] = {y, y, y + 7};
                for (unsigned i = 0; i < 3; ++i) {
                    const unsigned j = phase == 2 ? 2 - i : i;
                    write(5, (xs[j] * 16) | (std::uint64_t(ys[j] * 16) << 16));
                }
            }
        }
#ifdef PS2_GPU
        if (use_gpu) { gpu::flush(); gpu::download(memory()); }
#endif
        unsigned cases = 0, failures = 0;
        for (const auto &test : kMipCases) {
            bool failed = false;
            for (unsigned y = test.y - 1; y <= test.y + 1; ++y)
                for (unsigned x = test.x - 1; x <= test.x + 1; ++x) {
                    const auto actual = read_pixel(PSMCT32, framebuffer * 32, 2, x, y);
                    for (unsigned shift = 0; shift < 32; shift += 8) {
                        const unsigned a = (actual >> shift) & 255, b = (test.expected >> shift) & 255;
                        const unsigned error = a > b ? a - b : b - a;
                        if (error > worst) worst = error;
                        if (error > 2 && !failed) {
                            std::fprintf(stderr, "%s mip phase %u case %u fixed %u TEX1 %llx Q %08x at %u,%u: %08x expected %08x\n",
                                use_gpu ? "GPU" : "CPU", phase, cases, test.fixed, (unsigned long long)test.tex1,
                                test.q, x, y, actual, test.expected);
                            failed = true;
                            ++failures;
                        }
                    }
                }
            ++cases;
        }
        if (failures) { std::fprintf(stderr, "%u mip cases failed, max error %u\n", failures, worst); return 1; }
        total += cases;
    }
    write(0x4C, 2ull << 16);
    const auto sprite = [](unsigned x, unsigned y, unsigned width, unsigned height) {
        write(5, (x * 16) | (std::uint64_t(y * 16) << 16));
        write(5, ((x + width) * 16) | (std::uint64_t((y + height) * 16) << 16));
    };
    write(0x14, 1 | (6ull << 2) | (2ull << 6) | (16ull << 32)); // Constant LOD1, nearest.
    write(0x08, 0);
    write(0, 6 | 16);
    write(1, 0x3F80000080808080ull);
    write(2, std::uint64_t(std::bit_cast<std::uint32_t>(3.75f / 64)) |
        (std::uint64_t(std::bit_cast<std::uint32_t>(6.25f / 64)) << 32));
    sprite(4, 180, 6, 6);
    // Upload after a queued read of level1, without a manual GPU flush.
    write(0x50, (768ull << 32) | (1ull << 48));
    write(0x51, (1ull << 32) | (3ull << 48));
    write(0x52, 1 | (1ull << 32));
    write(0x53, 0);
    const std::uint32_t changed[4] = {0x80CCBBAA, 0, 0, 0};
    write_image(reinterpret_cast<const std::uint8_t *>(changed), 1);
    sprite(20, 180, 6, 6);
#ifdef PS2_GPU
    if (use_gpu) { gpu::flush(); gpu::download(memory()); }
#endif
    if (read_pixel(PSMCT32, 0, 2, 6, 182) != texel(1, 1, 3) ||
        read_pixel(PSMCT32, 0, 2, 22, 182) != changed[0]) return 8;

    // A preceding render writes a high tile which a subsequent mip sample
    // reads while drawing a lower tile. Region repeat deliberately addresses
    // beyond the nominal mip dimensions; it must not be bounded to the base.
    write(0, 6);
    write(1, 0x3F8000008099CCEEull);
    sprite(0, 216, 8, 16);
    write(0x34, (c.miptbp1 & ~0xFFFFFull) | (2ull << 14)); // Level1 aliases framebuffer.
    write(0x08, 3 | (3ull << 2) | (2ull << 14) | (440ull << 34));
    write(0, 6 | 16);
    sprite(36, 180, 6, 6);
#ifdef PS2_GPU
    if (use_gpu) { gpu::flush(); gpu::download(memory()); }
#endif
    if (read_pixel(PSMCT32, 0, 2, 38, 182) != 0x8099CCEE) return 9;
    std::printf("%u %s independent mip/filter anchors, 8 repeated batches, max error %u; MTBA register anchors passed\n", total, use_gpu ? "GPU" : "CPU", worst);
}
