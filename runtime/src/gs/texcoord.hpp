#pragma once
#include <bit>
#include <cstdint>

namespace ps2::gs::texcoord {

inline std::int32_t fixed(float value) {
    const float scaled = value * 65536.0f;
    // Match the independent SIMD reference's truncating float conversion,
    // including its integer-indefinite result outside the signed range.
    if (!(scaled >= -2147483648.0f && scaled < 2147483648.0f))
        return std::bit_cast<std::int32_t>(0x80000000u);
    return static_cast<std::int32_t>(scaled);
}

inline std::int32_t nearest(float value) { return fixed(value) >> 16; }

struct Linear { std::int32_t base; std::uint32_t fraction; };
inline Linear linear(float value) {
    // Bias in integer space: subtracting 0.5 in float can round the fraction
    // up to 16 just below a boundary. GS fractions are always four bits.
    const auto biased = static_cast<std::uint32_t>(fixed(value)) - 0x8000u;
    return {std::bit_cast<std::int32_t>(biased) >> 16, (biased >> 12) & 15u};
}

inline bool bounded_footprint(float value) {
    // Texture feedback hazard checks cannot bound signed conversion/bias
    // wrap using the original floats. Such draws must flush conservatively.
    return value >= -32767.5f && value < 32768.0f;
}

} // namespace ps2::gs::texcoord
