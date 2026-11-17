#include "pcsx2/IopHw.h"
static int spu2_adma_reference_main(const char *output, unsigned core, unsigned phase) {
    if (core > 1 || phase >= 512) return 2;
    GSRunner::InitializeConsole();
    if (!GSRunner::InitializeConfig()) return 10;
    GSRunner::SettingsOverride();
    if (!VMManager::Internal::CPUThreadInitialize()) return 11;
    VMManager::ApplySettings(); psxRegs.cycle = 0;
    if (!SPU2::Open()) { VMManager::Internal::CPUThreadShutdown(); return 12; }
    reference_samples = 0; reference_pcm = std::fopen(output, "wb");
    if (!reference_pcm) { SPU2::Close(); VMManager::Internal::CPUThreadShutdown(); return 13; }
    const auto write = [](unsigned a, unsigned v) { SPU2write(0x1F900000u + a, static_cast<u16>(v)); };
    for (unsigned c = 0; c < 2; ++c) {
        write(c * 0x400 + 0x198, c ? 0xFFC : 0xFF0);
        for (unsigned reg : {0u, 2u}) write(0x760 + c * 0x28 + reg, 0x3FFF);
        for (unsigned reg : {8u, 10u, 12u, 14u}) write(0x760 + c * 0x28 + reg, 0x7FFF);
    }
    for (unsigned n = 0; n < 0x400; ++n) _spu2mem[n] = 0x6000 ^ (n * 17);
    std::array<u16, 1024> input;
    for (unsigned chunk = 0; chunk < 2; ++chunk) for (unsigned side = 0; side < 2; ++side)
        for (unsigned n = 0; n < 256; ++n)
            input[chunk * 512 + side * 256 + n] = static_cast<u16>(int((n * 137 + chunk * 701 + side * 1999) % 30000) - 15000);
    const unsigned start = phase * 768 + 1;
    for (unsigned n = 1; n <= phase; ++n) { psxRegs.cycle = n * 768; TimeUpdate(psxRegs.cycle); }
    psxRegs.cycle = start; write(core * 0x400 + 0x1B0, 1u << core);
    if (!core) { HW_DMA4_MADR = 0x10000; HW_DMA4_TADR = 0x10800; HW_DMA4_CHCR = 0x01000201; SPU2writeDMA4Mem(input.data(), input.size()); }
    else { HW_DMA7_MADR = 0x10000; HW_DMA7_TADR = 0x10800; HW_DMA7_CHCR = 0x01000201; SPU2writeDMA7Mem(input.data(), input.size()); }
    for (unsigned n = phase + 1; n <= 1024; ++n) { psxRegs.cycle = n * 768; TimeUpdate(psxRegs.cycle); }
    std::fclose(reference_pcm); reference_pcm = nullptr;
    const char *path = std::getenv("SPU2_REFERENCE_RAM");
    auto *ram = path ? std::fopen(path, "wb") : nullptr;
    if (ram) { std::fwrite(_spu2mem, 2, 0x2800, ram); std::fclose(ram); }
    SPU2::Close(); VMManager::Internal::CPUThreadShutdown();
    return ram && reference_samples == 1024 ? 0 : 14;
}
