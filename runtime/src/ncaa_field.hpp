#pragma once
#include <cstdint>
#include <cstring>

namespace ps2::ncaa {
inline unsigned field16(const std::uint8_t *p) { return p[0] | (unsigned(p[1]) << 8); }

inline bool campus_paint(const std::uint8_t *ram) {
    const auto table = [ram](unsigned at, const char *name, unsigned data, unsigned stride, unsigned count) {
        const auto *p = ram + at;
        return !std::memcmp(p, name, 4) && !std::memcmp(p-8, &data, 4) &&
               !std::memcmp(p+4, &stride, 4) && field16(p+40) == count;
    };
    if ((ram[0x1e86050+15] & 31) != 18 ||
        !table(0x1e85f1c, "SEAI", 0x1e86050, 20, 1) ||
        !table(0x1dce35c, "GINF", 0x1dce5e0, 48, 1) ||
        !table(0x1dba25c, "BOWL", 0x1dba3a0, 60, 38) ||
        !table(0x1e86e4c, "TEAM", 0x1ed7260, 184, 201)) return false;
    const unsigned count = field16(ram + 0x1e82afc+40);
    if (count < 758 || count > 813 || !table(0x1e82afc, "SCHD", 0x1e82c20, 16, count)) return false;
    const auto *game = ram + 0x1dce5e0;
    const unsigned away = field16(game+14), home = field16(game+16);
    const unsigned number = (field16(game+42) >> 5) & 127;
    if (!away || !home || away == home || away > 230 || home > 230) return false;
    const auto key = (18u << 7) | number;
    const std::uint8_t *bowl = nullptr;
    for (unsigned i = 0; i < 38; ++i) {
        const auto *p = ram + 0x1dba3a0 + 60*i;
        if (((field16(p+56) >> 4) & 31) != 18 || (p[55] >> 1) != number) continue;
        if (bowl || p[4] != game[30] || p[51] >= 32 || (field16(p+57) >> 1 & 63) != 37 ||
            p[5] != 'P' || p[6] != '0' || p[7] < '1' || p[7] > '4' ||
            std::memcmp(p+8, " R1 - First Round", sizeof(" R1 - First Round"))) return false;
        bowl = p;
    }
    if (!bowl) return false;
    bool found = false;
    for (unsigned i = 0; i < count; ++i) {
        const auto *p = ram + 0x1e82c20 + i*16;
        if ((field16(p+11) & 4095) != key) continue;
        if (found || field16(p+2) != away || field16(p+4) != home || p[6]) return false;
        found = true;
    }
    if (!found) return false;
    unsigned seen = 0;
    for (unsigned i = 0; i < 201; ++i) {
        const auto *p = ram + 0x1ed7260 + i*184;
        const unsigned id = field16(p+161) >> 2 & 511;
        if (id != away && id != home) continue;
        const unsigned bit = id == home ? 2 : 1;
        if ((seen & bit) || (field16(p+162) >> 3 & 511) != id) return false;
        if (id == home && (p[87] != game[30] || (field16(p+165) >> 5 & 511) != field16(bowl))) return false;
        seen |= bit;
    }
    return seen == 3;
}

// The game caches FLDDATA's index before the bracket is known. When the
// conference marks load, both end zones and midfield are already resident.
// Only change the visitor mesh's three mip references and palette. The
// texture pool, original disc, TEAM records and saved season stay intact.
inline void bind_home_field(std::uint8_t *ram, unsigned sector, unsigned count) {
    if (!count || sector < 58153 || sector >= 58300) return;
    if (!campus_paint(ram)) return;

    const auto word = [ram](unsigned pos) {
        std::uint32_t v;
        std::memcpy(&v, ram+pos, sizeof(v));
        return v;
    };
    const auto mesh = [&](unsigned p, unsigned prefix) {
        return word(p) == 0x464d53 && word(p+4) == 0x0b000604 &&
               field16(ram+p+8) == prefix;
    };
    const auto zone = [&](unsigned p) {
        return mesh(p, 0x7a65) && ram[p+16] == '_' &&
               (ram[p+17] == '1' || ram[p+17] == '2') &&
               word(p+18) == 0x666d732e && !ram[p+22] &&
               word(p+36) == p+104 && word(p+40) == p+256 &&
               word(p+44) == p+292 && word(p+52) == p+284 &&
               word(p+292) == 3 && word(p+296) == p+320 &&
               word(p+316) == p+336 && word(p+348) == p+368 &&
               word(p+320) && word(p+320) < 65536 &&
               word(p+324) == word(p+320)+1 && word(p+328) == word(p+320)+2 &&
               word(p+352) == word(p+320)+3;
    };
    constexpr unsigned stride = 384;
    unsigned match = 0;
    for (unsigned home = 0x1300000; home+3*stride <= 0x1d00000; home += 16) {
        const unsigned away = home+stride, mid = away+stride;
        if (!zone(home) || !zone(away) || !mesh(mid, 0x666d) ||
            std::memcmp(ram+home+10, ram+mid+10, 6) ||
            word(away+320) != word(home+320)+4) continue;
        if (match) return;
        match = home;
    }
    if (!match) return;
    std::memcpy(ram+match+stride+320, ram+match+320, 12);
    std::memcpy(ram+match+stride+352, ram+match+352, 4);
}
}
