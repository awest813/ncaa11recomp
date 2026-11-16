#pragma once
#include <array>
#include <cstdint>

namespace ps2::iop::spu2 {
// Hardware resampling coefficients documented by nocash/PSX-SPX:
// https://psx-spx.consoledev.net/soundprocessingunitspu/#reverb-buffer-resampling
inline constexpr std::array<std::int16_t, 39> kReverbFir = {
    -1, 0, 2, 0, -10, 0, 35, 0, -103, 0, 266, 0, -616, 0,
    1332, 0, -2960, 0, 10246, 16384, 10246, 0, -2960, 0, 1332,
    0, -616, 0, 266, 0, -103, 0, 35, 0, -10, 0, 2, 0, -1
};
struct ReverbState {
    std::uint16_t coefficients[10] = {};
    std::int16_t input[2][64] = {}, output[2][64] = {};
    std::uint32_t cursor = 0;
};
static_assert(sizeof(ReverbState) == 536, "stable reverb snapshot layout");
}
