#pragma once
#include <cstdint>

namespace ps2::timing {
// Interlaced broadcast cadence: NTSC 60000/1001 fields/s, PAL 50 fields/s.
// Split the quotient before multiplying so host performance-counter clocks
// and arbitrarily large field indices do not overflow an absolute timestamp.
constexpr std::uint64_t field_ticks(std::uint64_t clock, bool pal, std::uint64_t field) {
    const std::uint64_t numerator = pal ? 50u : 60000u, denominator = pal ? 1u : 1001u;
    const auto fraction = (clock % numerator) * denominator;
    const auto whole = (clock / numerator) * denominator + fraction / numerator;
    const auto remainder = fraction % numerator, phase = field % numerator;
    return whole + ((phase + 1u) * remainder) / numerator - (phase * remainder) / numerator;
}
constexpr double field_milliseconds(bool pal) { return pal ? 20.0 : 1000.0 * 1001.0 / 60000.0; }
}
