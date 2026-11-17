#include "pcsx2/IopHw.h"
#include "spu2_status_sequence.hpp"
static int spu2_status_reference_main(const char *output) {
    GSRunner::InitializeConsole();
    if (!GSRunner::InitializeConfig()) return 10;
    GSRunner::SettingsOverride();
    if (!VMManager::Internal::CPUThreadInitialize()) return 11;
    struct Cleanup { bool spu=false; std::FILE *out=nullptr; ~Cleanup() { if(out)std::fclose(out);if(spu)SPU2::Close();VMManager::Internal::CPUThreadShutdown(); } } cleanup;
    VMManager::ApplySettings(); psxRegs.cycle=0;
    if (!SPU2::Open()) return 12; cleanup.spu=true;
    cleanup.out=std::fopen(output,"w"); if(!cleanup.out)return 13;
    std::array<u16,1024> input;
    auto *bytes=reinterpret_cast<unsigned char *>(input.data());
    for(unsigned n=0;n<2048;++n)bytes[n]=static_cast<unsigned char>(n*13);
    const auto advance=[](unsigned clock) {
        for (;;) {
            auto next=lClocks+768;
            for(const auto &core:Cores)if(core.DMAICounter>0)next=std::min<u64>(next,core.LastClock+static_cast<unsigned>(core.DMAICounter));
            if(next>clock)break;
            psxRegs.cycle=next;TimeUpdate(next);
        }
        psxRegs.cycle=clock;TimeUpdate(clock);
    };
    spu2_status_sequence(
        [](unsigned a,unsigned v){SPU2write(0x1F900000u+a,v);},
        [](unsigned a){return SPU2read(0x1F900000u+a);},
        [&](unsigned c,unsigned n){
            if(!c){HW_DMA4_MADR=0x10000;HW_DMA4_TADR=0x10000+n*4;HW_DMA4_CHCR=0x01000201;SPU2writeDMA4Mem(input.data(),n*2);}
            else{HW_DMA7_MADR=0x10000;HW_DMA7_TADR=0x10000+n*4;HW_DMA7_CHCR=0x01000201;SPU2writeDMA7Mem(input.data(),n*2);}
        },advance,
        [&](unsigned clock,unsigned core,unsigned value){std::fprintf(cleanup.out,"%u,%u,%u\n",clock,core,value);});
    return 0;
}
