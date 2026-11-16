#pragma once
#include <algorithm>
#include <bit>
#include <cstdint>

namespace ps2::gs::mipmap {

inline std::uint32_t config(std::uint64_t tex1) {
    return (tex1 & 1u) | (((tex1 >> 2) & 7u) << 1) |
        (((tex1 >> 6) & 7u) << 4) | (((tex1 >> 19) & 3u) << 7) |
        (((tex1 >> 32) & 4095u) << 9);
}
inline unsigned maximum(std::uint32_t c) { return std::min(6u, (c >> 1) & 7u); }
inline unsigned filter(std::uint32_t c) { return (c >> 4) & 7u; }
inline bool levels(std::uint32_t c) { return maximum(c) && filter(c) >= 2 && filter(c) <= 5; }

// PCSX2's precision-three GS log approximation; sign is intentionally ignored.
inline float log_q(float q) {
    const auto bits = std::bit_cast<std::uint32_t>(q == 0.0f ? 1.0f : q);
    const float exponent = static_cast<float>(int((bits >> 23) & 255u) - 127);
    const float m = std::bit_cast<float>((bits & 0x7FFFFFu) | 0x3F800000u);
    const float a = 0.204446009836232697516f * m;
    const float b = a - 1.04913055217340124191f;
    const float d = b * m;
    const float p = d + 2.28330284476918490682f;
    return p * (m - 1.0f) + exponent;
}
inline float lod(std::uint32_t c, float q, bool fixed_uv) {
    const int k = int(c << 11) >> 20;
    const float bias = static_cast<float>(k) / 16.0f;
    return (c & 1u) || fixed_uv ? bias : bias - log_q(q) * float(1u << ((c >> 7) & 3u));
}
inline std::uint32_t descriptor(std::uint64_t first, std::uint64_t second, unsigned level) {
    return static_cast<std::uint32_t>((level <= 3 ? first : second) >> (20 * ((level - 1) % 3))) & 0xFFFFFu;
}

inline void automatic_bases(std::uint64_t tex0, std::uint64_t tex1, std::uint64_t &first) {
    const unsigned width_log = (tex0 >> 26) & 15u, psm = (tex0 >> 20) & 63u;
    const unsigned bpp = psm == 19 ? 8 : psm == 20 ? 4 : psm == 2 || psm == 10 ? 16 : 32;
    if (!(tex1 & (1u << 9)) || (psm & 48u) == 48u || width_log < 5 || width_log > (bpp < 32 ? 10u : 9u)) return;
    unsigned bp = tex0 & 16383u, bw = std::max(1u, (1u << width_log) >> 6);
    unsigned blocks = ((1u << width_log) * (1u << width_log) * (bpp >> 2)) >> 9;
    first &= 0xF000000000000000ull;
    for (unsigned level = 0; level < 3; ++level) {
        bp += blocks;
        bw = std::max(1u, bw >> 1);
        blocks = std::max(1u, blocks >> 2);
        first |= std::uint64_t((bp & 16383u) | (bw << 14)) << (20 * level);
    }
}
} // namespace ps2::gs::mipmap
