#include "gs/queue.hpp"
#include <array>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <future>
#include <thread>

using namespace ps2::gs::queue;
using namespace std::chrono_literals;

bool wake_case(bool post_work) {
    Ring ring; ring.start(256);
    std::promise<void> ready, finished;
    auto started = ready.get_future(), done = finished.get_future();
    bool received = false;
    std::thread consumer([&] {
        ready.set_value();
        ring.wait_for_work(2000);
        Header header{}; const std::uint8_t *payload = nullptr;
        received = ring.peek(header, payload);
        if (received) {
            received = header.type == kVuFence && header.arg0 == 0x12345678;
            ring.pop(header);
        }
        finished.set_value();
    });
    started.wait();
    // Exercise a consumer that has gone idle, rather than only finding work
    // already present when it calls wait_for_work. The timeout is deliberately
    // much larger than normal scheduling jitter; explicit wake also releases
    // the no-message shutdown case.
    std::this_thread::sleep_for(50ms);
    if (post_work) ring.post(kVuFence, 0x12345678, 0, nullptr, 0);
    else ring.wake();
    const bool notified = done.wait_for(500ms) == std::future_status::ready;
    consumer.join();
    if (!notified || received != post_work) {
        std::fprintf(stderr, "queue %s: notification=%d received=%d (consumer fell back to its timeout)\n",
                     post_work ? "ordinary post" : "explicit wake", notified, received);
        return false;
    }
    return true;
}

bool earlier_external_wake_case(bool old_caller) {
    Ring ring; ring.start(256);
    const auto epoch = ring.wake_epoch();
    // Reproduce a device request arriving after service_disc checked its work
    // but before the consumer registered its wait. There is no GS packet.
    ring.wake();
    const auto start = std::chrono::steady_clock::now();
    if (old_caller) ring.wait_for_work(250);
    else ring.wait_for_work(250, epoch);
    const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - start).count();
    Header header{}; const std::uint8_t *payload = nullptr;
    if (ring.peek(header, payload) || ms >= 100) {
        std::fprintf(stderr, "external wake before wait: %lld ms (must return without relying on timeout)\n", static_cast<long long>(ms));
        return false;
    }
    return true;
}

int main(int argc, char **argv) {
    // The control retains the former caller order: it samples the epoch only
    // after external work was checked and a standalone wake has already fired.
    const bool old_caller = argc == 2 && std::strcmp(argv[1], "--lost-wake-control") == 0;
    if (!earlier_external_wake_case(old_caller)) return 1;
    if (!wake_case(true) || !wake_case(false)) return 1;
    Ring ring; ring.start(256);
    bool correct = true;
    constexpr unsigned messages = 4096;
    std::thread consumer([&] {
        role() = Role::Render;
        for (unsigned expected = 0; expected < messages;) {
            Header header{}; const std::uint8_t *payload = nullptr;
            if (!ring.peek(header, payload)) { ring.wait_for_work(2000); continue; }
            std::array<std::uint8_t, 17> wanted{};
            for (unsigned i = 0; i < wanted.size(); ++i) wanted[i] = static_cast<std::uint8_t>(expected * 37 + i);
            if (header.type != kGif || header.arg0 != expected || header.arg1 != ~expected ||
                header.bytes != wanted.size() || std::memcmp(payload, wanted.data(), wanted.size())) correct = false;
            ring.pop(header); ++expected;
        }
    });
    for (unsigned i = 0; i < messages; ++i) {
        std::array<std::uint8_t, 17> payload{};
        for (unsigned j = 0; j < payload.size(); ++j) payload[j] = static_cast<std::uint8_t>(i * 37 + j);
        ring.post(kGif, i, ~i, payload.data(), payload.size());
    }
    consumer.join();
    Header header{}; const std::uint8_t *payload = nullptr;
    if (!correct || ring.peek(header, payload)) { std::fprintf(stderr, "queue lost/corrupted ordered packets across wrap/backpressure\n"); return 1; }
    ring.wait_for_work(2);
    if (ring.peek(header, payload)) return 1;
    std::puts("Earlier device wake, idle post, explicit wake, empty timeout and 4096 ordered wrap/backpressure packets passed");
}
