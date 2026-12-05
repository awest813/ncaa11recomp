#include "gs/gs.hpp"
#include "gs/gpu/gpu.hpp"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <span>
#include <string_view>
#include <unistd.h>
#include <vector>

static std::string write_fixture(std::span<const std::uint32_t> pixels, std::string_view header = {}) {
    auto path = (std::filesystem::temp_directory_path() / "gs-hd-match-XXXXXX").string();
    const int fd = mkstemp(path.data());
    if (fd < 0) return {};
    FILE *file = fdopen(fd, "wb");
    if (!file) {
        close(fd);
        unlink(path.c_str());
        return {};
    }
    const bool wrote = (header.empty() || std::fwrite(header.data(), 1, header.size(), file) == header.size()) &&
        std::fwrite(pixels.data(), sizeof(std::uint32_t), pixels.size(), file) == pixels.size();
    const int closed = std::fclose(file);
    if (!wrote || closed != 0) {
        unlink(path.c_str());
        return {};
    }
    return path;
}

int main() {
    using namespace ps2::gs;
    constexpr std::size_t source_pixels = 300 * 210, replacement_pixels = 1800 * 1260;
    constexpr std::uint32_t stock = 0xFF503018u, hd = 0xFF184070u, mismatch = 0xFFC08040u;
    constexpr std::uint32_t third = 0xFF10A040u, atlas_color = 0xFF984020u;
    constexpr std::uint32_t logo_colors[] = {0xFF2828E0u, 0xFFE06020u, 0xFF40E050u, 0xFF4545D0u};
    std::vector<std::uint32_t> payload(source_pixels + replacement_pixels, hd);
    std::fill_n(payload.begin(), source_pixels, stock);
    payload[source_pixels + 1] = 0x55208010u;
    const auto chalkboard = write_fixture(payload);

    constexpr std::size_t logo_pixels = 128 * 128, logo_words = logo_pixels * 17;
    std::vector<std::uint32_t> logos(logo_words * 3);
    for (std::size_t mark = 0; mark < 3; ++mark) {
        auto start = logos.begin() + mark * logo_words;
        std::fill_n(start, logo_pixels, mark == 2 ? third : stock);
        std::fill(start + logo_pixels, start + logo_words, logo_colors[mark]);
    }
    // This texel is outside the probe lanes at all supported workgroup sizes.
    logos[3 + 3 * 128] = mismatch;
    const auto branding = write_fixture(logos, "N11BRND1");

    // The ISO payload starts with the 128×125 play-call atlas in a 128×128
    // allocation. The other groups are unused by these draws.
    constexpr std::size_t menu_words = 256 * 184 * 5, font_pixels = 256 * 128;
    constexpr std::size_t font_words = font_pixels * 5;
    constexpr std::size_t ui_words = 3969024 / sizeof(std::uint32_t) + 3 * font_words - 256 * 96 * 5;
    std::vector<std::uint32_t> ui(ui_words);
    std::fill_n(ui.begin(), 128 * 125, atlas_color);
    std::fill_n(ui.begin() + logo_pixels, 128 * 125 * 16, logo_colors[3]);
    constexpr unsigned menu_rows[] = {96, 101, 127};
    constexpr std::uint32_t menu_colors[] = {stock, third, atlas_color};
    for (std::size_t mark = 0; mark < 3; ++mark) {
        const auto start = ui.begin() + logo_words + menu_words + mark * font_words;
        std::fill_n(start, 256 * menu_rows[mark], menu_colors[mark]);
        std::fill_n(start + font_pixels, 256 * menu_rows[mark] * 4, logo_colors[mark]);
    }
    const auto ui_path = write_fixture(ui);
    constexpr unsigned field_pixels = 64 * 64, field_hd_side = 128;
    constexpr std::uint32_t field_left = 0xFF204060, field_right = 0xFF608020, field_bottom = 0xFF4060A0;
    constexpr std::uint32_t field_mip_color = 0xFF086070;
    constexpr std::size_t field_words = (4096 + 1024 + 256 + 64 + 8192 + 2048 + 512 + 128 + 32 + 8) * 5;
    std::vector<std::uint32_t> field(field_words, stock);
    std::fill_n(field.begin() + field_pixels, field_pixels * 4, field_left);
    for (unsigned y = 0; y < field_hd_side; ++y)
        field[field_pixels + y * field_hd_side + field_hd_side - 1] = field_right;
    std::fill_n(field.begin() + field_pixels + (field_hd_side - 1) * field_hd_side, field_hd_side, field_bottom);
    std::fill_n(field.begin() + field_pixels * 5 + 32 * 32, 32 * 32 * 4, field_mip_color);
    constexpr unsigned number_width = 128, hd_number_width = number_width * 2;
    constexpr auto number_pixels = number_width * number_width;
    std::vector<std::uint32_t> uniforms(number_pixels * 5 + field.size(), stock);
    for (unsigned y = 0; y < hd_number_width; ++y) {
        auto row = uniforms.begin() + number_pixels + y * hd_number_width;
        std::fill_n(row, hd_number_width / 2, hd);
        std::fill_n(row + hd_number_width / 2, hd_number_width / 2, third);
    }
    std::copy(field.begin(), field.end(), uniforms.begin() + number_pixels * 5);
    const auto field_path = write_fixture(uniforms, std::string_view("N11UNIF3\0\0\1\0\0\0\1\0\0", 17));
    // An Xbox UI registry mark can use a 4-bit original and an 8-bit replacement.
    constexpr std::uint32_t registry_original = 0xFF709030u, registry_hd = 0xFF2048E0u;
    constexpr std::uint32_t buckets = 4096, descriptors = 4 + buckets * 2, pool = descriptors + 6;
    constexpr std::uint32_t target = pool + 17 + logo_pixels / 8;
    const char *tiled = std::getenv("PS2_TEST_TILED_ART");
    const unsigned bits = tiled && tiled[0] == '4' ? 4u : 8u;
    const auto colors = 1u << bits, tile_words = 64u * bits / 32u;
    constexpr std::size_t tile_map_words = 64 * 64 / 2;
    const auto size = tiled ? 3 + colors + tile_map_words + 2 * tile_words : 257 + 512 * 512 / 4;
    std::vector<std::uint32_t> registry(target + size);
    registry[0] = buckets;
    registry[1] = 1;
    registry[2] = pool;
    registry[3] = registry.size() - pool;
    std::uint32_t hash = 128u * 65536u + 128u;
    for (int i = 0; i < 16; ++i) hash = (hash ^ registry_original) * 16777619u;
    const auto bucket = 4u + 2u * (hash % buckets);
    registry[bucket] = descriptors;
    registry[bucket + 1] = 1;
    const std::uint32_t record[] = {hash, 128u | (128u << 16), pool, target, 4, 4};
    std::copy(std::begin(record), std::end(record), registry.begin() + descriptors);
    registry[pool] = 4;
    registry[pool + 1] = registry_original;
    registry[target] = bits;
    registry[target + 1] = registry_hd;
    if (tiled) {
        registry[target] |= 256u;
        registry[target + 1] = 9;
        registry[target + 2] = tile_map_words;
        registry[target + 3] = registry_hd;
        registry[target + 4] = third;
        const auto map = target + 3 + colors;
        registry[map] = 1u << 16u;              // Second tile ID is in the high half.
        registry[map + 32] = 1u;               // First tile of row two is in the low half.
        std::fill_n(registry.begin() + map + tile_map_words + tile_words, tile_words,
                    bits == 4 ? 0x11111111u : 0x01010101u);
    }
    const auto header = tiled ? "N11MARK2\4\0\0\0" : "N11MARK1\4\0\0\0";
    const auto registry_path = write_fixture(registry, std::string_view(header, 12));
    if (chalkboard.empty() || branding.empty() || ui_path.empty() || field_path.empty() || registry_path.empty()) {
        for (const auto *path : {&chalkboard, &branding, &ui_path, &field_path, &registry_path})
            if (!path->empty()) unlink(path->c_str());
        return 1;
    }
    setenv("PS2_GS", "gpu", 1);
    setenv("PS2_HD_CHALKBOARD", chalkboard.c_str(), 1);
    setenv("PS2_HD_BRAND", branding.c_str(), 1);
    setenv("PS2_HD_UI", ui_path.c_str(), 1);
    setenv("PS2_HD_UNIFORMS", field_path.c_str(), 1);
    setenv("PS2_HD_TEAM_ART", registry_path.c_str(), 1);
    init();
    for (const auto *path : {&chalkboard, &branding, &ui_path, &field_path, &registry_path}) unlink(path->c_str());
    if (gpu::mode() == gpu::Mode::off) return 77;

    constexpr unsigned texture_base = 64, other_base = 512, pitch = 8;
    State state{};
    state.prim = (1u << 4) | (1u << 8);
    state.prmodecont = state.colclamp = 1;
    auto &ctx = state.ctx[0];
    ctx.frame = 1u << 16;
    ctx.zbuf = 1ull << 32;
    ctx.scissor = (15ull << 16) | (15ull << 48);
    const auto format = (std::uint64_t(pitch) << 14) | (std::uint64_t(PSMT4) << 20) |
        (9ull << 26) | (8ull << 30) | (1ull << 34) | (1ull << 35);

    struct Case {
        unsigned x, y;
        bool change;
        std::uint32_t expected;
        bool linear = false, use_alpha = true;
    };
    const Case cases[] = {
        {0, 0, false, hd},          // Exact match.
        {0, 0, true, mismatch},     // The first probe rejects the replacement.
        {3, 3, true, stock},       // Outside the probes and the sampled draw pixel.
        {300, 3, true, hd},        // Outside the candidate's original 300×210 area.
        {0, 0, false, 0xFF194666u, true}, // 75% opaque color and 25% one-third-alpha color.
        {0, 0, false, 0xFF1A5058u, true, false}, // The same taps when GS ignores texture alpha.
    };
    std::vector<std::uint32_t> vram(kMemorySize / 4), palette(512), pixels;
    palette[0] = stock;
    palette[1] = mismatch;
    for (const auto &test : cases) {
        std::memset(memory(), 0, kMemorySize);
        if (test.change) write_pixel(PSMT4, texture_base, pitch, test.x, test.y, 1);
        std::memcpy(vram.data(), memory(), kMemorySize);
        gpu::write_state(vram, 1, palette);
        ++g_setup_generation;
        Vertex origin{};
        if (test.linear) origin.u = 2;
        const auto test_format = test.use_alpha ? format : format & ~(1ull << 34);
        ctx.tex0 = texture_base | test_format;
        ctx.tex1 = test.linear ? (1u << 5) : 0;
        gpu::draw(state, &origin, 1);
        // A second candidate shares the dispatch but always matches.
        Vertex neighbor{};
        neighbor.x = 16;
        ctx.tex0 = other_base | format;
        ++g_setup_generation;
        gpu::draw(state, &neighbor, 1);
        std::uint32_t width = 0, height = 0;
        if (!gpu::display({0, 1, PSMCT32, 0, 0, 16, 16, false}, pixels, width, height) ||
            width != 32 || height != 32) return 1;
        if (pixels[0] != test.expected) {
            std::fprintf(stderr, "HD match at %u,%u (%d changed) expected %08X got %08X\n",
                test.x, test.y, test.change, test.expected, pixels[0]);
            return 1;
        }
        if (pixels[2] != hd) {
            std::fprintf(stderr, "The neighboring HD match was affected by a different texture\n");
            return 1;
        }
    }
    palette[2] = third;
    palette[3] = atlas_color;
    palette[4] = registry_original;
    const auto logo_format = (format & ~((15ull << 26) | (15ull << 30))) | (7ull << 26) | (7ull << 30);
    const struct {
        unsigned palette_index, changed_x, changed_y, sample_y;
        std::uint32_t expected;
        bool team_font = false;
        unsigned sample_x = 0;
    } logo_cases[] = {
        {4, 128, 0, 0, registry_hd},
        {4, 128, 0, 0, tiled ? third : registry_hd, false, 2},
        {4, 128, 0, 2, tiled ? third : registry_hd},
        {4, 3, 3, 0, registry_original},
        {0, 128, 0, 0, logo_colors[1]}, // Two prefix matches, second matches fully.
        {0, 3, 3, 0, logo_colors[0]},   // Two prefix matches, first matches fully.
        {0, 4, 3, 0, stock},            // Both prefix matches fail the full comparison.
        {2, 128, 0, 0, logo_colors[2]}, // A lone survivor at a nonzero slot.
        {2, 3, 3, 0, third},            // A lone survivor fails outside the probes.
        {3, 3, 126, 0, logo_colors[3]}, // Unrelated rows past the active atlas.
        {3, 3, 3, 0, atlas_color},      // A mismatch within the active atlas.
        {3, 0, 126, 126, mismatch},     // Sample the live texture outside the active atlas.
        {0, 3, 96, 0, logo_colors[0], true},    // Prompt rows end before the first changed row.
        {2, 3, 101, 0, logo_colors[1], true},   // The middle candidate uses its own extent.
        {2, 3, 100, 0, third, true},            // The last active row is still verified.
        {2, 0, 101, 101, mismatch, true},       // Padding rows retain the live texture.
        {3, 3, 127, 0, logo_colors[2], true},   // Rating glyphs cover rows through 126.
    };
    for (const auto &test : logo_cases) {
        std::memset(memory(), 0, kMemorySize);
        const unsigned texture_width = test.team_font ? 256 : 128;
        if (test.palette_index) {
            for (unsigned y = 0; y < 128; ++y)
                for (unsigned x = 0; x < texture_width; ++x)
                    write_pixel(PSMT4, texture_base, pitch, x, y, test.palette_index);
        }
        if (test.changed_x < texture_width)
            write_pixel(PSMT4, texture_base, pitch, test.changed_x, test.changed_y, 1);
        std::memcpy(vram.data(), memory(), kMemorySize);
        gpu::write_state(vram, 1, palette);
        ++g_setup_generation;
        const auto tex_format = test.team_font ? (logo_format & ~(15ull << 26)) | (8ull << 26) : logo_format;
        ctx.tex0 = texture_base | tex_format;
        ctx.tex1 = 0;
        Vertex origin{};
        origin.u = test.sample_x * 16;
        origin.v = test.sample_y * 16;
        gpu::draw(state, &origin, 1);
        std::uint32_t width = 0, height = 0;
        if (!gpu::display({0, 1, PSMCT32, 0, 0, 16, 16, false}, pixels, width, height) ||
            pixels.empty() || pixels[0] != test.expected) {
            std::fprintf(stderr, "HD candidates at %u,%u (palette %u, row %u) expected %08X got %08X\n",
                test.changed_x, test.changed_y, test.palette_index, test.sample_y, test.expected,
                pixels.empty() ? 0 : pixels[0]);
            return 1;
        }
    }
    const auto field_format = (format & ~((15ull << 26) | (15ull << 30))) | (6ull << 26) | (6ull << 30);
    state.prim &= ~(1u << 8);
    constexpr std::uint64_t mip_bilinear = (1u << 2) | (1u << 5) | (4u << 6) | 1u;
    ctx.tex0 = texture_base | field_format;
    ctx.miptbp1 = other_base | (std::uint64_t(pitch) << 14);
    const struct {
        float s, t;
        unsigned clamp;
        std::uint64_t tex1;
        std::uint32_t expected;
        bool change_mip = false;
    } field_cases[] = {
        {0.0f, 0.25f, 0, mip_bilinear, 0xFF406040}, // Blend across U seam.
        {0.0f, 0.25f, 1, mip_bilinear, field_left}, // Clamp the same taps.
        {-1.0f / 256.0f, 0.25f, 0, mip_bilinear & ~(1u << 5), field_right}, // Wrap a negative coordinate.
        {0.25f, 0.0f, 0, mip_bilinear, 0xFF305080}, // Blend across V seam.
        {0.25f, 0.0f, 4, mip_bilinear, field_left},
        {0.25f, 0.25f, 0, mip_bilinear | (16ull << 32), field_mip_color}, // The matching lower mip uses its own HD art.
        {0.25f, 0.25f, 0, mip_bilinear | (16ull << 32), stock, true}, // A different live mip stays native.
    };
    std::fill(vram.begin(), vram.end(), 0);
    for (const auto &test : field_cases) {
        if (test.change_mip) {
            std::memset(memory(), 0, kMemorySize);
            write_pixel(PSMT4, other_base, pitch, 3, 3, 1);
            std::memcpy(vram.data(), memory(), kMemorySize);
        }
        gpu::write_state(vram, 1, palette);
        ++g_setup_generation;
        ctx.clamp = test.clamp;
        ctx.tex1 = test.tex1;
        Vertex origin{};
        origin.s = test.s;
        origin.t = test.t;
        origin.q = 1.0f;
        gpu::draw(state, &origin, 1);
        std::uint32_t width = 0, height = 0;
        if (!gpu::display({0, 1, PSMCT32, 0, 0, 16, 16, false}, pixels, width, height) ||
            pixels.empty() || pixels[0] != test.expected) {
            std::fprintf(stderr, "HD field at %.2f,%.2f (clamp %u) expected %08X got %08X\n",
                         test.s, test.t, test.clamp, test.expected, pixels.empty() ? 0u : pixels[0]);
            return 1;
        }
    }
    ctx.tex0 = texture_base | logo_format;
    constexpr auto left_region = 10ull | (63ull << 14) | (127ull << 34);
    constexpr auto right_region = 10ull | (64ull << 4) | (127ull << 14) | (127ull << 34);
    const struct {
        float s;
        std::uint64_t clamp, tex1;
        bool mismatch_source;
        std::uint32_t expected;
    } number_cases[] = {
        {0.5f, left_region, mip_bilinear, false, hd},
        {0.5f, right_region, mip_bilinear, false, third},
        {0.0f, right_region, mip_bilinear, false, third},
        {0.5f, left_region, mip_bilinear, true, stock},
        {0.5f, left_region, mip_bilinear | (16ull << 32), false, stock},
    };
    for (const auto &test : number_cases) {
        std::memset(memory(), 0, kMemorySize);
        if (test.mismatch_source) write_pixel(PSMT4, texture_base, pitch, 3, 3, 1);
        std::memcpy(vram.data(), memory(), kMemorySize);
        gpu::write_state(vram, 1, palette);
        ++g_setup_generation;
        ctx.clamp = test.clamp;
        ctx.tex1 = test.tex1;
        Vertex origin{};
        origin.s = test.s;
        origin.t = 0.25f;
        origin.q = 1.0f;
        gpu::draw(state, &origin, 1);
        std::uint32_t width = 0, height = 0;
        if (!gpu::display({0, 1, PSMCT32, 0, 0, 16, 16, false}, pixels, width, height) ||
            pixels.empty() || pixels[0] != test.expected) {
            std::fprintf(stderr, "HD number at %.2f expected %08X got %08X\n", test.s, test.expected,
                         pixels.empty() ? 0u : pixels[0]);
            return 1;
        }
    }
    std::puts("HD replacement verifies source colors, active rows, field wrapping, number cells, and mip selection");
}
