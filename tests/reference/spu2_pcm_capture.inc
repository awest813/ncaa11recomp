// Raw DAC boundary only: leave the independent DSP, register and DMA code intact.
#include "pcsx2/SPU2/spu2.h"
#include "pcsx2/SPU2/defs.h"
#include "pcsx2/R3000A.h"
#include <cstdio>
static std::FILE *reference_pcm;
static unsigned reference_samples;
extern "C" void reference_spu2_sample(int left, int right) {
    const short sample[2] = {static_cast<short>(left),static_cast<short>(right)};
    if (reference_pcm) std::fwrite(sample,sizeof(short),2,reference_pcm);
    ++reference_samples;
}
static int spu2_reference_main(const char *output, unsigned keyon) {
    if (keyon >= 384u * 768u) return 2;
    GSRunner::InitializeConsole();
    if (!GSRunner::InitializeConfig()) return 10;
    GSRunner::SettingsOverride();
    if (!VMManager::Internal::CPUThreadInitialize()) return 11;
    VMManager::ApplySettings();
    psxRegs.cycle=0;
    if (!SPU2::Open()) return 12;
    reference_pcm=std::fopen(output,"wb");
    if (!reference_pcm) return 13;
    const auto write=[](unsigned address,unsigned value){SPU2write(0x1F900000u+address,static_cast<u16>(value));};
    for(unsigned core=0;core<2;++core){
        for(unsigned reg : {0x188u,0x18Cu,0x190u,0x194u}) {write(core*0x400+reg,0xFFFF);write(core*0x400+reg+2,0xFF);}
        write(core*0x400+0x198,core?0xFFC:0xFF0);
        for(unsigned reg : {0u,2u})write(0x760+core*0x28+reg,0x3FFF);
        for(unsigned reg : {8u,10u,12u,14u})write(0x760+core*0x28+reg,0x7FFF);
    }
    _spu2mem[0x4000]=0x0700;
    for(unsigned i=1;i<8;++i)_spu2mem[0x4000+i]=0x7777;
    write(0,0x3FFF);write(2,0x2000);write(4,0x1000);write(6,0x00FF);write(8,0x1FC0);write(0x1C0,0);write(0x1C2,0x4000);
    psxRegs.cycle=keyon;write(0x1A0,1);
    for(unsigned sample=keyon/768+1;sample<=384;++sample){psxRegs.cycle=sample*768;TimeUpdate(psxRegs.cycle);}
    if (const char *path=std::getenv("SPU2_REFERENCE_RAM")) {
        auto *ram=std::fopen(path,"wb"); if(!ram) return 15;
        std::fwrite(_spu2mem,sizeof(short),0x2000,ram); std::fclose(ram);
    }
    std::fclose(reference_pcm);reference_pcm=nullptr;
    std::printf("independent SPU2 samples %u keyon IOP cycle %u\n",reference_samples,keyon);
    SPU2::Close();VMManager::Internal::CPUThreadShutdown();
    return reference_samples==384?0:14;
}
