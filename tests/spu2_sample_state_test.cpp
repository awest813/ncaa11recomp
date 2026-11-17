#include "iop/iop.hpp"
#include "iop/spu2.hpp"
#include "ps2/state.hpp"
#include "ps2/state_file.hpp"
#include "spu2_test_setup.hpp"
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <vector>

int main() {
    using namespace ps2;
    iop::reset(); connect_spu_test_mixer();
    auto *ram = iop::spu2::ram(); ram[0x4000] = 0x0700;
    for (unsigned n=1;n<8;++n) ram[0x4000+n] = 0x1357u ^ (n * 0x1101u);
    const auto write=[](unsigned at,unsigned value){iop::spu2::write(at,value,2);};
    write(0,0x3FFF); write(2,0x2800); write(4,0x1345);
    write(6,0x00FF); write(8,0x1FC0); write(0x1C0,0); write(0x1C2,0x4000); write(0x1A0,1);
    std::vector<std::int16_t> pcm;
    iop::spu2::set_sink([&](const std::int16_t *samples,std::size_t count){pcm.insert(pcm.end(),samples,samples+count*2);});
    auto *input=reinterpret_cast<std::int16_t *>(iop::ram_ptr(0x10000));
    for(unsigned chunk=0;chunk<2;++chunk)for(unsigned n=0;n<256;++n){
        input[chunk*512+n]=static_cast<std::int16_t>((n*137+chunk*1000)%30000-15000);
        input[chunk*512+256+n]=static_cast<std::int16_t>(12000-(n*211+chunk*2000)%24000);
    }
    constexpr auto dma_start=9ull*768+1;
    iop::run(dma_start*8);
    write(0x1B0,1);iop::spu2::dma(0,0x10000,512,true,-1);
    // A separate ordinary transfer remains busy across the checkpoint.
    write(0x5A8,5);write(0x5AA,0);iop::spu2::dma(1,0x10000,1024,true,-1);
    constexpr auto checkpoint = 17ull*768+381;
    iop::run((checkpoint-dma_start)*8);
    if(iop::spu2::read(0x744,2)!=0x400)return 5;
    if (!pcm.empty()) return 1; //17 rendered samples have not filled the32-frame host block.
    state::Writer saved; saved.set_version(state::kFileVersion); iop::state(saved);
    constexpr auto tail = (512ull*768+1-checkpoint)*8;
    iop::run(tail);
    const auto expected = pcm;
    const std::vector<std::uint16_t> expected_ram(ram,ram+(1u<<20));
    if (expected.size()!=512*2 || std::all_of(expected.begin(),expected.end(),[](auto v){return !v;})) return 2;
    pcm.clear();
    state::Reader reader(saved.out.data(),saved.out.size()); reader.set_version(state::kFileVersion); iop::state(reader);
    iop::run(tail);
    if (pcm!=expected || !std::equal(expected_ram.begin(),expected_ram.end(),iop::spu2::ram())) {
        std::fprintf(stderr,"Partial host block, sample deadline or wrapped SPU RAM failed checkpoint continuation\n"); return 3;
    }
    iop::spu2::set_sink({});
    state::Writer component; component.set_version(state::kFileVersion); iop::spu2::state(component);
    for (bool bad_cursor : {false,true}) {
        auto bytes=component.out;
        // Version16 output extension is followed by36 version17 DMA/status and8 version18 generation bytes.
        if (bad_cursor) {bytes[bytes.size()-178]=0;bytes[bytes.size()-177]=2;}
        else {const std::uint32_t invalid=32;std::memcpy(bytes.data()+bytes.size()-176,&invalid,4);}
        bool rejected=false;
        try {state::Reader bad(bytes.data(),bytes.size());bad.set_version(state::kFileVersion);iop::spu2::state(bad);}
        catch (const std::runtime_error &) {rejected=true;}
        if (!rejected) return 4;
    }
    for (unsigned field = 0; field < 3; ++field) {
        auto bytes=component.out;
        if (field == 0) { const std::uint16_t invalid=0x81; std::memcpy(bytes.data()+bytes.size()-44,&invalid,2); }
        else { const std::uint32_t invalid=field==1?1025:17; std::memcpy(bytes.data()+bytes.size()-(field==1?42:16),&invalid,4); }
        bool rejected=false;
        try {state::Reader bad(bytes.data(),bytes.size());bad.set_version(state::kFileVersion);iop::spu2::state(bad);}
        catch (const std::runtime_error &) {rejected=true;}
        if (!rejected) return 6;
    }
    std::puts("Partial17-frame output, active DMA/refill, fractional deadline, wrapped RAM and malformed state checks passed");
}
