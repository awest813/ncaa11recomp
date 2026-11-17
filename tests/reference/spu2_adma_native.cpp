#include "iop/iop.hpp"
#include "iop/spu2.hpp"
#include <cstdio>
#include <cstdlib>
#include <initializer_list>

int main(int argc, char **argv) {
    if (argc != 4) return 2;
    const unsigned core = std::strtoul(argv[2], nullptr, 10);
    const unsigned phase = std::strtoul(argv[3], nullptr, 10);
    if (core > 1 || phase >= 512) return 2;
    using namespace ps2::iop;
    reset();
    auto *file = std::fopen(argv[1], "wb"); if (!file) return 3;
    unsigned frames = 0;
    spu2::set_sink([&](const short *p, std::size_t n) { std::fwrite(p, 4, n, file); frames += n; });
    const auto write = [](unsigned a, unsigned v) { spu2::write(a, v, 2); };
    for (unsigned c = 0; c < 2; ++c) {
        write(c * 0x400 + 0x198, c ? 0xFFC : 0xFF0);
        for (unsigned reg : {0u, 2u}) write(0x760 + c * 0x28 + reg, 0x3FFF);
        for (unsigned reg : {8u, 10u, 12u, 14u}) write(0x760 + c * 0x28 + reg, 0x7FFF);
    }
    for (unsigned n = 0; n < 0x400; ++n) spu2::ram()[n] = 0x6000 ^ (n * 17);
    auto *input = reinterpret_cast<short *>(ram_ptr(0x10000));
    for (unsigned chunk = 0; chunk < 2; ++chunk) for (unsigned side = 0; side < 2; ++side)
        for (unsigned n = 0; n < 256; ++n)
            input[chunk * 512 + side * 256 + n] = static_cast<short>(int((n * 137 + chunk * 701 + side * 1999) % 30000) - 15000);
    const unsigned start = phase * 768 + 1;
    run(start * 8ull);
    write(core * 0x400 + 0x1B0, 1u << core);
    spu2::dma(core, 0x10000, 512, true, -1);
    run((1024 * 768 + 1 - start) * 8ull);
    spu2::set_sink({}); std::fclose(file);
    const char *path = std::getenv("SPU2_REFERENCE_RAM"); if (!path) return 4;
    file = std::fopen(path, "wb"); if (!file) return 3;
    std::fwrite(spu2::ram(), 2, 0x2800, file); std::fclose(file);
    return frames == 1024 ? 0 : 5;
}
