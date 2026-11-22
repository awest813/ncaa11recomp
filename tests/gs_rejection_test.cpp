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
    if (gpu::mode() == gpu::Mode::off) {
        std::puts("SKIP: no WebGPU adapter");
        return 77;
    }
    const std::vector<std::uint32_t> initial(kMemorySize / 4, 0), clut(512, 0);
    std::vector<std::uint8_t> actual(kMemorySize);
    const std::array<std::uint32_t, 4> frame_formats{PSMCT32, PSMCT24, PSMCT16, PSMCT16S};
    const std::array<std::uint32_t, 4> depth_formats{PSMZ32, PSMZ24, PSMZ16, PSMZ16S};
    unsigned cases = 0;
    for (unsigned format = 0; format < frame_formats.size(); ++format) {
        for (unsigned scenario = 0; scenario < 8; ++scenario) {
            std::memset(memory(), 0, kMemorySize);
            raster::reset();
            gpu::write_state(initial, 1, clut);
            State s{};
            s.prim = 6; s.prmodecont = 1; s.colclamp = 1;
            auto &c = s.ctx[0];
            c.frame = (1ull << 16) | (static_cast<std::uint64_t>(frame_formats[format]) << 24);
            c.zbuf = 32 | (static_cast<std::uint64_t>(depth_formats[format] & 0xF) << 24);
            c.scissor = (31ull << 16) | (31ull << 48);
            c.test = (1u << 16) | (2u << 17); // GEQUAL depth test
            const auto draw = [&](std::uint32_t z, std::uint8_t red, std::uint8_t alpha) {
                std::array<Vertex, 2> v{};
                for (auto &p : v) { p.z = z; p.r = red; p.g = 64; p.b = 96; p.a = alpha; p.q = 1; p.f = 255; }
                v[0].x = v[0].y = 2 * 16;
                v[1].x = v[1].y = 30 * 16;
                ++g_setup_generation;
                raster::draw(s, v.data(), 2);
                gpu::draw(s, v.data(), 2);
            };
            draw(100, 32, 128);
            if (scenario == 2 || scenario == 3) {
                c.test |= 1u << 14; // DATE: reject/pass the existing alpha bit
                if (scenario == 3) c.test |= 1u << 15;
            }
            if (scenario >= 4) c.test |= 1u | ((scenario - 4) << 12); // alpha NEVER, each AFAIL policy
            draw(scenario == 0 ? 50 : 150, 160, 0);
            gpu::flush();
            gpu::download(actual.data());
            if (!std::equal(actual.begin(), actual.end(), memory())) {
                const auto first = std::mismatch(actual.begin(), actual.end(), memory()).first;
                std::fprintf(stderr, "GPU/reference mismatch: frame PSM %02X, scenario %u, byte %zu\n",
                             frame_formats[format], scenario, static_cast<std::size_t>(first - actual.begin()));
                return 1;
            }
            ++cases;
        }
        // Several small sprites share a tile but cover different pixels and
        // change framebuffer masks. Compare every VRAM byte with the software
        // renderer, including pixels that skip earlier setup changes.
        std::memset(memory(), 0, kMemorySize);
        raster::reset();
        gpu::write_state(initial, 1, clut);
        State s{};
        s.prim = 6; s.prmodecont = 1; s.colclamp = 1;
        auto &c = s.ctx[0];
        c.zbuf = 32 | (static_cast<std::uint64_t>(depth_formats[format] & 0xF) << 24);
        c.scissor = (31ull << 16) | (31ull << 48);
        c.test = (1u << 16) | (2u << 17);
        unsigned ordinal = 0;
        const auto rectangle = [&](unsigned x0, unsigned y0, unsigned x1, unsigned y1, std::uint32_t mask) {
            c.frame = (1ull << 16) | (static_cast<std::uint64_t>(frame_formats[format]) << 24) | (static_cast<std::uint64_t>(mask) << 32);
            std::array<Vertex, 2> v{};
            for (auto &p : v) { p.z = 100 + ordinal; p.r = 32 + ordinal * 40; p.g = 192; p.b = 96; p.a = 128; p.q = 1; p.f = 255; }
            v[0].x = x0 * 16; v[0].y = y0 * 16;
            v[1].x = x1 * 16; v[1].y = y1 * 16;
            ++g_setup_generation;
            raster::draw(s, v.data(), 2); gpu::draw(s, v.data(), 2); ++ordinal;
        };
        rectangle(1, 1, 6, 14, 0);
        rectangle(10, 1, 15, 14, 0);
        rectangle(3, 6, 13, 10, 0x0000FF00u);
        rectangle(0, 2, 16, 4, 0x000000FFu);
        rectangle(6, 10, 9, 15, 0);
        gpu::flush(); gpu::download(actual.data());
        if (!std::equal(actual.begin(), actual.end(), memory())) {
            std::fprintf(stderr, "GPU/reference clipped setup mismatch: frame PSM %02X\n", frame_formats[format]);
            return 1;
        }
        ++cases;
    }
    // Change one target key field at a time without a host flush. The Y
    // coordinates span multiple GS pages so pitch changes move the writes.
    std::memset(memory(), 0, kMemorySize);
    raster::reset();
    gpu::write_state(initial, 1, clut);
    State s{};
    s.prim = 6; s.prmodecont = 1; s.colclamp = 1;
    auto &c = s.ctx[0];
    c.scissor = (127ull << 16) | (127ull << 48);
    c.test = (1u << 16) | (2u << 17);
    const std::array<std::uint64_t, 6> frames{
        1ull << 16, 2ull << 16, (2ull << 16) | (2ull << 24),
        10ull | (2ull << 16) | (2ull << 24),
        10ull | (2ull << 16) | (2ull << 24),
        10ull | (2ull << 16) | (2ull << 24),
    };
    const std::array<std::uint64_t, 6> depths{64, 64, 64, 64, 96, 96ull | (2ull << 24)};
    for (unsigned i = 0; i < frames.size(); ++i) {
        c.frame = frames[i];
        c.zbuf = depths[i];
        std::array<Vertex, 2> v{};
        for (auto &p : v) { p.z = 100 + i; p.r = 32 + i * 24; p.g = 64; p.b = 96; p.a = 128; p.q = 1; }
        v[0].x = 4 * 16; v[0].y = 67 * 16;
        v[1].x = 12 * 16; v[1].y = 77 * 16;
        ++g_setup_generation;
        raster::draw(s, v.data(), 2);
        gpu::draw(s, v.data(), 2);
    }
    gpu::flush();
    gpu::download(actual.data());
    if (!std::equal(actual.begin(), actual.end(), memory())) {
        std::fprintf(stderr, "GPU/reference mismatch after framebuffer or depth layout changes\n");
        return 1;
    }
    ++cases;
    std::printf("%u GPU/reference depth, alpha, clipped-setup and target-layout scenes passed\n", cases);
}
