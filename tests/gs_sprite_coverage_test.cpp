#include "gs/gs.hpp"
#include "gs/gpu/gpu.hpp"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

int main() {
    using namespace ps2::gs;
    setenv("PS2_GS", "gpu", 1);
    init();
    if (gpu::mode() == gpu::Mode::off) return 77;

    constexpr int size = 10, offset = 64;
    constexpr std::uint32_t fill = 0xFF704020;
    constexpr unsigned texture_base = 256;
    const auto texel = [](unsigned x, unsigned y) { return 0xFF004000u | (y * 16u << 16u) | (x * 16u); };
    struct Rectangle { int x0, y0, x1, y1, scissor_x, scissor_y; bool textured; unsigned origin = 0; };
    const Rectangle rectangles[] = {
        {20, 36, 68, 84, 0, 0, false},
        {68, 84, 20, 36, 0, 0, false},
        {20, 20, 28, 28, 0, 0, false},
        {-4, 28, 60, 68, 0, 2, false},
        {20, 36, 68, 84, 0, 0, true},
        // Reach the maximum GS coordinate. The sprite fills the tile, so
        // only the scissor can reject samples left of or above the corner.
        {0, 0, 160, 160, 9, 9, false, 2048 - size},
        {0, 0, 160, 160, 7, 2, false, 2048 - size},
    };
    std::vector<std::uint32_t> vram(kMemorySize / 4), palette(512), pixels;
    unsigned checked = 0;
    for (const auto &rect : rectangles) {
        std::memset(memory(), 0, kMemorySize);
        if (rect.textured)
            for (unsigned y = 0; y < 8; ++y)
                for (unsigned x = 0; x < 8; ++x)
                    write_pixel(PSMCT32, texture_base, 1, x, y, texel(x, y));
        std::memcpy(vram.data(), memory(), kMemorySize);
        gpu::write_state(vram, 1, palette);

        State state{};
        state.prim = 6 | (rect.textured ? (1u << 4) | (1u << 8) : 0);
        state.prmodecont = state.colclamp = 1;
        auto &ctx = state.ctx[0];
        ctx.frame = 1u << 16;
        ctx.zbuf = 1ull << 32;
        ctx.xyoffset = offset | (std::uint64_t(offset) << 32);
        const std::uint64_t base = rect.origin, end = base + size - 1;
        ctx.scissor = (base + rect.scissor_x) | (end << 16) |
            ((base + rect.scissor_y) << 32) | (end << 48);
        ctx.tex0 = texture_base | (1ull << 14) | (3ull << 26) | (3ull << 30) | (1ull << 34) | (1ull << 35);
        Vertex vertices[2]{};
        const int start = offset + static_cast<int>(rect.origin) * 16;
        vertices[0].x = start + rect.x0;
        vertices[0].y = start + rect.y0;
        vertices[1].x = start + rect.x1;
        vertices[1].y = start + rect.y1;
        vertices[0].u = vertices[0].v = 16;
        vertices[1].u = vertices[1].v = 64;
        vertices[1].r = 0x20;
        vertices[1].g = 0x40;
        vertices[1].b = 0x70;
        vertices[1].a = 0xFF;
        ++g_setup_generation;
        gpu::draw(state, vertices, 2);

        std::uint32_t width = 0, height = 0;
        if (!gpu::display({0, 1, PSMCT32, rect.origin, rect.origin, size, size, false}, pixels, width, height)) return 1;
        const int scale = width / size;
        const char *requested = std::getenv("PS2_SCALE");
        if (scale != (requested ? std::atoi(requested) : 1) || height != width || width != size * scale) return 2;
        for (int y = 0; y < size * scale; ++y)
        for (int x = 0; x < size * scale; ++x) {
            // Compare the sample center with half-open bounds in 12.4 units,
            // multiplied by scale to avoid any float arithmetic.
            const auto covered = [scale](int sample, int a, int b, int scissor) {
                return sample / scale >= scissor &&
                    sample * 16 >= scale * std::min(a, b) && sample * 16 < scale * std::max(a, b);
            };
            std::uint32_t expected = 0xFF000000u;
            if (covered(x, rect.x0, rect.x1, rect.scissor_x) && covered(y, rect.y0, rect.y1, rect.scissor_y)) {
                const auto point_index = [scale](int sample, int start) {
                    const int anchor = sample / scale;
                    const int coordinate = anchor * 16 >= start ? anchor * scale : sample;
                    return (coordinate * 16 + (16 - start) * scale) / (16 * scale);
                };
                expected = rect.textured ? texel(point_index(x, rect.x0), point_index(y, rect.y0)) : fill;
            }
            const auto actual = pixels[y * width + x];
            if (actual != expected) {
                std::fprintf(stderr, "%dx sprite (%d,%d)-(%d,%d) sample %d,%d expected %08X got %08X\n",
                    scale, rect.x0, rect.y0, rect.x1, rect.y1, x, y, expected, actual);
                return 1;
            }
            ++checked;
        }
    }
    std::printf("%u GS sprite coverage and point phase samples passed\n", checked);
}
