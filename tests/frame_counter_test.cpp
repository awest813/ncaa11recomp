#include "ps2/memory.hpp"
#include "ps2/system.hpp"

#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <thread>

int main() {
    using namespace ps2;
    setenv("PS2_GS", "cpu", 1);
    setenv("PS2_INTERP", "1", 1);
    const auto path = std::filesystem::temp_directory_path() /
        ("ps2-frame-counter-" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()) + ".state");
    struct Cleanup { std::filesystem::path path; ~Cleanup() { std::error_code ec; std::filesystem::remove(path, ec); } } cleanup{path};
    int failures = 0;
    const auto check = [&](bool value, const char *message) {
        if (!value) { std::fprintf(stderr, "FAIL: %s\n", message); ++failures; }
    };
    g_options.max_frames = 32;
    unsigned callbacks = 0;
    g_options.on_vblank = [&] {
        ++callbacks;
        set_widescreen((callbacks & 1u) != 0);
        check(frame_count() == callbacks && frames_run() == callbacks, "callbacks observe the current field");
    };
    st32(0x10000, 0x24030023); // ExitThread: normal idle vblank loop remains active.
    st32(0x10004, 0x0000000C);
    boot(0x10000, {});
    if (!save_state(path.string())) return 1;
    std::atomic<bool> stop{false}, ready{false};
    bool monotonic = true;
    std::uint64_t polls = 0;
    std::thread observer([&] {
        std::uint64_t prior_a = 0, prior_b = 0;
        ready.store(true);
        while (!stop.load()) {
            const auto a = frame_count(), b = frames_run();
            (void)widescreen();
            if (a < prior_a || b < prior_b || a > 32 || b > 32) monotonic = false;
            prior_a = a; prior_b = b; ++polls;
        }
    });
    while (!ready.load()) std::this_thread::yield();
    run();
    stop.store(true); observer.join();
    check(callbacks == 32 && frame_count() == 32 && frames_run() == 32, "completed field count is published");
    check(monotonic && polls > 0, "concurrent observers see bounded monotonic counts");
    check(load_state(path.string()), "load the initial checkpoint");
    check(frame_count() == 0 && frames_run() == 0, "state load immediately republishes the restored field");
    if (failures) return 1;
    std::puts("Frame counter: concurrent observation, callbacks and checkpoint rewind passed");
}
