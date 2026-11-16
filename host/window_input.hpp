#pragma once

#include "ps2/system.hpp"
#include <SDL.h>
#include <algorithm>
#include <cstdint>
#include <limits>
#include <span>

namespace ps2::desktop_input {

enum Button : std::uint16_t {
    kSelect = 1u << 0, kL3 = 1u << 1, kR3 = 1u << 2, kStart = 1u << 3,
    kUp = 1u << 4, kRight = 1u << 5, kDown = 1u << 6, kLeft = 1u << 7,
    kL2 = 1u << 8, kR2 = 1u << 9, kL1 = 1u << 10, kR1 = 1u << 11,
    kTriangle = 1u << 12, kCircle = 1u << 13, kCross = 1u << 14, kSquare = 1u << 15,
};

struct KeyBinding {
    SDL_Scancode key;
    std::uint16_t button;
};

constexpr KeyBinding kKeys[] = {
    {SDL_SCANCODE_UP, kUp},         {SDL_SCANCODE_DOWN, kDown},     {SDL_SCANCODE_LEFT, kLeft},
    {SDL_SCANCODE_RIGHT, kRight},   {SDL_SCANCODE_Z, kCross},       {SDL_SCANCODE_X, kCircle},
    {SDL_SCANCODE_A, kSquare},      {SDL_SCANCODE_S, kTriangle},    {SDL_SCANCODE_Q, kL1},
    {SDL_SCANCODE_W, kR1},          {SDL_SCANCODE_1, kL2},          {SDL_SCANCODE_2, kR2},
    {SDL_SCANCODE_3, kL3},         {SDL_SCANCODE_4, kR3},
    {SDL_SCANCODE_RETURN, kStart},  {SDL_SCANCODE_BACKSPACE, kSelect},
};

struct PadBinding {
    SDL_GameControllerButton button;
    std::uint16_t mask;
};

constexpr PadBinding kPadButtons[] = {
    {SDL_CONTROLLER_BUTTON_A, kCross},          {SDL_CONTROLLER_BUTTON_B, kCircle},
    {SDL_CONTROLLER_BUTTON_X, kSquare},         {SDL_CONTROLLER_BUTTON_Y, kTriangle},
    {SDL_CONTROLLER_BUTTON_LEFTSHOULDER, kL1},  {SDL_CONTROLLER_BUTTON_RIGHTSHOULDER, kR1},
    {SDL_CONTROLLER_BUTTON_LEFTSTICK, kL3},     {SDL_CONTROLLER_BUTTON_RIGHTSTICK, kR3},
    {SDL_CONTROLLER_BUTTON_BACK, kSelect},      {SDL_CONTROLLER_BUTTON_START, kStart},
    {SDL_CONTROLLER_BUTTON_DPAD_UP, kUp},       {SDL_CONTROLLER_BUTTON_DPAD_DOWN, kDown},
    {SDL_CONTROLLER_BUTTON_DPAD_LEFT, kLeft},   {SDL_CONTROLLER_BUTTON_DPAD_RIGHT, kRight},
};

struct Sample {
    std::uint16_t buttons = 0;
    std::uint8_t rx = 128, ry = 128, lx = 128, ly = 128, l2 = 255, r2 = 255;
};

inline std::uint8_t axis(SDL_GameController *pad, SDL_GameControllerAxis a) {
    const int v = SDL_GameControllerGetAxis(pad, a);
    return static_cast<std::uint8_t>(std::clamp((v + 32768) >> 8, 0, 255));
}

inline Sample sample(std::span<const Uint8> keys, SDL_GameController *pad, bool focused) {
    if (!focused) return {};
    const auto down = [&](SDL_Scancode key) { return static_cast<std::size_t>(key) < keys.size() && keys[key]; };
    std::uint16_t pressed = 0;
    std::uint8_t l2 = 0xFF, r2 = 0xFF;
    std::uint8_t lx = 0x80, ly = 0x80, rx = 0x80, ry = 0x80;
    if (!keys.empty()) {
        for (const KeyBinding &b : kKeys)
            if (down(b.key)) pressed |= b.button;
        if (down(SDL_SCANCODE_J)) lx = 0x00;
        if (down(SDL_SCANCODE_L)) lx = 0xFF;
        if (down(SDL_SCANCODE_I)) ly = 0x00;
        if (down(SDL_SCANCODE_K)) ly = 0xFF;
        if (down(SDL_SCANCODE_R) || down(SDL_SCANCODE_KP_4)) rx = 0x00;
        if (down(SDL_SCANCODE_Y) || down(SDL_SCANCODE_KP_6)) rx = 0xFF;
        if (down(SDL_SCANCODE_T) || down(SDL_SCANCODE_KP_8)) ry = 0x00;
        if (down(SDL_SCANCODE_G) || down(SDL_SCANCODE_KP_2)) ry = 0xFF;
    }
    if (pad) {
        for (const PadBinding &b : kPadButtons)
            if (SDL_GameControllerGetButton(pad, b.button)) pressed |= b.mask;
        const auto trigger = [&](SDL_GameControllerAxis a, std::uint16_t bit, std::uint8_t &pressure) {
            const int v = SDL_GameControllerGetAxis(pad, a);
            if (v <= 2000 || (pressed & bit)) return;
            pressed |= bit;
            pressure = static_cast<std::uint8_t>(std::max(1, v * 255 / 32767));
        };
        trigger(SDL_CONTROLLER_AXIS_TRIGGERLEFT, kL2, l2);
        trigger(SDL_CONTROLLER_AXIS_TRIGGERRIGHT, kR2, r2);
        if (lx == 0x80) lx = axis(pad, SDL_CONTROLLER_AXIS_LEFTX);
        if (ly == 0x80) ly = axis(pad, SDL_CONTROLLER_AXIS_LEFTY);
        if (rx == 0x80) rx = axis(pad, SDL_CONTROLLER_AXIS_RIGHTX);
        if (ry == 0x80) ry = axis(pad, SDL_CONTROLLER_AXIS_RIGHTY);
    }
    return {pressed, rx, ry, lx, ly, l2, r2};
}

struct ScriptWindow {
    bool present = false;
    std::uint64_t through = 0;
    bool owns(int port, std::uint64_t field) const { return port == 0 && present && field <= through; }
};

// Compute after snapshot rebasing, before executing guest fields.
inline ScriptWindow script_window(const Options &options) {
    ScriptWindow result;
    const auto include = [&](std::uint64_t frame, std::uint32_t duration) {
        result.present = true;
        const auto end = frame > std::numeric_limits<std::uint64_t>::max() - duration
            ? std::numeric_limits<std::uint64_t>::max() : frame + duration;
        result.through = std::max(result.through, end);
    };
    for (const auto &press : options.presses) include(press.frame, press.frames);
    for (const auto &press : options.axis_presses) include(press.frame, press.frames);
    return result;
}

inline void publish(const Sample &s, int port, ScriptWindow script, std::uint64_t field) {
    if (script.owns(port, field)) return;
    // Refresh unchanged controls too: resets/state loads can replace guest input.
    set_pad_pressure(8, s.l2, port);
    set_pad_pressure(9, s.r2, port);
    set_pad_buttons(s.buttons, port);
    set_pad_axis(0, s.rx, port);
    set_pad_axis(1, s.ry, port);
    set_pad_axis(2, s.lx, port);
    set_pad_axis(3, s.ly, port);
}

} // namespace ps2::desktop_input
