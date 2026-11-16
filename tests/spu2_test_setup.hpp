#pragma once
#include "iop/spu2.hpp"
#include <initializer_list>

// Explicit SDK-style mixer setup for tests interested in another SPU feature.
// Reset does not implicitly connect an unprogrammed voice to the DAC.
inline void connect_spu_test_mixer() {
    using ps2::iop::spu2::write;
    for (unsigned core = 0; core < 2; ++core) {
        for (unsigned reg : {0x188u, 0x18Cu, 0x190u, 0x194u}) {
            write(core * 0x400 + reg, 0xFFFF, 2);
            write(core * 0x400 + reg + 2, 0xFF, 2);
        }
        write(core * 0x400 + 0x198, core ? 0xFFC : 0xFF0, 2);
    }
}
