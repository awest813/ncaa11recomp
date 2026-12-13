#include "gs/gpu/pass_timer.hpp"

int main() {
    ps2::gs::gpu::PassTimer timer;
    timer.submit(false, false);
    if (timer.milliseconds() != 0) return 1;
    timer.submit(false, true);
    timer.resolve(100, 8000100);
    for (int i = 0; i < 20; ++i) timer.submit(false, false);
    if (timer.milliseconds() != 168) return 2;
    timer.submit(true, true);
    timer.submit(false, false);
    timer.resolve(0, 1000000);
    timer.submit(true, false);
    if (timer.milliseconds() != 178) return 3;
    // A much cheaper timestamp must not reprice the previous heavy scene.
    timer.submit(false, true);
    timer.resolve(1000, 1000);
    if (timer.milliseconds() != 178) return 4;
    timer.submit(false, false);
    if (timer.milliseconds() != 185) return 5;
    timer.submit(true, true);
    timer.resolve(999, 1);
    timer.submit(true, false);
    if (timer.milliseconds() != 186) return 6;
}
