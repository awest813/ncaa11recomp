#include "iop/sio2.hpp"
#include "ps2/memory.hpp"
#include "ps2/system.hpp"

#include <array>
#include <cstdio>
#include <cstdlib>
#include <initializer_list>
#include <vector>

namespace {
int failures = 0;
void check(bool ok, const char *message) {
    if (!ok) { std::fprintf(stderr, "FAIL at field %llu: %s\n", static_cast<unsigned long long>(ps2::frame_count()), message); ++failures; }
}
std::vector<unsigned char> request(std::initializer_list<unsigned char> bytes) {
    using namespace ps2::iop::sio2;
    write(0x1F808268, 0xC);
    write(0x1F808200, (bytes.size() << 8) | (9u << 18));
    for (auto b : bytes) write(0x1F808260, b);
    std::vector<unsigned char> reply(9);
    for (auto &b : reply) b = read(0x1F808264);
    return reply;
}
}

int main() {
    using namespace ps2;
    setenv("PS2_GS", "cpu", 1);
    setenv("PS2_INTERP", "1", 1);
    g_options.max_frames = 12;
    Press move{}; check(parse_press("2:lup+cross:6", move), "parse left-stick/button hold");
    AxisPress hit{}, override_y{};
    check(parse_axis("4:ry:240:2", hit), "parse independent right stick");
    check(parse_axis("6:ly:64:1", override_y), "parse explicit left-stick override");
    g_options.presses = {move};
    g_options.axis_presses = {hit, override_y};
    unsigned observed = 0;
    g_options.on_vblank = [&] {
        const auto frame = frame_count();
        if (frame == 1) {
            request({1, 0x43, 0, 1, 0});
            request({1, 0x44, 0, 1, 3});
            request({1, 0x43, 0, 0, 0});
        }
        const auto reply = request({1, 0x42, 0, 0, 0});
        check(reply[1] == 0x73, "real analog SIO2 reply");
        const bool held = frame >= 2 && frame < 8;
        const auto expected_y = frame == 6 ? 64 : held ? 0 : frame >= 9 ? 23 : 128;
        check(reply[8] == expected_y, "left-stick hold survives right-stick scheduling and releases");
        check(reply[6] == (frame == 4 || frame == 5 ? 240 : frame >= 9 ? 21 : 128), "right-stick timing and release");
        check(reply[7] == (frame >= 9 ? 22 : 128), "independent left horizontal component");
        check(reply[4] == (held ? 0xBF : frame >= 9 ? 0xDF : 0xFF), "button hold, release and live handoff");
        if (frame == 8) {
            iop::sio2::set_buttons(0, 1u << 13);
            for (int axis = 0; axis < 4; ++axis) iop::sio2::set_axis(0, axis, 20 + axis);
        }
        ++observed;
    };
    // A synthetic guest exits its only thread; the normal vblank event loop
    // continues, publishing scheduled inputs before the callback polls SIO2.
    st32(0x10000, 0x24030023); // addiu v1, zero, ExitThread
    st32(0x10004, 0x0000000C); // syscall
    boot(0x10000, {});
    run();
    check(observed == 12 && halt_reason() == "frame limit reached", "all scheduled fields executed");
    if (failures) return 1;
    std::puts("Scripted buttons, both sticks, explicit overrides and live handoff passed through SIO2");
}
