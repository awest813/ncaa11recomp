#pragma once

#include <cstdint>
#include <cstring>

namespace ps2::ncaa {
// A read-only hint for the Web launcher, sampled on the emulation thread.
// Only a previously aligned career can qualify. The snapshot editor still
// verifies both membership tables, game revision and all 15 weekly counts.
inline std::uint32_t rollover_schedule(const std::uint8_t* ram) {
    constexpr unsigned season = 0x1e86050, leagues = 0x1dc15a0;
    constexpr unsigned schedule = 0x1e82afc, games = 0x1e82c20;
    const auto u16 = [](const std::uint8_t* p) { return unsigned(p[0]) | unsigned(p[1]) << 8; };
    if (std::memcmp(ram + 0x1e85f1c, "SEAI", 4) || std::memcmp(ram + schedule, "SCHD", 4))
        return 0;
    const unsigned year = (u16(ram + season + 15) >> 5) & 63;
    if (!year || (ram[season + 15] & 31) || ram[season + 9] ||
        std::memcmp(ram + leagues + 3*28 + 4, "American", 9) ||
        std::memcmp(ram + leagues + 10*28 + 4, "Pac-12", 7)) return 0;
    const unsigned count = u16(ram + schedule + 40);
    if (count < 758 || count > 813 || u16(ram + schedule + 4) != 16 ||
        u16(ram + schedule + 38) != 813) return 0;
    std::uint32_t fingerprint = 2166136261u ^ year;
    unsigned postseason = 0;
    for (unsigned i = 0; i < count; ++i) {
        const auto* g = ram + games + 16*i;
        if (g[6] || g[7] || g[8]) return 0;
        const auto away = u16(g+2), home = u16(g+4);
        const auto week = (u16(g+11) >> 7) & 31;
        if (week >= 15) {
            if (away != 511 || home != 511) return 0;
            ++postseason;
        } else if (!away || !home || away == home || away > 231 || home > 231) return 0;
        fingerprint = (fingerprint ^ (away | home << 9 | week << 18)) * 16777619u;
    }
    return postseason == 38 ? (fingerprint | 1u) : 0;
}
} // namespace ps2::ncaa
