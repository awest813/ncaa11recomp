#pragma once
#include <cstdint>
#include <cstring>

namespace ps2::ncaa {
// US DB tables in EE RAM. Only the optional season launcher writes the
// complete set of P01..P11 labels. Never touch a stock schedule or a final.
inline void advance_playoff(std::uint8_t* ram) {
    const auto u16 = [](const std::uint8_t* p) { return unsigned(p[0]) | unsigned(p[1]) << 8; };
    const auto u32 = [&](const std::uint8_t* p) { return u16(p) | u16(p+2) << 16; };
    constexpr unsigned bowls = 0x1dba25c, schedule = 0x1e82afc;
    constexpr unsigned bowl_rows = 0x1dba3a0, games = 0x1e82c20;
    const auto* b = ram + bowls;
    const auto* s = ram + schedule;
    if (std::memcmp(b, "BOWL", 4) || std::memcmp(s, "SCHD", 4) ||
        u32(b-8) != bowl_rows || u32(s-8) != games ||
        u32(b+4) != 60 || u32(s+4) != 16 || u16(b+40) != 38 ||
        u16(s+38) != 813 || u16(s+40) < 758 || u16(s+40) > 813) return;
    const unsigned week = ram[0x1e86050+15] & 31;
    if (week < 18 || week > 21) return;
    // Stored week/game keys are stable even if the schedule gets sorted.
    unsigned keys[11]{};
    for (unsigned i = 0; i < 38; ++i) {
        const auto* row = ram + bowl_rows + 60*i;
        if (row[5] != 'P' || row[6] < '0' || row[6] > '1' ||
            row[7] < '0' || row[7] > '9' || row[8] != ' ') continue;
        const unsigned id = 10*(row[6]-'0') + row[7]-'0';
        if (id < 1 || id > 11 || keys[id-1]) return;
        const unsigned date = (u16(row+56) >> 4) & 31;
        if (date != (id <= 4 ? 18u : id <= 8 ? 19u : id <= 10 ? 20u : 21u)) return;
        keys[id-1] = (date << 7) | (row[55] >> 1);
    }
    for (auto key : keys) if (!key) return;
    std::uint8_t* matches[11]{};
    for (unsigned i = 0; i < u16(s+40); ++i) {
        auto* row = ram + games + 16*i;
        const unsigned key = u16(row+11) & 4095;
        if (key < (18u << 7)) continue;
        for (unsigned j = 0; j < 11; ++j) {
            if (key != keys[j]) continue;
            if (matches[j] || !u16(row+2) || !u16(row+4) || u16(row+2)>230 || u16(row+4)>230) return;
            matches[j] = row;
        }
    }
    for (auto* row : matches) if (!row) return;
    // GSTA indicates a completed game. Copy only the winner's TGID into
    // the next game, leaving stadium, game number, and all scores alone.
    constexpr unsigned next[] = {4,5,6,7,8,8,9,9,10,10};
    constexpr unsigned side[] = {2,2,2,2,4,2,4,2,2,4};
    for (unsigned i = 0; i < 10; ++i) {
        const auto* src = matches[i];
        auto* dst = matches[next[i]];
        if ((src[6]!=1 && src[6]!=2) || src[7]==src[8] || dst[6] || dst[7] || dst[8]) continue;
        const auto* winner = src + (src[7] > src[8] ? 2 : 4);
        if (u16(dst+side[i]) != u16(winner)) std::memcpy(dst+side[i],winner,2);
    }
}
}
