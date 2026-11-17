#include "iop/iop.hpp"
#include "iop/hw.hpp"
#include "iop/spu2.hpp"
#include "ps2/state.hpp"
#include "ps2/state_file.hpp"
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iterator>
#include <vector>

int main(int argc,char **argv) {
    if(argc==3){
        using namespace ps2;
        const unsigned core=std::strtoul(argv[2],nullptr,10);if(core>1)return 3;
        std::ifstream file(argv[1],std::ios::binary);std::vector<std::uint8_t> bytes{std::istreambuf_iterator<char>(file),{}};
        if(bytes.empty())return 3;
        iop::reset();state::Reader reader(bytes.data(),bytes.size());reader.set_version(17);iop::state(reader);
        const unsigned base=core?0x1F801500:0x1F8010C0;
        iop::run((6145-512)*8ull);
        if(!(iop::hw::read(base+8,4)&0x01000000u)){std::fprintf(stderr,"Legacy stale callback completed replacement core%u\n",core);return 4;}
        iop::run((512+512*48+1-6145)*8ull);
        if(iop::hw::read(base+8,4)&0x01000000u)return 5;
        std::puts("Legacy17 queued-callback migration passed");return 0;
    }
    using namespace ps2;
    unsigned cases=0;
    for(unsigned core=0;core<2;++core)for(bool checkpoint:{false,true}) {
        iop::reset();
        const unsigned base=core?0x1F801500:0x1F8010C0;
        const auto write=[](unsigned a,unsigned v){iop::hw::write(a,v,4);};
        const auto active=[&]{return (iop::hw::read(base+8,4)&0x01000000u)!=0;};
        const auto start=[&](unsigned words){write(base,0x10000);write(base+4,words);write(base+8,0x01000201);};
        iop::spu2::write(core*0x400+0x19A,0x8020,2);
        start(128);
        iop::run(512*8ull);
        write(base+8,0); // abort before its delayed callback
        start(512);
        state::Writer saved;saved.set_version(state::kFileVersion);
        if(checkpoint)iop::state(saved);
        const auto verify=[&]{
            iop::run((6145-512)*8ull);
            if(!active()) {std::fprintf(stderr,"Stale core%u callback completed the replacement DMA\n",core);return false;}
            iop::run((512+512*48+1-6145)*8ull);
            if(active()) {std::fprintf(stderr,"Replacement core%u DMA never completed\n",core);return false;}
            return true;
        };
        if(!verify())return 1;
        if(checkpoint){state::Reader reader(saved.out.data(),saved.out.size());reader.set_version(state::kFileVersion);iop::state(reader);if(!verify())return 2;}
        ++cases;
    }
    std::printf("%u stopped/restarted DMA channel and pending-callback save/load cases passed\n",cases);
}
