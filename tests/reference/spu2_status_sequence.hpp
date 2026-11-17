#pragma once
// Shared input program only. Expected status values come from independent PCSX2.
template<class Write, class Read, class Dma, class Advance, class Emit>
void spu2_status_sequence(Write write, Read read, Dma dma, Advance advance, Emit emit) {
    unsigned clock = 0;
    for (unsigned core = 0; core < 2; ++core) {
        const auto attr = core * 0x400 + 0x19A;
        const auto check = [&] { emit(clock, core, read(core * 0x400 + 0x344)); };
        const auto wait = [&](unsigned cycles) { clock += cycles; advance(clock); };
        check(); // reset ready
        write(attr, 0); check();
        write(attr, 0x8000);
        for (unsigned n = 0; n < 20; ++n) check(); // reads do not drive status
        write(attr, 0x8010); check();
        write(attr, 0x8000); check();
        write(core * 0x400 + 0x344, 0x100); check();
        write(attr, 0x8010); check();
        write(attr, 0x8000); check();
        write(core * 0x400 + 0x344, 0); check();
        write(attr, 0x8020); check();
        dma(core, 0); check();
        wait(23); check();
        wait(1); check();
        dma(core, 16); check();
        wait(767); check();
        write(attr, 0x8000); check(); // changing mode while busy
        wait(1); check();
        write(attr, 0x8010); check();
        write(attr, 0x8000); check();
        dma(core, 16); check();
        write(attr, 0x8010); check(); // ready and busy may coexist
        wait(767); check();
        wait(1); check();
        write(attr, 0x8000); check();
        write(core * 0x400 + 0x1B0, 1u << core);
        dma(core, 256); check();
        wait(4 * 768); check();
        write(attr, 0x8020); check();
        dma(core, 256); check();
        wait(512 * 768); check();
        write(core * 0x400 + 0x1B0, 0);
        write(attr, 0x8000); check();
    }
}
