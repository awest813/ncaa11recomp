#include "ps2/memory.hpp"
#include "ps2/system.hpp"
#include <cstdlib>
#include <string>

int main(int argc, char **argv) {
    using namespace ps2;
    if (argc != 2) return 2;
    const std::string mode = argv[1];
    setenv("PS2_GS", "cpu", 1);
    setenv("PS2_INTERP", mode == "missing" ? "0" : "1", 1);
    g_options.max_frames = 2;
    if (mode == "save-failure") {
        g_options.save_state_frame = 1;
        g_options.save_state_path = "/dev/null/ps2-state"; // A character device cannot be a directory.
    }
    const unsigned syscall = mode == "exit" ? 0x04 : mode == "exec" ? 0x06 : 0x23;
    st32(0x10000, 0x24030000 | syscall);
    st32(0x10004, 0x0000000C);
    st32(0x10008, 0x24021234); // Must never execute after Exit/Exec.
    st32(0x1000C, 0x1000FFFF); // Backward-branch preemption bounds an unwind regression.
    st32(0x10010, 0);
    boot(0x10000, {});
    if (mode == "close") halt("window closed", HaltStatus::success);
    else if (mode == "failure-then-success") {
        halt("synthetic failure");
        halt("frame limit reached", HaltStatus::success);
    } else if (mode == "success-then-failure") {
        halt("frame limit reached", HaltStatus::success);
        halt("synthetic failure");
    } else if (mode != "missing" && mode != "exit" && mode != "exec" && mode != "limit" && mode != "save-failure") return 2;
    const int result = run();
    if ((mode == "exit" || mode == "exec") && g_cpu.r[2].w[0] == 0x1234) return 3;
    return result;
}
