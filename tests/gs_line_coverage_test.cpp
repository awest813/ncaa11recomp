#include "gs/gs.hpp"
#include "gs/gpu/gpu.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <vector>

int main() {
    using namespace ps2::gs;
    setenv("PS2_GS", "gpu", 1);
    init();
    if (gpu::mode() == gpu::Mode::off) return 77;

    constexpr int size = 10, offset = 64;
    constexpr std::uint32_t background = 0xFF000000u, color = 0xFF704020u;
    const char *requested = std::getenv("PS2_SCALE");
    const int scale = requested ? std::atoi(requested) : 1;
    struct Line { int x0, y0, x1, y1, clip_x, clip_y; };
    const Line lines[] = {
        {16, 32, 112, 32, 0, 0},
        {64, 16, 64, 112, 0, 0},
        {18, 35, 114, 79, 0, 0},
        {114, 79, 18, 35, 0, 0},
        {35, 18, 79, 114, 0, 0},
        {-18, 20, 110, 100, 2, 3},
        {17, 18, 17, 18, 0, 0},
        {17, 18, 29, 18, 0, 0},
    };
    const std::vector<std::uint32_t> vram(kMemorySize / 4), palette(512);
    for (const auto &line : lines) {
        gpu::write_state(vram, 1, palette);
        State state{};
        state.prim = state.prmodecont = state.colclamp = 1;
        auto &ctx = state.ctx[0];
        ctx.frame = 1u << 16;
        ctx.zbuf = 1ull << 32;
        ctx.xyoffset = offset | (std::uint64_t(offset) << 32);
        ctx.scissor = std::uint64_t(line.clip_x) | (9ull << 16) |
            (std::uint64_t(line.clip_y) << 32) | (9ull << 48);
        Vertex vertices[2]{};
        vertices[0].x = offset + line.x0;
        vertices[0].y = offset + line.y0;
        vertices[1].x = offset + line.x1;
        vertices[1].y = offset + line.y1;
        vertices[1].r = 0x20;
        vertices[1].g = 0x40;
        vertices[1].b = 0x70;
        vertices[1].a = 0xFF;
        ++g_setup_generation;
        gpu::draw(state, vertices, 2);

        std::vector<std::uint32_t> pixels;
        std::uint32_t width = 0, height = 0;
        if (!gpu::display({0, 1, PSMCT32, 0, 0, size, size, false}, pixels, width, height) ||
            width != size * scale || height != width) return 1;
        std::vector<std::uint32_t> expected(pixels.size(), background);
        const int dx = line.x1 - line.x0, dy = line.y1 - line.y0;
        const int steps = std::max(std::abs(dx), std::abs(dy)) * scale / 16;
        for (int step = 0; step < std::max(1, steps); ++step) {
            // Enumerate emitted samples with an exact rational DDA,
            // independently of the shader's per-pixel step search.
            const int length = std::max(1, steps);
            const auto project = [&](int start, int delta) {
                return static_cast<int>(std::nearbyint(double(scale * (start * length + delta * step)) /
                                                      (16 * length)));
            };
            const int x = project(line.x0, dx), y = project(line.y0, dy);
            if (x >= line.clip_x * scale && y >= line.clip_y * scale && x < width && y < height)
                expected[y * width + x] = color;
        }
        auto mismatch = std::mismatch(expected.begin(), expected.end(), pixels.begin(),
            [](std::uint32_t a, std::uint32_t b) { return (a == background) == (b == background); });
        if (mismatch.first == expected.end())
            mismatch = std::mismatch(expected.begin(), expected.end(), pixels.begin());
        if (mismatch.first != expected.end()) {
            const auto index = mismatch.first - expected.begin();
            std::fprintf(stderr, "%dx line (%d,%d)-(%d,%d) sample %td,%td expected %08X got %08X\n",
                scale, line.x0, line.y0, line.x1, line.y1, index % width, index / width,
                *mismatch.first, *mismatch.second);
            return 1;
        }
    }
    std::printf("%dx GS line coverage matches the reference DDA\n", scale);
}
