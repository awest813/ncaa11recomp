#include "gs/gs.hpp"
#include "gs/gpu/gpu.hpp"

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
    constexpr unsigned tbp = 256;
    constexpr unsigned palettes[] = {512, 544};
    std::vector<std::uint32_t> vram(kMemorySize / 4);
    const std::vector<std::uint32_t> empty_clut(512);
    unsigned cases = 0;
    for (const auto texture : {PSMT4, PSMT4HL, PSMT4HH})
    for (const auto palette : {PSMCT16, PSMCT16S, PSMCT32})
    for (const bool linear_storage : {false, true})
    for (const bool bilinear : {false, true}) {
        const bool packed = palette != PSMCT32;
        std::memset(memory(), 0, kMemorySize);
        for (unsigned i = 0; i < 16; ++i) {
            write_pixel(texture, tbp, 1, i, 0, i);
            const unsigned x = linear_storage ? 16 + i : i % 8;
            const unsigned y = linear_storage ? 3 : i / 8;
            write_pixel(palette, palettes[0], 1, x, y, packed ? (i | 0x0400u) : 0x80404000u | i);
            write_pixel(palette, palettes[1], 1, x, y, packed ? (i | 0x8020u) : 0x90802000u | i);
        }
#ifdef PS2_GPU
        if (use_gpu) {
            std::memcpy(vram.data(), memory(), kMemorySize);
            gpu::write_state(vram, 1, empty_clut);
        }
#endif
        write(0x1A, 1);
        write(0x00, (1u << 4) | (1u << 8));   // Textured points, fixed UV.
        write(0x4C, 1ull << 16);
        write(0x4E, 1ull << 32);
        write(0x46, 1);
        write(0x40, (15ull << 16) | (7ull << 48));
        write(0x1C, 1u | (1u << 6) | (3u << 12));  // TEXCLUT CBW, COU, COV
        write(0x3B, 0x41 | (0xA4ull << 32));
        write(0x14, bilinear ? (1u << 5) | (1u << 6) : 0);
        const auto tex0 = [&](unsigned base, unsigned bank, bool load) {
            return tbp | (1ull << 14) | (std::uint64_t(texture) << 20) | (4ull << 26) |
                (1ull << 34) | (1ull << 35) | (std::uint64_t(base) << 37) |
                (std::uint64_t(palette) << 51) | (std::uint64_t(linear_storage) << 55) |
                (std::uint64_t(bank) << 56) | (std::uint64_t(load) << 61);
        };
        write(0x06, tex0(palettes[0], 1, true));
        write(0x06, tex0(palettes[1], 17, true));
        const unsigned texel_center = bilinear ? 8 : 0;
        for (unsigned y = 0; y < 8; ++y) {
            // Switch banks without reloading inside a decode-sized batch.
            write(0x06, tex0(palettes[0], y >= 4 ? 17 : 1, false));
            for (unsigned x = 0; x < 16; ++x) {
                write(0x03, ((x << 4) + texel_center) | (texel_center << 16));
                write(0x05, (y << 20) | (x << 4));
            }
        }
#ifdef PS2_GPU
        if (use_gpu) {
            gpu::flush();
            gpu::download(memory());
        }
#endif
        for (unsigned y = 0; y < 8; ++y)
        for (unsigned x = 0; x < 16; ++x) {
            const auto expected = packed ? ((y >= 4 ? 0xA4000800u : 0x41080000u) | (x << 3)) : (0x90802000u | x);
            const auto value = read_pixel(PSMCT32, 0, 1, x, y);
            if (value != expected) {
                std::fprintf(stderr, "%s texture %02X palette %02X CSM %d bank %u index %u: expected %08X, got %08X\n",
                    use_gpu ? "GPU" : "CPU", texture, palette, linear_storage, y >= 4 ? 17u : 1u, x, expected, value);
                return 1;
            }
            ++cases;
        }
    }
    constexpr std::uint8_t indices[] = {0, 1, 15, 16, 31, 32, 64, 127, 208, 223, 224, 225, 239, 240, 241, 255};
    constexpr unsigned palette_a = 512, palette_b = 544, palette_c = 576;
    for (const auto texture : {PSMT8, PSMT8H})
    for (const unsigned bank : {2u, 15u})
    for (const bool bilinear : {false, true}) {
        std::memset(memory(), 0, kMemorySize);
        for (unsigned x = 0; x < 16; ++x) write_pixel(texture, tbp, 1, x, 0, indices[x]);
        for (unsigned i = 0; i < 256; ++i) {
            const unsigned swizzled = (i & ~24u) | ((i & 8u) << 1) | ((i & 16u) >> 1);
            const unsigned x = swizzled % 16, y = swizzled / 16;
            write_pixel(PSMCT32, palette_a, 1, x, y, 0x80100000u | i);
            write_pixel(PSMCT32, palette_b, 1, x, y, 0x80200000u | i);
            write_pixel(PSMCT32, palette_c, 1, x, y, 0x80300000u | i);
        }
#ifdef PS2_GPU
        if (use_gpu) {
            std::memcpy(vram.data(), memory(), kMemorySize);
            gpu::write_state(vram, 1, empty_clut);
        }
#endif
        write(0x1A, 1);
        write(0x00, (1u << 4) | (1u << 8));
        write(0x4C, 1ull << 16);
        write(0x4E, 1ull << 32);
        write(0x46, 1);
        write(0x40, (15ull << 16) | (11ull << 48));
        write(0x14, bilinear ? (1u << 5) | (1u << 6) : 0);
        const auto tex0 = [&](std::uint32_t format, unsigned cbp, unsigned csa, unsigned cld) {
            return tbp | (1ull << 14) | (std::uint64_t(format) << 20) | (4ull << 26) |
                (1ull << 34) | (1ull << 35) | (std::uint64_t(cbp) << 37) |
                (std::uint64_t(csa) << 56) | (std::uint64_t(cld) << 61);
        };
        write(0x06, tex0(texture, palette_a, 0, 2));
        write(0x06, tex0(texture, palette_b, bank, 1));
        write(0x06, tex0(PSMCT32, palette_c, 0, 2)); // CLD on direct color is ignored.
        const unsigned texel_center = bilinear ? 8 : 0;
        for (unsigned y = 0; y < 12; ++y) {
            if (y == 0) write(0x06, tex0(texture, palette_b, bank, 0));
            if (y == 4) write(0x06, tex0(texture, palette_b, 0, 0));
            if (y == 8) write(0x06, tex0(texture, palette_c, 0, 4));
            for (unsigned x = 0; x < 16; ++x) {
                write(0x03, ((x << 4) + texel_center) | (texel_center << 16));
                write(0x05, (y << 20) | (x << 4));
            }
        }
#ifdef PS2_GPU
        if (use_gpu) {
            gpu::flush();
            gpu::download(memory());
        }
#endif
        for (unsigned y = 0; y < 12; ++y)
        for (unsigned x = 0; x < 16; ++x) {
            const unsigned entry = indices[x];
            unsigned group = (entry / 16) + bank;
            if (group > 15) group = 15;
            const auto expected = y < 4 ? 0x80200000u | (group * 16 + entry % 16)
                : y < 8 ? (entry < bank * 16 ? 0x80100000u : 0x80200000u) | entry
                : 0x80300000u | entry;
            const auto value = read_pixel(PSMCT32, 0, 1, x, y);
            if (value != expected) {
                std::fprintf(stderr, "%s indexed texture %02X, bank %u, linear %d at %u,%u: expected %08X, got %08X\n",
                    use_gpu ? "GPU" : "CPU", texture, bank, bilinear, x, y, expected, value);
                return 1;
            }
            ++cases;
        }
    }
#ifdef PS2_GPU
    if (use_gpu) {
        constexpr unsigned wrap_palette = 640, bank_palette = 800, tail_palette = 832;
        std::memset(memory(), 0, kMemorySize);
        std::vector<std::uint32_t> initial_clut(512);
        for (unsigned i = 0; i < initial_clut.size(); ++i) initial_clut[i] = 0x77770000u | i;
        auto expected = initial_clut;
        for (unsigned i = 0; i < 256; ++i) {
            const auto color = 0x88550000u | i;
            write_pixel(PSMCT32, wrap_palette, 5, 16 + i, 3, color);
            expected[(31 * 16 + i) & 511u] = color;
        }
        for (unsigned i = 0; i < 16; ++i) {
            const auto color = 0x3400u | i;
            write_pixel(PSMCT16, bank_palette, 1, i % 8, i / 8, color);
            expected[30 * 16 + i] = color;
        }
        for (unsigned i = 240; i < 256; ++i) {
            const unsigned swizzled = (i & ~24u) | ((i & 8u) << 1) | ((i & 16u) >> 1);
            const auto color = 0x99660000u | i;
            write_pixel(PSMCT32, tail_palette, 1, swizzled % 16, swizzled / 16, color);
            expected[i] = color;
        }
        std::memcpy(vram.data(), memory(), kMemorySize);
        gpu::write_state(vram, 1, initial_clut);
        const auto tex0 = [](unsigned psm, unsigned base, unsigned cpsm, unsigned csm, unsigned csa) {
            return (std::uint64_t(psm) << 20) | (std::uint64_t(base) << 37) |
                (std::uint64_t(cpsm) << 51) | (std::uint64_t(csm) << 55) | (std::uint64_t(csa) << 56);
        };
        gpu::load_clut(tex0(PSMT8, wrap_palette, PSMCT32, 1, 31), 5u | (1u << 6) | (3u << 12));
        gpu::load_clut(tex0(PSMT4, bank_palette, PSMCT16, 0, 30), 0);
        gpu::load_clut(tex0(PSMT8, tail_palette, PSMCT32, 0, 15), 0);
        std::uint32_t scale;
        std::vector<std::uint32_t> actual;
        gpu::read_state(vram, scale, actual);
        if (actual != expected) {
            std::fprintf(stderr, "GPU chained CLUT load changed wrapped, banked or untouched entries\n");
            return 1;
        }
        cases += static_cast<unsigned>(expected.size());

        // Put a CSM1 palette at the last VRAM block. The eight-bit load
        // wraps through address zero. Four-bit loads use the low four CSA
        // bits, and neither path may overwrite the upper 256 entries.
        constexpr unsigned last_block = 0x3FFF;
        for (unsigned i = 0; i < 256; ++i)
            write_pixel(PSMCT32, last_block, 1, i % 16, i / 16, 0xABCD0000u | i);
        std::memcpy(vram.data(), memory(), kMemorySize);
        gpu::write_state(vram, 1, initial_clut);
        expected = initial_clut;
        for (unsigned bank = 0; bank < 16; ++bank) {
            gpu::load_clut(tex0(PSMT8, last_block, PSMCT32, 0, bank), 0);
            for (unsigned i = bank * 16; i < 256; ++i) {
                const unsigned j = (i & ~24u) | ((i & 8u) << 1) | ((i & 16u) >> 1);
                expected[i] = 0xABCD0000u | j;
            }
            gpu::load_clut(tex0(PSMT4, last_block, PSMCT32, 0, bank + 16), 0);
            for (unsigned i = 0; i < 16; ++i)
                expected[bank * 16 + i] = 0xABCD0000u | ((i / 8) * 16 + i % 8);
            gpu::read_state(vram, scale, actual);
            if (actual != expected) {
                std::fprintf(stderr, "GPU CSM1 wrap or lane mismatch at bank %u\n", bank);
                return 1;
            }
            cases += static_cast<unsigned>(expected.size());
        }
    }
#endif
    std::printf("%u %s CLUT bank and format samples passed\n", cases, use_gpu ? "GPU" : "CPU");
}
