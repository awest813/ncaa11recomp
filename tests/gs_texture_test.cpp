#include "gs/gs.hpp"
#include "gs/gpu/gpu.hpp"
#include "gs/raster.hpp"

#include <algorithm>
#include <array>
#include <cstdio>
#include <cstring>
#include <vector>

int main() {
    using namespace ps2::gs;
    init();
    if (gpu::mode() == gpu::Mode::off) { std::puts("SKIP: no WebGPU adapter"); return 77; }
    constexpr std::uint32_t tbp = 256;
    const std::array formats{PSMCT32, PSMCT24, PSMCT16, PSMCT16S, PSMT8, PSMT4, PSMT8H, PSMT4HL, PSMT4HH};
    std::vector<std::uint32_t> initial(kMemorySize / 4), palette(512);
    std::vector<std::uint8_t> actual(kMemorySize);
    unsigned cases = 0;
    const std::array<std::array<unsigned, 2>, 4> sizes{{{0, 0}, {3, 2}, {6, 5}, {10, 9}}};
    for (const auto size : sizes) for (const auto format : formats) for (unsigned wrap = 0; wrap < 4; ++wrap) for (unsigned linear = 0; linear < 2; ++linear) {
        const auto tw = size[0], th = size[1], width = 1u << tw, height = 1u << th, tbw = std::max(1u, width / 64);
        std::memset(memory(), 0, kMemorySize); raster::reset();
        for (unsigned y = 0; y < height; ++y) for (unsigned x = 0; x < width; ++x) {
            std::uint32_t value = ((x * 7 + y * 11) & 255u) | (((x * 3 + y * 13) & 255u) << 8) |
                (((x * 17 + y * 5) & 255u) << 16) | (((x + y) & 1u ? 128u : 64u) << 24);
            if (format == PSMCT16 || format == PSMCT16S) value = (x & 31u) | ((y & 31u) << 5) | (((x + y) & 31u) << 10) | (((x + y) & 1u) << 15);
            write_pixel(format, tbp, tbw, x, y, value);
        }
        State s{}; s.prim = 6 | (1u << 4) | (1u << 8); s.prmodecont = 1; s.colclamp = 1;
        s.texa = 64u | (1u << 15) | (128ull << 32);
        for (unsigned i = 0; i < palette.size(); ++i) {
            palette[i] = ((i * 19) & 255u) | (((i * 7) & 255u) << 8) | (((i * 11) & 255u) << 16) | (128u << 24);
            s.clut[i] = palette[i];
        }
        auto &c = s.ctx[0];
        c.frame = 1ull << 16; c.zbuf = 1ull << 32;
        c.scissor = (31ull << 16) | (31ull << 48);
        c.tex0 = tbp | (static_cast<std::uint64_t>(tbw) << 14) | (static_cast<std::uint64_t>(format) << 20) |
            (static_cast<std::uint64_t>(tw) << 26) | (static_cast<std::uint64_t>(th) << 30) | (1ull << 34) | (1ull << 35) | (3ull << 56);
        c.tex1 = linear ? (1u << 5) | (1u << 6) : 0;
        const auto minu = wrap == 3 ? 15u : 4u, maxu = wrap == 3 ? 16u : 20u;
        const auto minv = wrap == 3 ? 7u : 2u, maxv = wrap == 3 ? 8u : 15u;
        c.clamp = wrap | (wrap << 2) | (static_cast<std::uint64_t>(minu) << 4) | (static_cast<std::uint64_t>(maxu) << 14) |
            (static_cast<std::uint64_t>(minv) << 24) | (static_cast<std::uint64_t>(maxv) << 34);
        std::memcpy(initial.data(), memory(), kMemorySize); gpu::write_state(initial, 1, palette);
        ++g_setup_generation;
        // 100 sprites in one batch exceed the pre-decoder's 64-primitive
        // threshold. Texture coordinates cross repeat and clamp boundaries.
        for (unsigned i = 0; i < 100; ++i) {
            std::array<Vertex, 2> v{};
            for (auto &p : v) { p.r = p.g = p.b = p.a = 128; p.q = 1; p.f = 255; }
            v[0].x = (i % 10) * 3 * 16; v[0].y = (i / 10) * 3 * 16;
            v[1].x = v[0].x + 32; v[1].y = v[0].y + 32;
            v[0].u = (i == 0 ? width - 1 : i * 7 % (width + 16)) * 16;
            v[0].v = (i == 0 ? height - 1 : i * 11 % (height + 16)) * 16;
            v[1].u = v[0].u + 32; v[1].v = v[0].v + 32;
            raster::draw(s, v.data(), 2); gpu::draw(s, v.data(), 2);
        }
        gpu::flush(); gpu::download(actual.data());
        if (!std::equal(actual.begin(), actual.end(), memory())) {
            const auto first = std::mismatch(actual.begin(), actual.end(), memory()).first;
            std::fprintf(stderr, "GPU/reference texture mismatch: PSM %02X, size %ux%u, wrap %u, linear %u, byte %zu\n", format, width, height, wrap, linear, static_cast<std::size_t>(first - actual.begin()));
            return 1;
        }
        ++cases;
    }
    gpu::stats();
    std::printf("%u GPU/reference texture-format, wrapping, filtering and decode-batch scenes passed\n", cases);
}
