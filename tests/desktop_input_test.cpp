#include "window_input.hpp"
#include "iop/sio2.hpp"
#include "ps2/state.hpp"

#include <array>
#include <cstdio>
#include <cstring>
#include <vector>

namespace {
int failures = 0;
void check(bool ok, const char *message) {
    if (!ok) { std::fprintf(stderr, "FAIL: %s\n", message); ++failures; }
}
struct Memory : ps2::state::Stream {
    std::vector<unsigned char> data;
    std::size_t cursor = 0;
    explicit Memory(bool save) : Stream(save) { set_version(12); }
    void bytes(void *value, std::size_t size) override {
        if (saving()) {
            const auto *p = static_cast<unsigned char *>(value);
            data.insert(data.end(), p, p + size);
        } else {
            if (cursor + size > data.size()) throw std::runtime_error("short input state");
            std::memcpy(value, data.data() + cursor, size);
            cursor += size;
        }
    }
};
std::vector<unsigned char> request(int port, std::initializer_list<unsigned> bytes, unsigned size = 9) {
    using namespace ps2::iop::sio2;
    write(0x1F808268, 0xC);
    write(0x1F808200, port | (bytes.size() << 8) | (size << 18));
    for (auto b : bytes) write(0x1F808260, b);
    std::vector<unsigned char> reply(size);
    for (auto &b : reply) b = read(0x1F808264);
    return reply;
}
void analog(int port) {
    request(port, {1, 0x43, 0, 1, 0});
    request(port, {1, 0x44, 0, 1, 3});
    request(port, {1, 0x43, 0, 0, 0});
}
}

int main() {
    using namespace ps2;
    using namespace desktop_input;
    iop::sio2::reset();
    std::array<Uint8, SDL_NUM_SCANCODES> keys{};
    keys[SDL_SCANCODE_T] = keys[SDL_SCANCODE_R] = 1;
    keys[SDL_SCANCODE_3] = keys[SDL_SCANCODE_4] = 1;
    keys[SDL_SCANCODE_I] = keys[SDL_SCANCODE_L] = 1;
    publish(sample(keys, nullptr, true), 0, {}, 0);
    analog(0);
    auto reply = request(0, {1, 0x42, 0});
    check(reply[3] == 0xF9 && reply[5] == 0 && reply[6] == 0 && reply[7] == 255 && reply[8] == 0,
          "both keyboard sticks and L3/R3 reach real SIO2 replies");
    Memory saved(true); iop::sio2::state(saved);
    keys.fill(0);
    keys[SDL_SCANCODE_KP_6] = keys[SDL_SCANCODE_KP_2] = 1;
    publish(sample(keys, nullptr, true), 0, {}, 1);
    reply = request(0, {1, 0x42, 0});
    check(reply[3] == 255 && reply[5] == 255 && reply[6] == 255 && reply[7] == 128 && reply[8] == 128,
          "numpad right stick releases other keyboard controls");
    const auto neutral = sample({}, nullptr, false);
    publish(neutral, 0, {}, 2);
    Memory restore(false); restore.data = saved.data; iop::sio2::state(restore);
    publish(neutral, 0, {}, 3);
    reply = request(0, {1, 0x42, 0});
    check(reply[3] == 255 && reply[5] == 128 && reply[8] == 128,
          "unchanged neutral input replaces held controls restored from snapshot");
    const auto held = Sample{kCross, 10, 20, 30, 40};
    publish(held, 0, {}, 4);
    iop::sio2::reset(); analog(0);
    publish(held, 0, {}, 5);
    reply = request(0, {1, 0x42, 0});
    check(reply[4] == 0xBF && reply[5] == 10 && reply[8] == 40,
          "unchanged held input is republished after IOP reset");
    Options options;
    options.presses.push_back({}); options.presses.back().frame = 2; options.presses.back().frames = 4;
    options.axis_presses.push_back({7, 3, 0, 99});
    const auto script = script_window(options);
    check(script.present && script.through == 10, "button and axis scripts reserve through final release");
    publish(neutral, 0, script, 10);
    check(request(0, {1, 0x42, 0})[4] == 0xBF, "live polling leaves scripted player one alone");
    publish(neutral, 0, script, 11);
    check(request(0, {1, 0x42, 0})[4] == 255, "unchanged live controls take over immediately after script release");
    for (auto &press : options.presses) press.frame += 19320;
    for (auto &press : options.axis_presses) press.frame += 19320;
    const auto resumed = script_window(options);
    check(resumed.owns(0, 19330) && !resumed.owns(0, 19331), "snapshot-relative scripts reserve rebased fields through final release");
    set_pad_connected(1, true); analog(1);
    publish(held, 1, script, 5);
    check(request(1, {1, 0x42, 0})[4] == 0xBF, "player two remains live during player one script");

    // A real SDL virtual device exercises controller merging without a window,
    // physical hardware, or synthetic substitutions for SDL controller APIs.
    check(SDL_Init(SDL_INIT_GAMECONTROLLER) == 0, "SDL controller subsystem initializes");
    SDL_VirtualJoystickDesc desc{};
    desc.version = SDL_VIRTUAL_JOYSTICK_DESC_VERSION;
    desc.type = SDL_JOYSTICK_TYPE_GAMECONTROLLER;
    desc.naxes = SDL_CONTROLLER_AXIS_MAX; desc.nbuttons = SDL_CONTROLLER_BUTTON_MAX;
    desc.axis_mask = (1u << SDL_CONTROLLER_AXIS_MAX) - 1;
    desc.button_mask = (1u << SDL_CONTROLLER_BUTTON_MAX) - 1;
    const int device = SDL_JoystickAttachVirtualEx(&desc);
    SDL_GameController *pad = device >= 0 ? SDL_GameControllerOpen(device) : nullptr;
    check(pad != nullptr, "virtual SDL game controller opens");
    if (pad) {
        auto *joystick = SDL_GameControllerGetJoystick(pad);
        SDL_JoystickSetVirtualAxis(joystick, SDL_CONTROLLER_AXIS_RIGHTX, 32767);
        SDL_JoystickSetVirtualAxis(joystick, SDL_CONTROLLER_AXIS_RIGHTY, -32768);
        SDL_JoystickSetVirtualAxis(joystick, SDL_CONTROLLER_AXIS_TRIGGERLEFT, 16384);
        SDL_JoystickSetVirtualButton(joystick, SDL_CONTROLLER_BUTTON_A, 1);
        SDL_GameControllerUpdate();
        keys.fill(0); keys[SDL_SCANCODE_R] = 1; keys[SDL_SCANCODE_G] = 1;
        auto combined = sample(keys, pad, true);
        check(combined.rx == 0 && combined.ry == 255 && (combined.buttons & kCross),
              "keyboard right stick takes precedence while controller buttons merge");
        auto controller = sample({}, pad, true);
        check(controller.rx == 255 && controller.ry == 0 && (controller.buttons & kL2) && controller.l2 > 0 && controller.l2 < 255,
              "SDL right stick and analog trigger pressure are retained");
        publish(controller, 1, {}, 11);
        request(1, {1, 0x4F, 0, 255, 255, 3});
        reply = request(1, {1, 0x42, 0}, 21);
        check(reply[5] == 255 && reply[6] == 0 && reply[19] == controller.l2,
              "virtual controller sticks and pressure reach player two SIO2 packet");
        auto unfocused = sample(keys, pad, false);
        check(unfocused.buttons == 0 && unfocused.rx == 128 && unfocused.ry == 128,
              "focus loss releases keyboard and controller input");
        SDL_GameControllerClose(pad);
    }
    if (device >= 0) SDL_JoystickDetachVirtual(device);
    SDL_Quit();
    if (failures) return 1;
    std::puts("Desktop keyboard/controller merging, focus, scripts, snapshot and reset refresh passed through SIO2");
}
