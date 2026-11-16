#pragma once

#include <functional>

bool open_window(bool fullscreen);
// Publish script bounds after boot/snapshot loading rebases CLI field numbers.
void window_input_ready();
int run_window(const std::function<int()> &emulate);
