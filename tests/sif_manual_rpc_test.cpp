#include "iop/iop.hpp"
#include "iop/kernel.hpp"
#include "iop/sif.hpp"
#include "ps2/memory.hpp"

#include <array>
#include <cstdio>
#include <cstring>
#include <vector>

namespace {
using namespace ps2;
int failures = 0;
void check(bool ok, const char *message) {
    if (!ok) { std::fprintf(stderr, "FAIL: %s\n", message); ++failures; }
}
void put(std::vector<std::uint8_t> &data, unsigned at, std::uint32_t word) { std::memcpy(data.data() + at, &word, 4); }

std::uint32_t imports() {
    // A synthetic IRX, linked by the real loader so this exercises installed
    // sifcmd imports rather than calling private implementation helpers.
    std::vector<std::uint8_t> data(0x300);
    std::memcpy(data.data(), "\x7F" "ELF\1\1\1", 7);
    data[16] = 0x80; data[17] = 0xFF;
    put(data, 28, 52); data[42] = 32; data[44] = 2;
    put(data, 52, 1); put(data, 56, 0x100); put(data, 68, 0x200); put(data, 72, 0x200);
    put(data, 84, 0x70000080); put(data, 88, 0x80); put(data, 0x80 + 12, 0x200);
    for (const unsigned table : {0x100u, 0x160u}) {
        put(data, table, 0x41E00000); put(data, table + 8, 0x101);
        std::memcpy(data.data() + table + 12, table == 0x100 ? "sifcmd" : "thbase", 6);
    }
    for (unsigned i = 0; i < 4; ++i) {
        put(data, 0x114 + i * 8, 0x03E00008);
        put(data, 0x118 + i * 8, 0x24000000 | std::array<unsigned, 4>{17, 19, 20, 21}[i]);
    }
    for (unsigned i = 0; i < 2; ++i) {
        put(data, 0x174 + i * 8, 0x03E00008);
        put(data, 0x178 + i * 8, 0x24000000 | std::array<unsigned, 2>{24, 33}[i]);
    }
    const int module = iop::link_module(data, "synthetic-rpc.irx");
    check(module > 0, "link synthetic module");
    return module > 0 ? iop::kernel::modules().at(module).base : 0;
}
void invoke(std::uint32_t stub, std::initializer_list<std::uint32_t> arguments) {
    iop::Cpu c{};
    c.r[29] = 0x1F0000;
    unsigned i = 0;
    for (const auto value : arguments) {
        if (i < 4) c.r[4 + i] = value;
        else iop::write32(c.r[29] + 16 + (i - 4) * 4, value);
        ++i;
    }
    iop::call_hle(c, iop::read32(stub) & 0x03FFFFFF);
}
void code(std::uint32_t at, std::initializer_list<std::uint32_t> words) {
    for (const auto word : words) { iop::write32(at, word); at += 4; }
}
std::uint32_t jal(std::uint32_t at) { return 0x0C000000 | (at >> 2); }
std::uint32_t lui(unsigned reg, std::uint32_t at) { return 0x3C000000 | (reg << 16) | (at >> 16); }
std::uint32_t ori(unsigned reg, std::uint32_t at) { return 0x34000000 | (reg << 21) | (reg << 16) | (at & 0xFFFF); }

void request(std::uint32_t server) {
    constexpr std::uint32_t packet = 0x1000, descriptor = 0x800, input = 0x2000;
    st32(input, 42);
    const std::array<std::uint32_t, 14> words{56, 0, 0x8000000A, 0, 1, 0x9000, 2, 0xA000,
                                           7, 4, 0x3000, 4, 1, server ^ 0xACACACAC};
    for (unsigned i = 0; i < words.size(); ++i) st32(packet + i * 4, words[i]);
    for (const auto &[offset, from, to, size] : std::array<std::array<std::uint32_t, 4>, 2>{
             std::array<std::uint32_t, 4>{0, input, 0xDEADBEF0, 4}, {16, packet, 0x1E000, 56}}) {
        st32(descriptor + offset, from); st32(descriptor + offset + 4, to);
        st32(descriptor + offset + 8, size); st32(descriptor + offset + 12, 0);
    }
    sif::set_dma(descriptor, 2);
}
}

int main() {
    using namespace ps2;
    iop::reset();
    const auto base = imports();
    if (!base) return 1;
    const auto registered = base + 20, set_queue = base + 28, next = base + 36, exec = base + 44;
    const auto sleep = base + 0x74, delay = base + 0x7C;
    const auto queue = iop::kernel::alloc(0x100), sd = iop::kernel::alloc(0x100);
    const auto buffer = iop::kernel::alloc(0x100), marker = iop::kernel::alloc(0x100);
    const auto entry = iop::kernel::alloc(0x200), handler = entry + 0x100;
    const auto tid = iop::kernel::create_thread(entry, 0x1000, 30, 0, 0, 0);
    constexpr std::uint32_t server = 0x12345678;
    invoke(set_queue, {queue, static_cast<std::uint32_t>(tid)});
    invoke(registered, {sd, server, handler, buffer, 0, 0, queue});
    // Empty GetNextRequest, SleepThread, then process the request and return
    // to the driver's own loop/caller instead of entering the HLE RpcLoop.
    code(entry, {0x03E08021, lui(4, queue), ori(4, queue), jal(next), 0, jal(sleep), 0,
                 lui(4, queue), ori(4, queue), jal(next), 0, 0x00402021, jal(exec), 0,
                 lui(8, marker), ori(8, marker), 0x24090001, 0xAD090010, 0x0200F821, 0x03E00008, 0});
    // The handler yields through DelayThread; an interrupt-style nested host
    // call cannot implement ExecRequest correctly for this ordinary thread.
    code(handler, {0x27BDFFE0, 0xAFBF001C, 0xAFA50010, lui(8, marker), ori(8, marker),
                   0xAD040000, 0xAD060004, 0x24040064, jal(delay), 0,
                   0x8FA90010, 0x8D280000, 0, 0x25080001, 0xAD280000,
                   0x01201021, 0x8FBF001C, 0x27BD0020, 0x03E00008, 0});
    iop::kernel::start_thread(tid, 0);
    iop::run(100000);
    const auto *t = iop::kernel::thread(tid);
    check(t && t->status == iop::kernel::kWait && t->wait == iop::kernel::kWaitSleep,
          "empty manual RPC loop sleeps without a fabricated request");
    request(server);
    iop::run(200000);
    check(iop::read32(marker) == 7 && iop::read32(marker + 4) == 4, "handler receives method and payload size");
    check(ld32(0x3000) == 43, "yielding handler reply reaches EE memory");
    check(iop::read32(marker + 16) == 1, "ExecRequest returns to the caller");
    check(t && t->status == iop::kernel::kDormant, "driver returns normally after callback");
    // A request arriving while the driver is ready must survive a later SleepThread.
    iop::kernel::start_thread(tid, 0);
    invoke(set_queue, {queue, static_cast<std::uint32_t>(tid)});
    request(server);
    check(iop::kernel::thread(tid)->wakeups == 1, "request before SleepThread retains wakeup credit");
    if (failures) return 1;
    std::puts("Manual SIF RPC: empty queue, sleep/wake, yielding handler, reply and caller continuation passed");
}
