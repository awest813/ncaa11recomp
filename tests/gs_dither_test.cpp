#include "gs/gs.hpp"
#include "gs/gpu/gpu.hpp"

#include <algorithm>
#include <array>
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

    constexpr std::array offsets{-4, 2, -2, 0, 3, -1, 1, -3, 1, -2, 3, -4, 0, -3, -1, 2};
    const auto matrix = [&](unsigned rotate) {
        std::uint64_t packed = 0;
        for (unsigned i = 0; i < offsets.size(); ++i) {
            // Bit 3 of each register slot is reserved.
            const unsigned code = 8u | (static_cast<unsigned>(offsets[(i + rotate) % offsets.size()]) & 7u);
            packed |= std::uint64_t(code) << (i * 4);
        }
        return packed;
    };
    std::vector<std::uint32_t> initial(kMemorySize / 4), palette(512);
    unsigned checked = 0;
    for (const auto format : {PSMCT32, PSMCT24, PSMCT16, PSMCT16S})
    for (bool enabled : {false, true})
    for (bool clamp : {false, true})
    for (bool blend : {false, true}) {
        std::memset(memory(), 0, kMemorySize);
#ifdef PS2_GPU
        if (use_gpu) gpu::write_state(initial, 1, palette);
#endif
        write(0x1A, 1);  // PRMODECONT
        write(0x4C, (std::uint64_t(format) << 24) | (1u << 16));
        write(0x4E, 1ull << 32);  // Mask depth writes.
        write(0x40, (7ull << 16) | (7ull << 48));
        write(0x42, (64ull << 32) | 0xA8u); // (source - 0) * 0.5 + 0
        write(0x45, enabled);
        write(0x46, clamp);
        write(0x00, blend ? 0x40 : 0);  // Points
        write(0x01, 0x80FF0801);
        for (unsigned y = 0; y < 8; ++y) {
            if (y == 0) write(0x44, matrix(0));
            if (y == 4) write(0x44, matrix(5));  // Update DIMX between queued draws.
            for (unsigned x = 0; x < 8; ++x) write(0x05, (y << 20) | (x << 4));
        }
#ifdef PS2_GPU
        if (use_gpu) {
            gpu::flush();
            gpu::download(memory());
        }
#endif
        const bool packed = format == PSMCT16 || format == PSMCT16S;
        for (unsigned y = 0; y < 8; ++y)
        for (unsigned x = 0; x < 8; ++x) {
            const unsigned slot = (y % 4) * 4 + x % 4 + (y >= 4 ? 5 : 0);
            const int offset = enabled && packed ? offsets[slot % offsets.size()] : 0;
            const auto channel = [=](int c) -> std::uint32_t {
                const int adjusted = (blend ? c / 2 : c) + offset;
                return clamp ? std::clamp(adjusted, 0, 255) : (adjusted & 255);
            };
            const auto r = channel(1), g = channel(8), b = channel(255);
            const std::uint32_t expected = packed ? 0x8000u | (r >> 3) | ((g >> 3) << 5) | ((b >> 3) << 10)
                : (format == PSMCT32 ? 0x80000000u : 0u) | r | (g << 8) | (b << 16);
            const auto actual = read_pixel(format, 0, 1, x, y);
            if (actual != expected) {
                std::fprintf(stderr, "%s format %02X DTHE %d clamp %d blend %d at %u,%u: expected %08X, got %08X\n",
                    use_gpu ? "GPU" : "CPU", format, enabled, clamp, blend, x, y, expected, actual);
                return 1;
            }
            ++checked;
        }
    }
    std::printf("%u %s GS dithering samples passed\n", checked, use_gpu ? "GPU" : "CPU");
}
