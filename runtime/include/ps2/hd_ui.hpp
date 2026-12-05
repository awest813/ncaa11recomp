#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace ps2::hd_ui {

void use_iso(std::string path);
bool requested();
std::vector<std::uint32_t> load();
#ifdef __EMSCRIPTEN__
bool write_staged_ui();
#endif

}
