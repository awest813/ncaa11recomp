#include "iop/iop.hpp"
#include "iop/spu2.hpp"
#include "spu2_status_sequence.hpp"
#include <cstdio>

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    auto *out = std::fopen(argv[1], "w"); if (!out) return 3;
    using namespace ps2::iop;
    reset();
    for (unsigned n = 0; n < 2048; ++n) ram_ptr(0x10000)[n] = static_cast<unsigned char>(n * 13);
    unsigned now = 0;
    spu2_status_sequence(
        [](unsigned a, unsigned v) { spu2::write(a,v,2); },
        [](unsigned a) { return spu2::read(a,2); },
        [](unsigned c, unsigned n) { spu2::dma(c,0x10000,n,true,-1); },
        [&](unsigned clock) { run((clock-now)*8ull); now=clock; },
        [&](unsigned clock, unsigned core, unsigned value) { std::fprintf(out,"%u,%u,%u\n",clock,core,value); });
    std::fclose(out);
}
