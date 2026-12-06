#include "ps2/disc.hpp"
#include "iop/kernel.hpp"
#include "ps2/system.hpp"
#include "ps2/memory.hpp"
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#include <utility>

namespace {
using Bytes = std::vector<std::uint8_t>;
void u16(Bytes &b, std::size_t at, std::uint16_t v) { std::memcpy(b.data() + at, &v, 2); }
void u32(Bytes &b, std::size_t at, std::uint32_t v) { std::memcpy(b.data() + at, &v, 4); }
Bytes elf() {
    Bytes b(128);
    std::memcpy(b.data(), "\x7f" "ELF\1\1\1", 7);
    u16(b, 16, 2); u16(b, 18, 8); u32(b, 20, 1); u32(b, 24, 0x100000);
    u32(b, 28, 52); u16(b, 40, 52); u16(b, 42, 32); u16(b, 44, 1);
    u32(b, 52, 1); u32(b, 56, 120); u32(b, 60, 0x100000);
    u32(b, 68, 4); u32(b, 72, 8);
    b[120] = 0x12; b[121] = 0x34; b[122] = 0x56; b[123] = 0x78;
    return b;
}
std::size_t record(Bytes &b, std::size_t at, const std::string &name, unsigned sector, unsigned size, bool dir = false) {
    const auto length = (33 + name.size() + 1) & ~std::size_t(1);
    b[at] = length; u32(b, at + 2, sector); u32(b, at + 10, size);
    b[at + 25] = dir ? 2 : 0; b[at + 32] = name.size();
    std::memcpy(b.data() + at + 33, name.data(), name.size());
    return at + length;
}
Bytes iso(const std::string &cnf = "BOOT2 = cdrom0:\\SLUS_219.32;1\r\n") {
    Bytes b(24 * ps2::disc::kSector);
    std::memcpy(b.data() + 16 * 2048, "\1CD001\1", 7);
    u32(b, 16 * 2048 + 80, 24);
    record(b, 16 * 2048 + 156, std::string(1, '\0'), 20, 2048, true);
    auto at = record(b, 20 * 2048, "SYSTEM.CNF;1", 21, cnf.size());
    record(b, at, "SLUS_219.32;1", 22, elf().size());
    std::copy(cnf.begin(), cnf.end(), b.begin() + 21 * 2048);
    const auto program = elf(); std::copy(program.begin(), program.end(), b.begin() + 22 * 2048);
    return b;
}
bool open(const Bytes &b, std::uint64_t fail_at = UINT64_MAX, ps2::disc::Probe probe = {}) {
    return ps2::disc::open("synthetic", b.size(), [&b, fail_at](std::uint64_t at, void *out, std::size_t size) {
        if (at >= b.size() || at >= fail_at) return std::size_t(0);
        const auto n = std::min(size, b.size() - std::size_t(at));
        std::memcpy(out, b.data() + at, n); return n;
    }, std::move(probe));
}
unsigned cases = 0;
#define CHECK(expr) do { ++cases; if (!(expr)) { std::fprintf(stderr, "line %d failed: %s\n", __LINE__, #expr); return 1; } } while (0)
}
int main() {
    std::string path; Bytes program; std::uint32_t entry = 0;
    auto image = iso();
    // The provider can complete a read on demand while its nonblocking
    // prefetch still reports pending. All three jobs must finish on schedule.
    namespace iop = ps2::iop;
    namespace kernel = ps2::iop::kernel;
    const auto pending = [](std::uint64_t, std::size_t) { return false; };
    CHECK(open(image, UINT64_MAX, pending));
    iop::reset();
    constexpr std::uint32_t dst = 0x18000, elf_header = 0x464C457F;
    for (auto kind : {kernel::kJobCdRead, kernel::kJobFsvRead, kernel::kJobFsvIopRead}) {
        iop::write32(dst, 0);
        ps2::st32(dst, 0);
        kernel::schedule(kernel::now(), kernel::Job{kind, 22, 1, dst});
        iop::run(64);
        CHECK((kind == kernel::kJobFsvRead ? ps2::ld32(dst) : iop::read32(dst)) == elf_header);
    }
    // An actual media failure must leave the destination intact until retry.
    CHECK(open(image, 22 * 2048, pending));
    iop::write32(dst, 0x12345678);
    kernel::schedule(kernel::now(), kernel::Job{kernel::kJobCdRead, 22, 1, dst});
    iop::run(64);
    CHECK(iop::read32(dst) == 0x12345678);
    CHECK(open(image, UINT64_MAX, pending));
    iop::run(iop::kClockDivider * kernel::usec_to_cycles(1001));
    CHECK(iop::read32(dst) == elf_header);
    CHECK(open(image));
    CHECK(ps2::disc::boot_program(path, program));
    CHECK(path == "cdrom0:\\SLUS_219.32;1" && program == elf());
    CHECK(ps2::load_elf(program.data(), program.size(), entry) && entry == 0x100000);
    CHECK(ps2::g_ram[0x100000] == 0x12 && ps2::g_ram[0x100003] == 0x78 && ps2::g_ram[0x100004] == 0);
    CHECK(!ps2::disc::read_file(path, 127, program) && program.empty());
    image = iso("  boot2\t=\tcdrom0:\\slus_219.32;1 \r\n");
    CHECK(open(image) && ps2::disc::boot_program(path, program));
    for (const std::string &cnf : {"BOOT = cdrom0:\\SLUS_219.32;1\n", "BOOT2 = host:SLUS_219.32\n", "BOOT2 = cdrom0:\\MISSING;1\n"}) {
        image = iso(cnf); CHECK(open(image) && !ps2::disc::boot_program(path, program) && path.empty() && program.empty());
    }
    image = iso(); CHECK(open(image, 22 * 2048) && !ps2::disc::boot_program(path, program));
    image = iso(); image[20 * 2048] = 1; CHECK(!open(image) && !ps2::disc::is_open());
    image = iso(); image[20 * 2048 + 32] = 255; CHECK(!open(image));
    image = iso(); u32(image, 20 * 2048 + 2, UINT32_MAX); CHECK(!open(image));
    image = iso(); u32(image, 16 * 2048 + 166, UINT32_MAX); CHECK(!open(image));
    image = iso(); image[16 * 2048] = 0; CHECK(!open(image));
    image = iso(); image.resize(32); CHECK(!open(image));
    CHECK(!ps2::load_elf(nullptr, 0, entry));
    const auto original = elf();
    // Reject truncated or oversized tables/segments and wrong executable formats.
    for (unsigned variant = 0; variant < 9; ++variant) {
        auto b = original;
        switch (variant) {
        case 0: b.resize(51); break;
        case 1: b[4] = 2; break;
        case 2: b[5] = 2; break;
        case 3: u16(b, 18, 62); break;
        case 4: u32(b, 28, UINT32_MAX); break;
        case 5: u16(b, 42, 0); break;
        case 6: u32(b, 56, UINT32_MAX); break;
        case 7: u32(b, 72, UINT32_MAX); break;
        case 8: u16(b, 44, 65535); break;
        }
        ps2::g_ram[0x100000] = 0xCC; entry = 0xBAD;
        CHECK(!ps2::load_elf(b.data(), b.size(), entry) && ps2::g_ram[0x100000] == 0xCC && entry == 0xBAD);
    }
    auto b = original; u16(b, 44, 2); u32(b, 84, 1); u32(b, 88, UINT32_MAX); u32(b, 100, 4);
    CHECK(!ps2::load_elf(b.data(), b.size(), entry) && ps2::g_ram[0x100000] == 0xCC);
    b = original; u32(b, 60, ps2::kScratchpadBase + 4);
    CHECK(ps2::load_elf(b.data(), b.size(), entry) && ps2::g_spr[4] == 0x12 && ps2::g_spr[8] == 0);
    std::printf("%u ISO boot, scheduled disc read and transactional ELF checks passed\n", cases);
}
