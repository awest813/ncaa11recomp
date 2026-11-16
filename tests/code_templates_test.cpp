#include "ps2/generated.hpp"
#include "ps2/system.hpp"
#include <array>
#include <cstdio>

namespace {
using namespace ps2;
constexpr auto T = kTemplateBase;
constexpr std::array<std::uint32_t, 4> code = {0x24020001u, 0x24030099u, 0x03E00008u, 0u};
const std::uint16_t entries[] = {1, 2, 3, 0};
const std::uint32_t checks[] = {T, code[0], T + 5, 0x24030000u, T + 8, code[2], T + 12, 0};
void compiled(Cpu &c, std::uint32_t entry, std::uint32_t) {
    if (entry == 1) set32(c.r[2], 1);
    if (entry <= 2) set32(c.r[3], ld32(c.base + T + 4) & 0xFFFFu);
    c.pc = c.r[31].w[0];
}
const UnitInfo unit{T, 16, compiled, entries};
const ModuleInfo module{"synthetic-reader", 0, 16, checks, 4, &unit, 1, kModuleTemplate};
std::uint64_t hash() {
    std::uint64_t h = 1469598103934665603ull ^ code.size(); h *= 1099511628211ull;
    for (auto word : code) { h ^= template_mask(word); h *= 1099511628211ull; }
    return h;
}
const TemplatePiece piece{hash(), 0, T, 4};
void catalog(unsigned begin, unsigned end) {
    register_modules(&module, 1); register_templates(&piece, 1, begin, end);
}
void put(unsigned base, unsigned immediate) {
    for (unsigned i = 0; i < code.size(); ++i) st32(base + 4 * i, code[i]);
    st32(base + 4, 0x24030000u | immediate);
}
}
int main() {
    unsigned cases = 0;
    const auto check = [&](bool ok, const char *message) {
        if (!ok) { std::fprintf(stderr, "template: %s\n", message); return false; } ++cases; return true;
    };
    // First reader follows writable metadata, not another function's return.
    // Its beginning may equal the catalog's lower bound or be word-aligned.
    for (unsigned base : {0x10000u, 0x12344u}) {
        put(base, base & 0xFFFFu); st32(base - 8, 0xABCDEF00); st32(base - 4, 0x12345678);
        catalog(base, base + 16);
        if (!check(has_code(base), "first entry after metadata was not found")) return 1;
        Cpu cpu{}; cpu.pc = base; cpu.r[31].w[0] = kHandlerReturn;
        dispatch(cpu, 0, 0);
        if (!check(cpu.r[2].w[0] == 1 && cpu.r[3].w[0] == (base & 0xFFFFu) && cpu.pc == kHandlerReturn,
                   "relocated dispatch lost dynamic instruction field or return")) return 1;
        st32(base + 4, 0x24030042);
        cpu.pc = base; dispatch(cpu, 0, 0);
        if (!check(cpu.r[3].w[0] == 0x42, "cached template did not reread a dynamic field")) return 1;
        // This mutation has the SAME masked hash, but an immutable immediate.
        st32(base, code[0] + 1);
        if (!check(!has_code(base), "full word checks accepted a changed static immediate")) return 1;
        put(base, 0x99); catalog(base, base + 16);
        if (!check(has_code(base), "new catalog retained a previous negative lookup")) return 1;
        st32(base + 12, 0x24040007);
        if (!check(!has_code(base), "changed delay slot remained executable")) return 1;
        put(base, 0x99); catalog(base, base + 12);
        if (!check(!has_code(base), "piece read its delay slot outside the declared area")) return 1;
    }
    // Cold entry inside a piece still uses the preceding return boundary.
    constexpr unsigned base = 0x18000;
    put(base, 0x73); st32(base - 8, 0x03E00008); st32(base - 4, 0);
    catalog(base - 16, base + 16);
    if (!check(has_code(base + 4), "interior entry lost backward boundary lookup")) return 1;
    Cpu cpu{}; cpu.pc = base + 4; cpu.r[2].w[0] = 0x123; cpu.r[31].w[0] = kHandlerReturn;
    dispatch(cpu, 0, 0);
    if (!check(cpu.r[2].w[0] == 0x123 && cpu.r[3].w[0] == 0x73 && cpu.pc == kHandlerReturn,
               "interior entry executed an earlier instruction")) return 1;
    if (!check(!has_code(base + 12), "non-entry delay slot counted as a compiled entry")) return 1;
    // Observed placements are compilation evidence, not relocation limits.
    // Exact instruction proof still applies throughout the explicit EE arena.
    for (unsigned relocated : {8u, 0x1A93058u, (32u << 20) - 16u}) {
        put(relocated, 0x37); catalog(8, 32u << 20);
        if (!check(has_code(relocated), "verified function at an unobserved placement was not found")) return 1;
        Cpu moved{}; moved.pc = relocated; moved.r[31].w[0] = kHandlerReturn;
        dispatch(moved, 0, 0);
        if (!check(moved.r[2].w[0] == 1 && moved.r[3].w[0] == 0x37 && moved.pc == kHandlerReturn,
                   "unobserved relocation did not execute compiled code")) return 1;
        st32(relocated, code[0] + 1);
        if (!check(!has_code(relocated), "wider search area weakened static instruction proof")) return 1;
    }
    std::printf("%u relocated template entry, boundary, field, mutation and catalog cases passed\n", cases);
}
