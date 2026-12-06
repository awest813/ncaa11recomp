#include "gs/gs.hpp"
#include "gs/gpu/gpu.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <vector>

namespace {
struct Point { int x, y; };
using Triangle = std::array<Point, 3>;

// Integer half-spaces on the 12.4 GS grid, including ownership of shared edges.
bool covered(const Triangle &triangle, int x, int y, int scale) {
    const auto cross = [](Point a, Point b) { return a.x * b.y - a.y * b.x; };
    const auto delta = [](Point a, Point b) -> Point { return {a.x - b.x, a.y - b.y}; };
    const int area = cross(delta(triangle[1], triangle[0]), delta(triangle[2], triangle[0]));
    if (!area) return false;
    const int sign = area > 0 ? 1 : -1;
    for (int i = 0; i < 3; ++i) {
        const Point a = triangle[i], b = triangle[(i + 1) % 3];
        const Point edge = delta(b, a);
        const int distance = sign * cross(edge, {x * 16 - a.x * scale, y * 16 - a.y * scale});
        const bool inclusive = edge.y * sign < 0 || (edge.y == 0 && edge.x * sign > 0);
        if (distance < 0 || (distance == 0 && !inclusive)) return false;
    }
    return true;
}
}

int main() {
    using namespace ps2::gs;
    setenv("PS2_GS", "gpu", 1);
    init();
    if (gpu::mode() == gpu::Mode::off) return 77;
    const bool dense = std::getenv("PS2_TEST_DENSE_TRIANGLES") != nullptr;
    const int cell = dense ? 11 : 4;
    const unsigned size = 16 * cell;
    constexpr int offset = 64;
    const Triangle shapes[] = {
        {{{0, 0}, {16, 0}, {0, 16}}}, {{{16, 16}, {0, 16}, {16, 0}}},
        {{{0, 0}, {30, 3}, {31, 5}}}, {{{0, 0}, {27, 6}, {4, 28}}},
        {{{-24, 0}, {80, 2}, {5, 31}}}, {{{0, 0}, {8, 4}, {16, 8}}},
        {{{2, 2}, {8, 2}, {2, 8}}}, {{{1, 1}, {31, 31}, {30, 31}}},
    };
    std::vector<std::uint32_t> initial(kMemorySize / 4), palette(512), pixels;
    gpu::write_state(initial, 1, palette);
    State state{};
    state.prim = 3;
    state.prmodecont = state.colclamp = 1;
    auto &ctx = state.ctx[0];
    constexpr unsigned pitch = 8, origin_x = 183, origin_y = 131;
    ctx.frame = pitch << 16;
    ctx.zbuf = 1ull << 32;
    if (dense) ctx.zbuf |= std::uint64_t(PSMZ16S & 15u) << 24;
    ctx.xyoffset = offset | (std::uint64_t(offset) << 32);
    std::array<Triangle, 256> cases{};
    const auto narrow_scissor = [](int index) { return index >= 128 && index % 8 == 7; };
    for (int n = 0; n < 256; ++n) {
        const int x = (n % 16) * cell, y = (n / 16) * cell;
        auto &t = cases[n];
        t = shapes[n % 8];
        if (dense) {
            for (auto &point : t) {
                point.x *= 5;
                point.y *= 5;
            }
        }
        if (narrow_scissor(n)) t = {{{0, 0}, {1024, 16}, {14, 24}}};
        if (n & 8) std::swap(t[0], t[1]);
        Vertex v[3]{};
        for (int j = 0; j < 3; ++j) {
            t[j].x += x * 16 + n / 16;
            t[j].y += y * 16 + ((n / 16) * 7 % 16);
            v[j].x = offset + origin_x * 16 + t[j].x;
            v[j].y = offset + origin_y * 16 + t[j].y;
            v[j].r = v[j].a = 255;
        }
        const int right = x + (narrow_scissor(n) ? 1 : cell - 1);
        ctx.scissor = std::uint64_t(origin_x + x) | (std::uint64_t(origin_x + right) << 16) |
            (std::uint64_t(origin_y + y) << 32) | (std::uint64_t(origin_y + y + cell - 1) << 48);
        ++g_setup_generation;
        if (dense) {
            // Overlap enough triangles to exercise the small-tile pipeline and draw order.
            for (auto &vertex : v) vertex.g = 255;
            for (int copy = 0; copy < 5; ++copy) gpu::draw(state, v, 3);
            for (auto &vertex : v) vertex.g = 0;
        }
        gpu::draw(state, v, 3);
    }
    std::uint32_t width = 0, height = 0;
    if (!gpu::display({0, pitch, PSMCT32, origin_x, origin_y, size, size, false}, pixels, width, height)) return 1;
    const int scale = std::atoi(std::getenv("PS2_SCALE") ? std::getenv("PS2_SCALE") : "1");
    if (width != size * scale || height != width) return 1;
    for (int y = 0; y < int(height); ++y) {
        for (int x = 0; x < int(width); ++x) {
            const int index = (y / (cell * scale)) * 16 + x / (cell * scale);
            const bool in_scissor = !narrow_scissor(index) || (x / scale) % cell <= 1;
            const unsigned expected = in_scissor && covered(cases[index], x, y, scale) ? 0xFF0000FFu : 0xFF000000u;
            if (pixels[y * width + x] != expected) {
                std::fprintf(stderr, "%dx triangle sample %d,%d expected %08x got %08x\n",
                             scale, x, y, expected, pixels[y * width + x]);
                return 1;
            }
        }
    }
    if (dense) gpu::stats();
    std::printf("256 triangle cases passed at %dx\n", scale);
}
