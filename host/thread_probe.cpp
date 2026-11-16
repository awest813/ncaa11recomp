// Developer diagnostic: exercise the native EE/VU/render workers without a
// window, presentation, device audio or pacing. This does not qualify live FPS.
#include "ps2/system.hpp"
#include "gs/gs.hpp"
#include <atomic>
#include <charconv>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <thread>
#include <vector>
#include <string>

void register_generated_code();
void register_generated_vu();

int main(int argc, char **argv) {
    std::uint64_t fields = 0;
    if (argc != 6) {
        std::fprintf(stderr, "usage: ps2threadprobe <elf> <iso> <card> <raw-state|-> <fields greater than 60>\n");
        return 1;
    }
    const auto parsed = std::from_chars(argv[5], argv[5] + std::strlen(argv[5]), fields);
    if (parsed.ec != std::errc{} || *parsed.ptr || fields <= 60) return 1;
    ps2::g_options.disc_path = argv[2]; ps2::g_options.memcard_path = argv[3];
    ps2::g_options.pal = false; ps2::g_options.rate_forced = true;
    ps2::set_widescreen(true);
    register_generated_code(); register_generated_vu();
    ps2::init_graphics(); ps2::start_render_thread();
    const bool vu_worker = !std::getenv("PS2_NO_VU_THREAD");
    if (vu_worker) { ps2::start_vu_thread(); std::thread(ps2::run_vu_thread).detach(); }
    std::atomic<bool> done{false};
    int result = 0;
    std::uint64_t initial = 0, final = 0, rendered = 0;
    std::chrono::steady_clock::time_point start{}, stop{};
    std::thread emulation([&] {
        std::uint32_t entry = 0;
        if (!ps2::load_elf(argv[1], entry)) result = 1;
        else {
            ps2::boot(entry, {std::string(argv[1])});
            if (std::strcmp(argv[4], "-") && !ps2::load_state(argv[4])) result = 1;
            else {
                initial = ps2::frame_count();
                ps2::g_options.max_frames = initial + fields;
                if (const char *save = std::getenv("PS2_THREAD_PROBE_STATE")) {
                    ps2::g_options.save_state_path = save;
                    ps2::g_options.save_state_frame = initial + fields - 60;
                }
                ps2::g_options.on_vblank = [&] {
                    ps2::post_present();
                };
                result = ps2::run();
                final = ps2::frame_count();
            }
        }
        ps2::flush_vu_thread();
        done.store(true, std::memory_order_release); ps2::wake_render_thread();
    });
    const auto observed_present = [&] {
        ++rendered;
        // Include completed GPU work, not merely submission throughput.
        // There is no per-field fence/readback inside the timed interval.
        if (rendered == 60) { ps2::gs::flush_and_wait(); start = std::chrono::steady_clock::now(); }
        if (rendered == fields) { ps2::gs::flush_and_wait(); stop = std::chrono::steady_clock::now(); }
    };
    while (!done.load(std::memory_order_acquire))
        if (ps2::render_pending(false, {}, observed_present, 8.0) == ps2::Rendered::idle) ps2::wait_render_work(4);
    emulation.join();
    while (ps2::render_pending(false, {}, observed_present, 8.0) != ps2::Rendered::idle) {}
    const bool completed = result == 0 && final == initial + fields && rendered == fields && stop > start;
    const double elapsed_ms = completed ? std::chrono::duration<double, std::milli>(stop - start).count() : 0;
    const double per_field = completed ? elapsed_ms / static_cast<double>(fields - 60) : 0;
    std::fprintf(stderr, "[threadprobe] completed %d initial %llu final %llu timed_fields %llu ms_per_field %.6f vu_worker %d emu_wait_ms %.3f vu_wait_ms %.3f render_wait_ms %.3f\n",
                 completed, static_cast<unsigned long long>(initial), static_cast<unsigned long long>(final),
                 static_cast<unsigned long long>(fields - 60), per_field, vu_worker,
                 ps2::thread_waited_ms(0), ps2::thread_waited_ms(1), ps2::thread_waited_ms(2));
    std::fflush(nullptr);
    // The VU worker has the same process-lifetime ownership as the SDL player.
    std::_Exit(completed ? result : 1);
}
