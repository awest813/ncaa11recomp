#include "gs/gs.hpp"
#include "gs/gif.hpp"
#include "gs/queue.hpp"

#include <array>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <thread>
#include <vector>

namespace {
using ps2::Reg128;
using Pixels = std::array<std::uint32_t, 4>;

void transfer(bool read, const Pixels &pixels = {}) {
    std::vector<Reg128> packet(5);
    packet[0].d[0] = 4ull | (1ull << 15) | (1ull << 60);
    packet[0].d[1] = 0xE;
    const std::uint64_t buf = read ? 0x20ull | (1ull << 16) : (0x20ull << 32) | (1ull << 48);
    const std::array<std::uint64_t, 4> values{buf, 0, 4ull | (1ull << 32), read ? 1ull : 0ull};
    for (unsigned i = 0; i < values.size(); ++i) {
        packet[i + 1].d[0] = values[i];
        packet[i + 1].d[1] = 0x50 + i;
    }
    if (!read) {
        packet.resize(7);
        packet[5].d[0] = 1ull | (1ull << 15) | (2ull << 58);
        for (unsigned i = 0; i < pixels.size(); ++i) packet[6].w[i] = pixels[i];
    }
    ps2::gif::transfer(3, reinterpret_cast<const std::uint8_t *>(packet.data()), packet.size());
}
}

int main() {
    // Exercise the actual queued GIF/readback path, without needing an adapter.
    setenv("PS2_GS", "cpu", 1);
    ps2::gs::reset();
    ps2::gif::reset();
    ps2::gs::start_thread();
    // A device fence requested by emulation must wait for renderer service,
    // even with the CPU backend. A direct worker GPU call breaks WebGPU's
    // per-thread handle registry and also fails to drain queued GIF work.
    std::atomic<bool> fence_returned{false};
    std::jthread fence([&] {
        ps2::gs::flush_and_wait();
        fence_returned.store(true);
    });
    ps2::gs::queue::Header header{};
    const std::uint8_t *payload = nullptr;
    while (!fence_returned.load() && !ps2::gs::queue::render().peek(header, payload))
        std::this_thread::yield();
    const bool returned_without_render = fence_returned.load();
    while (!fence_returned.load()) {
        ps2::gs::render_pending([](const auto &) {}, 10);
        std::this_thread::yield();
    }
    fence.join();
    ps2::gs::queue::role() = ps2::gs::queue::Role::Emulation;
    if (returned_without_render) {
        std::fprintf(stderr, "GPU fence returned before renderer service\n");
        return 1;
    }
    std::jthread render([](std::stop_token stop) {
        while (!stop.stop_requested()) {
            ps2::gs::render_pending([](const auto &) {}, 10);
            std::this_thread::yield();
        }
    });
    const Pixels first{0x80112233, 0x80445566, 0x80778899, 0x80AABBCC};
    const Pixels second{0x8099AABB, 0x80667788, 0x80334455, 0x80001122};
    unsigned failures = 0;
    for (const auto &expected : {first, second, first}) {
        transfer(false, expected);
        transfer(true);
        Pixels actual{};
        ps2::gs::read_image(reinterpret_cast<std::uint8_t *>(actual.data()), 1);
        if (actual != expected) {
            std::fprintf(stderr, "Repeated GS read returned %08X instead of current VRAM %08X\n", actual[0], expected[0]);
            ++failures;
        }
    }
    render.request_stop();
    render.join();
    // A queued presentation keeps the entire guest field number even when
    // the emulation clock has already moved on by the time it is consumed.
    const auto regs = ps2::gs::display_regs();
    constexpr std::uint64_t expected_field = 0x100000012ull;
    ps2::gs::queue::render().post(ps2::gs::queue::kPresent, 0x12, 1, &regs, sizeof regs);
    std::uint64_t field = 0;
    if (ps2::gs::render_pending([](const auto &) {}, 10, &field) != ps2::Rendered::presented || field != expected_field) {
        std::fprintf(stderr, "Queued GS presentation lost its field number\n");
        ++failures;
    }
    if (failures) return 1;
    std::puts("Queued GS readback follows changed VRAM at identical transfer coordinates");
}
